import copy
import json
import socket
import subprocess
import sys
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError

from crypto import G, N, P, add, mul, public_key, sha256, sign, verify
from node import (DIFFICULTY, Node, apply_tx, chain_utxos, digest, exchange,
                  make_tx, signing_bytes)


def proof(block):
    block['nonce'] = 0
    while not digest(block).startswith(DIFFICULTY):
        block['nonce'] += 1


@contextmanager
def test_directory():
    # Inherit workspace permissions (Windows sandbox cannot enter mode-0700 dirs).
    directory = Path(__file__).parent / f'test-{time.time_ns()}'
    directory.mkdir()
    try:
        yield directory
    finally:
        for wallet in directory.glob('wallet*.json'):
            wallet.unlink()
        directory.rmdir()


class CryptoTests(unittest.TestCase):
    def test_sha256_known_answers(self):
        vectors = [
            (b'', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
            (b'abc', 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'),
            (b'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq',
             '248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1')]
        for message, expected in vectors:
            self.assertEqual(sha256(message).hex(), expected)

    def test_curve_and_ecdsa(self):
        self.assertIsNone(mul(N))
        self.assertIsNone(add(G, (G[0], P-G[1])))
        self.assertEqual(mul(2), (
            0xc6047f9441ed7d6d3045406e95c07cd85c778e4b8cef3ca7abac09b95c709ee5,
            0x1ae168fea63dc339a3c58419466ceaeef7f632653266d0e1236431a950cfe52a))
        # Independent algebraic vector: private key = 1, nonce = 1.
        z = int.from_bytes(sha256(b'abc'), 'big')
        signature = [G[0] % N, (z+G[0]) % N]
        self.assertTrue(verify(public_key(1), b'abc', signature))
        signature = sign(3, b'message')
        self.assertTrue(verify(public_key(3), b'message', signature))
        self.assertFalse(verify(public_key(3), b'changed', signature))
        self.assertFalse(verify(public_key(4), b'message', signature))
        self.assertFalse(verify('0'*128, b'message', signature))
        for bad in ([0, 1], [1, N], [], [True, 2]):
            self.assertFalse(verify(public_key(3), b'message', bad))


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.node = Node(1)
        self.node.mine()

    def test_multiple_inputs_outputs_and_confirmation(self):
        self.node.mine()
        outputs = [{'key': public_key(2), 'amount': 30}, {'key': public_key(3), 'amount': 20}]
        tx = make_tx(1, self.node.available(), outputs)
        self.assertEqual(len(tx['inputs']), 2)
        self.assertEqual(len(tx['outputs']), 3)  # Includes 50 change.
        self.assertTrue(self.node.accept_tx(tx))
        self.assertFalse(self.node.accept_tx(tx))
        self.node.mine()
        self.assertEqual(self.node.status()['pending'], 0)
        self.assertEqual(self.node.status()['balance'], 100)
        utxos = chain_utxos(self.node.chain)
        self.assertEqual(sum(o['amount'] for o in utxos.values()), 150)
        self.assertEqual(sum(o['amount'] for o in utxos.values() if o['key'] == public_key(2)), 30)

    def test_invalid_transactions_and_double_spend(self):
        good = make_tx(1, self.node.available(), [{'key': public_key(2), 'amount': 50}])
        bads = []
        bad = copy.deepcopy(good)
        bad['outputs'][0]['amount'] = 51
        bads.append(bad)
        bad = copy.deepcopy(good)
        bad['inputs'][0]['signature'] = sign(2, signing_bytes(bad))
        bads.append(bad)
        bad = copy.deepcopy(good)
        bad['inputs'].append(copy.deepcopy(bad['inputs'][0]))
        message = signing_bytes(bad)
        for inp in bad['inputs']:
            inp['signature'] = sign(1, message)
        bads.append(bad)
        for amount in (0, -1, True, 1.5):
            bad = copy.deepcopy(good)
            bad['outputs'][0]['amount'] = amount
            bads.append(bad)
        for bad in bads:
            before = self.node.available()
            with self.assertRaises(ValueError):
                apply_tx(bad, before)
            self.assertEqual(before, self.node.available())
        self.node.accept_tx(good)
        conflicting = make_tx(1, chain_utxos(self.node.chain),
                              [{'key': public_key(3), 'amount': 50}])
        with self.assertRaises(ValueError):
            self.node.accept_tx(conflicting)
        self.node.mine()
        with self.assertRaises(ValueError):
            self.node.accept_tx(good)

    def test_bad_blocks_and_longer_chain(self):
        bad = copy.deepcopy(self.node.chain)
        bad[-1]['previous'] = 'f'*64
        proof(bad[-1])
        with self.assertRaises(ValueError):
            chain_utxos(bad)
        bad = copy.deepcopy(self.node.chain)
        bad[-1]['transactions'][0]['outputs'][0]['amount'] = 51
        proof(bad[-1])
        with self.assertRaises(ValueError):
            chain_utxos(bad)
        bad = copy.deepcopy(self.node.chain)
        while digest(bad[-1]).startswith(DIFFICULTY):
            bad[-1]['nonce'] += 1
        with self.assertRaises(ValueError):
            chain_utxos(bad)
        peer = Node(2)
        peer.mine()
        self.assertFalse(self.node.accept_chain(peer.chain))
        peer.mine()
        self.assertTrue(self.node.accept_chain(peer.chain))
        self.assertEqual(self.node.status()['balance'], 0)

    def test_pending_child_and_reorg(self):
        tx = make_tx(1, self.node.available(), [{'key': public_key(2), 'amount': 50}])
        self.node.accept_tx(tx)
        child = make_tx(2, self.node.available(), [{'key': public_key(3), 'amount': 50}])
        self.node.accept_tx(child)
        self.node.mine()
        peer = Node(4)
        peer.accept_chain(self.node.chain[:2])
        peer.mine()
        peer.mine()
        self.node.accept_chain(peer.chain)
        self.assertEqual(self.node.pool, [tx, child])
        self.node.mine()
        self.assertEqual(self.node.pool, [])


class NetworkTests(unittest.TestCase):
    def test_three_nodes_gossip_ui_and_startup_sync(self):
        holders = [socket.socket() for _ in range(3)]
        for sock in holders:
            sock.bind(('127.0.0.1', 0))
        ports = [sock.getsockname()[1] for sock in holders]
        for sock in holders:
            sock.close()
        urls = [f'http://127.0.0.1:{p}' for p in ports]
        processes = []

        def wait_for(check):
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    value = check()
                    if value:
                        return value
                except OSError:
                    pass
                time.sleep(0.05)
            self.fail('Timed out waiting for nodes')

        with test_directory() as directory:
            try:
                for i in range(3):
                    wallet = Path(directory) / f'wallet{i}.json'
                    wallet.write_text(json.dumps({'private_key': f'{i+1:064x}'}))
                    processes.append(subprocess.Popen(
                        [sys.executable, str(Path(__file__).with_name('node.py')),
                         '--port', str(ports[i]), '--peer', urls[(i+1) % 3], '--wallet', str(wallet)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                    wait_for(lambda: exchange(urls[i], '/status'))
                from urllib.request import urlopen
                with urlopen(urls[0]) as response:
                    html = response.read()
                self.assertIn(b'Send transaction', html)
                self.assertIn(b'Mine block', html)
                exchange(urls[0], '/mine', {})
                wait_for(lambda: all(exchange(url, '/status')['height'] == 1 for url in urls))
                exchange(urls[0], '/send', [{'key': public_key(2), 'amount': 30},
                                          {'key': public_key(3), 'amount': 10}])
                wait_for(lambda: all(exchange(url, '/status')['pending'] == 1 for url in urls))
                with self.assertRaises(HTTPError):
                    exchange(urls[0], '/send', [{'key': public_key(2), 'amount': -1}])
                exchange(urls[1], '/mine', {})
                wait_for(lambda: all(exchange(url, '/status')['height'] == 2 for url in urls))
                states = [exchange(url, '/status') for url in urls]
                self.assertEqual([s['balance'] for s in states], [10, 80, 10])
                self.assertEqual([s['pending'] for s in states], [0, 0, 0])
                chains = [exchange(url, '/chain') for url in urls]
                self.assertEqual(chains[0], chains[1])
                self.assertEqual(chains[1], chains[2])
                processes[2].terminate()
                processes[2].wait(timeout=5)
                processes[2] = subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name('node.py')),
                     '--port', str(ports[2]), '--peer', urls[0],
                     '--wallet', str(Path(directory) / 'wallet2.json')],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                wait_for(lambda: exchange(urls[2], '/status')['height'] == 2)
                self.assertEqual(exchange(urls[2], '/status')['balance'], 10)
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.terminate()
                    process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
