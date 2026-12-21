"""A small package in the game's own format, for the tests."""
import hashlib
import struct

from kspkg import unxor

key = bytes.fromhex('c135117da921979f')


def build(pkg, files):
    """files: [(path in the package, bytes)]; gives back the package's sha256."""
    body, recs = bytearray(b'\x07' * 4109), []  # odd start: the key must restart at each file
    for n, data in files:
        recs.append((n, len(data), len(body)))
        body += unxor(data, 0, key)
    body += b'\0' * (-len(body) % 256)
    for i, (n, size, off) in enumerate(recs):
        r = bytearray(256)
        r[:len(n)] = n.encode()
        struct.pack_into('<HHQQQ', r, 228, 0x0100, len(n), i, size, off)
        body += unxor(bytes(r), len(body), key)
    body += unxor(b'\xff' * 300, len(body), key)  # footer stand-in
    body += b'\0' * (-len(body) % 8)
    body += key * (((3 << 20) - len(body)) // 8)  # padding: plain zeros XOR'd with the key
    open(pkg, 'wb').write(body)
    return hashlib.sha256(body).hexdigest()
