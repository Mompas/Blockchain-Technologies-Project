"""SHA-256 and secp256k1 ECDSA, implemented without cryptographic libraries."""
import os

K = [int(x, 16) for x in '''428a2f98 71374491 b5c0fbcf e9b5dba5 3956c25b 59f111f1 923f82a4 ab1c5ed5
d807aa98 12835b01 243185be 550c7dc3 72be5d74 80deb1fe 9bdc06a7 c19bf174
e49b69c1 efbe4786 0fc19dc6 240ca1cc 2de92c6f 4a7484aa 5cb0a9dc 76f988da
983e5152 a831c66d b00327c8 bf597fc7 c6e00bf3 d5a79147 06ca6351 14292967
27b70a85 2e1b2138 4d2c6dfc 53380d13 650a7354 766a0abb 81c2c92e 92722c85
a2bfe8a1 a81a664b c24b8b70 c76c51a3 d192e819 d6990624 f40e3585 106aa070
19a4c116 1e376c08 2748774c 34b0bcb5 391c0cb3 4ed8aa4a 5b9cca4f 682e6ff3
748f82ee 78a5636f 84c87814 8cc70208 90befffa a4506ceb bef9a3f7 c67178f2'''.split()]
MASK = 2**32 - 1


def rotr(x, n):
    return ((x >> n) | (x << (32 - n))) & MASK


def sha256(data):
    size = len(data) * 8
    data += b'\x80'
    data += b'\0' * ((56 - len(data)) % 64) + size.to_bytes(8, 'big')
    h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
         0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
    for offset in range(0, len(data), 64):
        w = [int.from_bytes(data[i:i+4], 'big') for i in range(offset, offset+64, 4)]
        for i in range(16, 64):
            x, y = w[i-15], w[i-2]
            w.append((w[i-16] + (rotr(x, 7) ^ rotr(x, 18) ^ (x >> 3)) + w[i-7]
                      + (rotr(y, 17) ^ rotr(y, 19) ^ (y >> 10))) & MASK)
        a, b, c, d, e, f, g, hh = h
        for i in range(64):
            t1 = (hh + (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25))
                  + ((e & f) ^ (~e & g)) + K[i] + w[i]) & MASK
            t2 = ((rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22))
                  + ((a & b) ^ (a & c) ^ (b & c))) & MASK
            a, b, c, d, e, f, g, hh = (t1+t2) & MASK, a, b, c, (d+t1) & MASK, e, f, g
        h = [(x+y) & MASK for x, y in zip(h, [a, b, c, d, e, f, g, hh])]
    return b''.join(x.to_bytes(4, 'big') for x in h)


P = 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2f
N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
G = (0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798,
     0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8)


def add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    x, y = a
    u, v = b
    if x == u and (y + v) % P == 0:
        return None
    slope = ((3*x*x) * pow(2*y, -1, P) if a == b
             else (v-y) * pow(u-x, -1, P)) % P
    nx = (slope*slope-x-u) % P
    return nx, (slope*(x-nx)-y) % P


def mul(k, point=G):
    result = None
    while k:
        if k & 1:
            result = add(result, point)
        point = add(point, point)
        k >>= 1
    return result


def scalar():
    while True:
        k = int.from_bytes(os.urandom(32), 'big')
        if 0 < k < N:
            return k


def public_key(secret):
    if type(secret) is not int or not 0 < secret < N:
        raise ValueError('Invalid private key')
    x, y = mul(secret)
    return f'{x:064x}{y:064x}'


def parse_key(key):
    if not isinstance(key, str) or len(key) != 128:
        raise ValueError('Public key must be 128 lowercase hex characters')
    x, y = int(key[:64], 16), int(key[64:], 16)
    if key != f'{x:064x}{y:064x}' or not (0 <= x < P and 0 <= y < P) or (y*y-x*x*x-7) % P:
        raise ValueError('Invalid public key')
    return x, y


def sign(secret, message):
    public_key(secret)
    z = int.from_bytes(sha256(message), 'big')
    while True:
        k = scalar()
        r = mul(k)[0] % N
        s = (pow(k, -1, N) * (z+r*secret)) % N
        if r and s:
            return [r, s]


def verify(key, message, signature):
    try:
        q = parse_key(key)
        r, s = signature
        if type(r) is not int or type(s) is not int or not (0 < r < N and 0 < s < N):
            return False
        z = int.from_bytes(sha256(message), 'big')
        inv = pow(s, -1, N)
        point = add(mul(z*inv % N), mul(r*inv % N, q))
        return point is not None and point[0] % N == r
    except (ValueError, TypeError):
        return False
