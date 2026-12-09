"""Minimal single-threaded toy Bitcoin node. Python standard library only."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

from crypto import parse_key, public_key, scalar, sha256, sign, verify

REWARD = 50
DIFFICULTY = '00'  # Fixed 8-bit proof of work; every block has equal work.
GENESIS = {'height': 0, 'previous': '0'*64, 'transactions': [], 'nonce': 0}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def digest(value):
    return sha256(encode(value)).hex()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(value, names):
    require(type(value) is dict and set(value) == set(names.split()), 'Invalid fields')


def outputs_valid(outputs):
    require(type(outputs) is list and len(outputs) > 0, 'Outputs required')
    for out in outputs:
        fields(out, 'key amount')
        parse_key(out['key'])
        require(type(out['amount']) is int and out['amount'] > 0, 'Use positive integer amounts')


def signing_bytes(tx):
    return encode({'inputs': [{'tx': i['tx'], 'index': i['index']} for i in tx['inputs']],
                   'outputs': tx['outputs']})


def apply_tx(tx, utxos):
    fields(tx, 'inputs outputs')
    require(type(tx['inputs']) is list and len(tx['inputs']) > 0, 'Inputs required')
    outputs_valid(tx['outputs'])
    used, total = set(), 0
    message = signing_bytes(tx)
    for inp in tx['inputs']:
        fields(inp, 'tx index signature')
        require(type(inp['tx']) is str and type(inp['index']) is int and inp['index'] >= 0,
                'Invalid input reference')
        ref = (inp['tx'], inp['index'])
        require(ref not in used and ref in utxos, 'Missing or double-spent input')
        old = utxos[ref]
        require(verify(old['key'], message, inp['signature']), 'Invalid signature')
        used.add(ref)
        total += old['amount']
    require(total == sum(o['amount'] for o in tx['outputs']), 'Input and output totals must match')
    for ref in used:
        del utxos[ref]
    txid = digest(tx)
    for i, out in enumerate(tx['outputs']):
        utxos[txid, i] = out


def chain_utxos(chain):
    require(type(chain) is list and len(chain) > 0 and chain[0] == GENESIS, 'Invalid genesis')
    utxos, seen = {}, set()
    for height, block in enumerate(chain[1:], 1):
        fields(block, 'height previous transactions nonce')
        require(type(block['height']) is int and block['height'] == height, 'Invalid height')
        require(block['previous'] == digest(chain[height-1]), 'Broken block link')
        require(type(block['nonce']) is int and block['nonce'] >= 0
                and digest(block).startswith(DIFFICULTY), 'Invalid proof of work')
        txs = block['transactions']
        require(type(txs) is list and len(txs) > 0, 'Mining reward required')
        coin = txs[0]
        fields(coin, 'height outputs')
        require(type(coin['height']) is int and coin['height'] == height, 'Invalid reward height')
        outputs_valid(coin['outputs'])
        require(len(coin['outputs']) == 1 and coin['outputs'][0]['amount'] == REWARD, 'Invalid reward')
        for tx in txs:
            txid = digest(tx)
            require(txid not in seen, 'Duplicate transaction')
            seen.add(txid)
        for tx in txs[1:]:
            apply_tx(tx, utxos)
        utxos[digest(coin), 0] = coin['outputs'][0]
    return utxos


def make_tx(secret, utxos, outputs):
    outputs_valid(outputs)
    key = public_key(secret)
    refs = [ref for ref, out in utxos.items() if out['key'] == key]
    total = sum(utxos[ref]['amount'] for ref in refs)
    needed = sum(out['amount'] for out in outputs)
    require(total >= needed, 'Insufficient balance')
    outputs = [dict(out) for out in outputs]
    if total > needed:
        outputs.append({'key': key, 'amount': total-needed})
    tx = {'inputs': [{'tx': txid, 'index': i} for txid, i in refs], 'outputs': outputs}
    message = signing_bytes(tx)
    for inp in tx['inputs']:
        inp['signature'] = sign(secret, message)
    return tx


class Node:
    def __init__(self, secret):
        self.secret = secret
        self.key = public_key(secret)
        self.chain = [GENESIS]
        self.pool = []
        self.outbox = []

    def available(self):
        utxos = chain_utxos(self.chain)
        for tx in self.pool:
            apply_tx(tx, utxos)
        return utxos

    def accept_tx(self, tx):
        if tx in self.pool:
            return False
        apply_tx(tx, self.available())
        self.pool.append(tx)
        self.outbox.append(('/tx', tx))
        return True

    def accept_chain(self, chain):
        utxos = chain_utxos(chain)
        if len(chain) <= len(self.chain):
            return False
        # Reconsider pending transactions and transactions from the replaced branch.
        candidates = self.pool + [tx for b in self.chain[1:] for tx in b['transactions'][1:]]
        confirmed = {digest(tx) for b in chain[1:] for tx in b['transactions']}
        self.chain, self.pool = chain, []
        for tx in candidates:
            if digest(tx) in confirmed or tx in self.pool:
                continue
            try:
                apply_tx(tx, utxos)
                self.pool.append(tx)
            except (ValueError, TypeError, KeyError):
                pass
        self.outbox.append(('/chain', chain))
        return True

    def mine(self):
        height = len(self.chain)
        coin = {'height': height, 'outputs': [{'key': self.key, 'amount': REWARD}]}
        block = {'height': height, 'previous': digest(self.chain[-1]),
                 'transactions': [coin] + self.pool, 'nonce': 0}
        # One ordinary CPU loop, no workers, threads, GPU or async mining.
        while not digest(block).startswith(DIFFICULTY):
            block['nonce'] += 1
        self.accept_chain(self.chain + [block])
        return digest(block)

    def status(self):
        confirmed = chain_utxos(self.chain)
        return {'key': self.key, 'height': len(self.chain)-1,
                'balance': sum(o['amount'] for o in confirmed.values() if o['key'] == self.key),
                'pending': len(self.pool)}


UI = b'''<!doctype html><html lang="en"><meta charset="utf-8">
<title>Toy Bitcoin</title><style>
body{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 20px}
textarea{width:100%;box-sizing:border-box}button{margin:12px 8px 12px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>Toy Bitcoin</h1><pre id="status"></pre>
<button onclick="refresh()">Refresh</button><button onclick="act('/mine',{})">Mine block</button>
<h2>Send transaction</h2><label for="outputs">One output per line: recipient public key, integer amount</label>
<textarea id="outputs" rows="5" spellcheck="false"></textarea>
<button onclick="send()">Send</button><pre id="result" role="status"></pre>
<script>
async function refresh(){let r=await fetch('/status');
document.getElementById('status').textContent=JSON.stringify(await r.json(),null,2)}
async function act(path,data){try{let r=await fetch(path,{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
document.getElementById('result').textContent=JSON.stringify(await r.json(),null,2);
await refresh()}catch(e){document.getElementById('result').textContent=String(e)}}
function send(){let outputs=document.getElementById('outputs').value.trim().split(/\\n/).map(line=>{
let [key,amount]=line.trim().split(/\\s*,\\s*/);return {key,amount:Number(amount)}});act('/send',outputs)}
refresh();</script></html>'''


LOCAL_HTTP = build_opener(ProxyHandler({}))


def exchange(peer, path, value=None, timeout=120):
    req = Request(peer + path, data=None if value is None else encode(value),
                  headers={'Content-Type': 'application/json'})
    with LOCAL_HTTP.open(req, timeout=timeout) as response:
        return json.load(response)


def handler(node):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, code=200):
            body = value if isinstance(value, bytes) else encode(value)
            self.send_response(code)
            self.send_header('Content-Type', 'text/html; charset=utf-8' if isinstance(value, bytes)
                             else 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self):
            if self.path == '/':
                self.reply(UI)
            elif self.path == '/status':
                self.reply(node.status())
            elif self.path == '/chain':
                self.reply(node.chain)
            elif self.path == '/pool':
                self.reply(node.pool)
            else:
                self.reply({'error': 'Not found'}, 404)

        def do_POST(self):
            try:
                length = int(self.headers.get('Content-Length', '0'))
                require(0 < length <= 2_000_000, 'Invalid request size')
                value = json.loads(self.rfile.read(length))
                if self.path == '/mine':
                    result = node.mine()
                elif self.path == '/send':
                    tx = make_tx(node.secret, node.available(), value)
                    node.accept_tx(tx)
                    result = digest(tx)
                elif self.path == '/tx':
                    result = node.accept_tx(value)
                elif self.path == '/chain':
                    result = node.accept_chain(value)
                else:
                    self.reply({'error': 'Not found'}, 404)
                    return
                self.reply({'result': result})
            except (ValueError, TypeError, KeyError, IndexError, OverflowError) as error:
                self.reply({'error': str(error)}, 400)

        def log_message(self, *_):
            pass
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--peer', action='append', default=[], help='e.g. http://127.0.0.1:8001')
    parser.add_argument('--wallet', type=Path, default=Path('wallet.json'))
    args = parser.parse_args()
    if not args.wallet.exists():
        args.wallet.write_text(json.dumps({'private_key': f'{scalar():064x}'}))
    node = Node(int(json.loads(args.wallet.read_text())['private_key'], 16))
    peers = [p.rstrip('/') for p in args.peer]
    server = HTTPServer(('127.0.0.1', args.port), handler(node))
    server.timeout = 0.2
    for peer in peers:
        try:
            node.accept_chain(exchange(peer, '/chain', timeout=2))
        except (OSError, ValueError, TypeError, KeyError):
            pass
    print(f'Open http://127.0.0.1:{args.port} (Ctrl+C to stop)', flush=True)
    try:
        while True:
            server.handle_request()
            # Finish the inbound reply before forwarding, avoiding recursive gossip waits.
            messages, node.outbox = node.outbox, []
            for path, value in messages:
                for peer in peers:
                    try:
                        exchange(peer, path, value, timeout=3)
                    except OSError:
                        # Retry delivery: a slow peer may have accepted before the reply timed out.
                        if (path, value) not in node.outbox:
                            node.outbox.append((path, value))
                    except ValueError:
                        pass
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
