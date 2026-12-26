"""New versions of EVO-CarPlay.exe, from GitHub: each one is a tag of the repository (1.0, 1.5, 2.0...) with the exe at its
root. Read without any account, so the repository has to be public: a private one gives nothing new.
ECP_GITHUB stands in for GitHub's address (tests)."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

EXE = 'EVO-CarPlay.exe'
API = os.environ.get('ECP_GITHUB') or 'https://api.github.com/repos/MrReLaX1/EVO-CarPlay'
CURL = Path(os.environ['SystemRoot'], 'System32', 'curl.exe')  # Windows' own: Python's ssl would make the exe 3 MB bigger


def lire(url, *options, delai=10):
    r = subprocess.run([CURL, '-fsSL', '--max-time', str(delai), *options, url], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise OSError(r.stderr.decode('utf-8', 'replace').strip())
    return r.stdout


def numero(version):
    return tuple(map(int, version.split('.')))


def nouvelle(version, exe):
    """(its number, its exe's address) when there is a newer version than this one, else None."""
    tags = {t['name']: t['commit']['sha'] for t in json.loads(lire(f'{API}/tags?per_page=100')) if re.fullmatch(r'\d+(\.\d+)*', t['name'])}
    v = max(tags, key=numero, default=version)
    if numero(v) <= numero(version):
        return None
    f = next((f for f in json.loads(lire(f'{API}/contents?ref={tags[v]}')) if f['name'] == EXE), None)
    octets = exe.read_bytes()
    # this very exe, published under another number than its own: without this it would update itself for ever
    if not f or f['sha'] == hashlib.sha1(b'blob %d\0' % len(octets) + octets).hexdigest():
        return None
    return v, f['download_url']


def remplacer(exe, url):
    """Puts the new exe in the place of this one while it runs: Windows lets it be renamed, not written over."""
    neuf, vieux = exe.with_suffix('.neuf'), exe.with_suffix('.vieux')
    lire(url, '-o', str(neuf), delai=600)
    with open(neuf, 'rb') as f:
        if f.read(2) != b'MZ':
            raise OSError(f'{url} is no program')
    vieux.unlink(missing_ok=True)
    exe.rename(vieux)
    try:
        neuf.rename(exe)
    except OSError:
        vieux.rename(exe)
        raise
