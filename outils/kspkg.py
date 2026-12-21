"""Read-only reader for AC EVO content.kspkg.
usage: python -I kspkg.py <content.kspkg> list <regex>
       python -I kspkg.py <content.kspkg> get <regex> <outdir>
Format seen on the 17/12/2026 build: the whole file is XOR'd with an 8-byte key (= its zero-filled tail);
the file table is a run of 256-byte records right before the padding: NUL-padded path, then at 228 a u16 flag,
at 230 u16 path length, at 232 8 unknown bytes, at 240 u64 size, at 248 u64 offset."""
import os, re, struct, sys

CH = 1 << 20
NAME = re.compile(rb'[A-Za-z0-9_.\- ]+\\[\x20-\x7e]')


def unxor(buf, start, key):
    k = (key * (len(buf) // 8 + 2))[start % 8:start % 8 + len(buf)]
    return (int.from_bytes(buf, 'little') ^ int.from_bytes(k, 'little')).to_bytes(len(buf), 'little')


def load(path):
    f = open(path, 'rb')
    f.seek(0, 2); size = f.tell()
    f.seek(size - 8); key = f.read(8)
    pad, end = key * (CH // 8), size
    while end >= CH:  # whole MiB of padding (zeros read as the key)
        f.seek(end - CH)
        if f.read(CH) != pad:
            break
        end -= CH
    f.seek(end - CH)
    data_end = end - CH + len(unxor(f.read(CH), end - CH, key).rstrip(b'\0'))
    span = 64 << 20
    start = max(0, data_end - span) // 256 * 256
    f.seek(start)
    plain = unxor(f.read(data_end - start), start, key)
    recs, miss, p = [], 0, (data_end - start) // 256 * 256 - 256
    while p >= 0:
        r = plain[p:p + 256]
        if NAME.match(r):
            recs.append(r); miss = 0
        elif recs:
            miss += 1
            if miss > 4:
                break
        p -= 256
    assert recs and miss > 4, 'file table not found whole (raise span?)'
    table = {}
    for r in reversed(recs):
        flag, nlen = struct.unpack_from('<HH', r, 228)
        size_, off = struct.unpack_from('<QQ', r, 240)
        name = r[:nlen].decode('utf-8', 'replace')
        assert r[nlen] == 0 and off + size_ <= data_end, name
        table[name] = (flag, size_, off)
    return f, key, table


def read(f, key, entry):
    flag, size_, off = entry
    f.seek(off)
    return unxor(f.read(size_), 0, key)  # the key restarts at each file's first byte


if __name__ == '__main__':
    pkg, cmd, rx = sys.argv[1], sys.argv[2], re.compile(sys.argv[3], re.I)
    f, key, table = load(pkg)
    hits = sorted(n for n in table if rx.search(n))
    print(len(table), 'files in the package,', len(hits), 'matching')
    for n in hits:
        flag, size_, off = table[n]
        if cmd == 'list':
            print(f'{flag:#06x} {size_:>10} {off:>14}  {n}')
        else:
            out = os.path.join(sys.argv[4], n.replace('\\', os.sep))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            data = read(f, key, table[n])
            open(out, 'wb').write(data)
            print(f'{size_:>10}  {data[:8].hex(" ")}  {n}')
