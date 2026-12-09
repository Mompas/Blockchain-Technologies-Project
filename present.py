"""Presentation-only wrapper. Runs the unchanged consensus engine in three processes."""
import argparse
import copy
import json
import socket
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from crypto import verify
from node import digest, encode, exchange, signing_bytes

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'presentation'
NAMES = ['Alice', 'Bob', 'Carol']
SOURCE_FILES = ['crypto.py', 'node.py', 'test_node.py', 'present.py']


class Lab:
    def __init__(self):
        self.processes = []
        self.urls = []
        self.runtime = ROOT / '.presentation-runtime'
        self.runtime.mkdir(exist_ok=True)
        self.start()

    def stop(self):
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)
        self.processes = []

    def start(self):
        self.stop()
        sockets = [socket.socket() for _ in NAMES]
        for sock in sockets:
            sock.bind(('127.0.0.1', 0))
        ports = [sock.getsockname()[1] for sock in sockets]
        for sock in sockets:
            sock.close()
        self.urls = [f'http://127.0.0.1:{port}' for port in ports]
        self.step, self.events, self.tests, self.checks = 0, [], None, None
        self.transaction = self.funded_chain = None
        try:
            for i, name in enumerate(NAMES):
                with (self.runtime / f'{name}.log').open('w') as log:
                    process = subprocess.Popen(
                        [sys.executable, str(ROOT / 'node.py'), '--port', str(ports[i]),
                         '--wallet', str(self.runtime / f'{name}.json'),
                         '--peer', self.urls[(i+1) % 3]], cwd=ROOT, stdout=log, stderr=log,
                        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                self.processes.append(process)
            self.wait_for(0, 0)
        except Exception:
            self.stop()
            raise
        self.note('Three nodes started', 'Separate Python processes; gossip ring: Alice to Bob to Carol to Alice.')

    def note(self, title, detail):
        self.events.append({'title': title, 'detail': detail})

    def wait_for(self, height, pending):
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            try:
                statuses = [exchange(url, '/status') for url in self.urls]
                chains = [exchange(url, '/chain') for url in self.urls]
                if (all(s['height'] == height and s['pending'] == pending for s in statuses)
                        and chains[0] == chains[1] == chains[2]):
                    return
            except OSError:
                pass
            time.sleep(0.1)
        raise ValueError('Peers are still catching up. Retry this step: completed mining and payments will not be repeated. If a node exited, use Fresh demo.')

    def state(self):
        nodes = []
        chains = []
        for name, url, process in zip(NAMES, self.urls, self.processes):
            status = exchange(url, '/status')
            chain = exchange(url, '/chain')
            nodes.append(dict(status, name=name, url=url, pid=process.pid, tip=digest(chain[-1])))
            chains.append(chain)
        return {'project': 'aua-toy-bitcoin', 'mode': 'live', 'step': self.step, 'nodes': nodes,
                'synced': chains[0] == chains[1] == chains[2],
                'chain': [dict(block, hash=digest(block)) for block in chains[0]],
                'transaction': self.transaction, 'checks': self.checks, 'tests': self.tests,
                'events': self.events}

    def advance(self, value):
        if self.step == 0:
            for height in (1, 2):
                current = exchange(self.urls[0], '/status')['height']
                if current < height:
                    exchange(self.urls[0], '/mine', {})
                if current <= height:
                    self.wait_for(height, 0)
            self.funded_chain = exchange(self.urls[0], '/chain')
            self.note('Alice mined two blocks', 'Two 50-coin UTXOs. All three nodes report the same chain at height 2.')
        elif self.step == 1:
            amounts = value.get('amounts', [30, 20])
            if (type(amounts) is not list or len(amounts) != 2
                    or any(type(a) is not int or a <= 0 for a in amounts) or sum(amounts) >= 100):
                raise ValueError('Use two positive whole amounts with a total below 100, leaving change.')
            keys = [exchange(url, '/status')['key'] for url in self.urls]
            outputs = [{'key': keys[i+1], 'amount': amount} for i, amount in enumerate(amounts)]
            pool = exchange(self.urls[0], '/pool')
            if not pool:
                exchange(self.urls[0], '/send', outputs)
            self.wait_for(2, 1)
            self.transaction = exchange(self.urls[0], '/pool')[0]
            self.note('Signed transaction gossiped',
                      f'2 inputs; Bob receives {amounts[0]}, Carol {amounts[1]}, Alice gets {100-sum(amounts)} change. '
                      'One pending transaction is observed at every node, including Carol, who is not Alice\'s direct peer.')
        elif self.step == 2:
            if exchange(self.urls[1], '/status')['height'] < 3:
                exchange(self.urls[1], '/mine', {})
            self.wait_for(3, 0)
            self.note('Bob confirmed the transaction', 'The transaction is in block 3. All mempools are empty and all tips match.')
        elif self.step == 3:
            key = exchange(self.urls[0], '/status')['key']
            original = self.transaction
            changed = copy.deepcopy(original)
            changed['outputs'][0]['amount'] += 1
            signature = original['inputs'][0]['signature']
            original_ok = verify(key, signing_bytes(original), signature)
            changed_ok = verify(key, signing_bytes(changed), signature)
            replay_rejected, replay_error = False, ''
            try:
                exchange(self.urls[0], '/tx', original)
            except HTTPError as error:
                replay_error = json.load(error).get('error', '')
                replay_rejected = error.code == 400 and 'double-spent' in replay_error
            self.checks = {'valid_signature': original_ok, 'tampered_signature_rejected': not changed_ok,
                           'double_spend_rejected': replay_rejected, 'node_error': replay_error,
                           'method': 'Original signature and altered message checked by crypto.verify; '
                                     'confirmed transaction resubmitted to Alice over HTTP.'}
            if not (original_ok and not changed_ok and replay_rejected):
                raise ValueError('A validation check failed. Inspect the checks and test output.')
            self.note('Validation demonstrated', 'Original signature: valid. Altered amount: invalid signature. '
                      f'Respent confirmed inputs: HTTP 400, {replay_error}.')
        elif self.step == 4:
            self.run_tests()
        else:
            return self.state()
        self.step += 1
        return self.state()

    def run_tests(self):
        started = time.monotonic()
        result = subprocess.run([sys.executable, '-m', 'unittest', '-v'], cwd=ROOT,
                                capture_output=True, text=True, timeout=600,
                                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        self.tests = {'passed': result.returncode == 0, 'returncode': result.returncode,
                      'seconds': round(time.monotonic()-started, 2), 'output': result.stdout + result.stderr}
        self.note('Tests completed', f'python -m unittest -v returned {result.returncode}. See the unedited output in Tests & source.')
        if result.returncode:
            raise ValueError('Tests failed. The full output is available under Tests & source.')


def handler(lab):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, code=200, content_type='application/json'):
            body = value if isinstance(value, bytes) else encode(value)
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self):
            path = urlsplit(self.path).path
            try:
                if path == '/api/state':
                    self.reply(lab.state())
                elif path == '/api/source':
                    self.reply({name: (ROOT / name).read_text(encoding='utf-8') for name in SOURCE_FILES})
                elif path in ('/', '/index.html', '/style.css', '/app.js', '/PRESENTATION.md'):
                    name = 'index.html' if path == '/' else path[1:]
                    types = {'.html': 'text/html; charset=utf-8', '.css': 'text/css',
                             '.js': 'text/javascript', '.md': 'text/markdown; charset=utf-8'}
                    self.reply((ASSETS / name).read_bytes(), content_type=types[Path(name).suffix])
                else:
                    self.reply({'error': 'Not found'}, 404)
            except (OSError, ValueError) as error:
                self.reply({'error': str(error)}, 503)

        def do_POST(self):
            try:
                # A local presentation controller, not an externally callable wallet service.
                expected_origin = f'http://{self.headers.get("Host", "")}'
                if self.headers.get('Origin', expected_origin) != expected_origin:
                    self.reply({'error': 'Use the local presentation page'}, 403)
                    return
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size < 4096:
                    raise ValueError('Invalid request size')
                value = json.loads(self.rfile.read(size))
                if type(value) is not dict:
                    raise ValueError('Expected an object')
                if self.path == '/api/next':
                    self.reply(lab.advance(value))
                elif self.path == '/api/reset':
                    lab.start()
                    self.reply(lab.state())
                elif self.path == '/api/tests':
                    lab.run_tests()
                    self.reply(lab.state())
                else:
                    self.reply({'error': 'Not found'}, 404)
            except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
                self.reply({'error': str(error)}, 400)

        def log_message(self, *_):
            pass
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    address = f'http://127.0.0.1:{args.port}'
    # Reopening the launcher reuses this project's existing local presentation.
    try:
        if exchange(address, '/api/state', timeout=3).get('project') == 'aua-toy-bitcoin':
            if not args.no_browser:
                webbrowser.open(address)
            print(f'Already running: {address}', flush=True)
            return
    except (OSError, ValueError):
        pass
    lab = Lab()
    try:
        server = HTTPServer(('127.0.0.1', args.port), handler(lab))
        print(f'Presentation ready: {address}\nLeave this window open. Ctrl+C stops the demo.', flush=True)
        if not args.no_browser:
            webbrowser.open(address)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        lab.stop()
        if 'server' in locals():
            server.server_close()


if __name__ == '__main__':
    main()
