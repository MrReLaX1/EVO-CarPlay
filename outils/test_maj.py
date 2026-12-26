"""Checks maj.py against a small server that answers as GitHub does.
usage: py -3.14 test_maj.py"""
import hashlib
import http.server
import json
import os
import tempfile
import threading
from pathlib import Path

VIEUX, NEUF = b'MZ' + b'old' * 1000, b'MZ' + b'new' * 1000
tags, pages = ['1.0', '1.5', '2.0'], {}


class Github(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        corps = pages.get(self.path)
        if self.path.startswith('/tags'):
            corps = json.dumps([{'name': t, 'commit': {'sha': f'c{t}'}} for t in tags]).encode()
        self.send_response(200 if corps is not None else 404)
        self.end_headers()
        self.wfile.write(corps or b'{"message": "Not Found"}')

    def log_message(self, *a):
        pass


serveur = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Github)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
os.environ['ECP_GITHUB'] = base = f'http://127.0.0.1:{serveur.server_port}'
import maj  # noqa: E402


def publier(v, octets):
    tags.insert(0, v)
    pages[f'/{v}'] = octets
    pages[f'/contents?ref=c{v}'] = json.dumps([
        {'name': 'pc', 'sha': 'x', 'download_url': None},
        {'name': maj.EXE, 'sha': hashlib.sha1(b'blob %d\0' % len(octets) + octets).hexdigest(), 'download_url': f'{base}/{v}'}]).encode()


with tempfile.TemporaryDirectory() as d:
    exe = Path(d) / 'EVO-CarPlay (1).exe'  # renamed by a browser
    exe.write_bytes(VIEUX)
    assert maj.nouvelle('2.0', exe) is None and maj.nouvelle('2.5', exe) is None  # the last one, and one not published yet
    tags.append('essai')  # a tag that is no version
    publier('2.10', NEUF)  # after 2.5, not before
    v = maj.nouvelle('2.5', exe)
    assert v == ('2.10', f'{base}/2.10'), v
    maj.remplacer(exe, v[1])
    assert exe.read_bytes() == NEUF and exe.with_suffix('.vieux').read_bytes() == VIEUX and not exe.with_suffix('.neuf').exists()
    assert maj.nouvelle('2.5', exe) is None  # its own VERSION was not changed before it was published: it is that one all the same
    pages['/page'] = b'<html>'
    for url in ('/page', '/absent'):  # neither replaces the exe
        try:
            maj.remplacer(exe, base + url)
        except OSError:
            pass
        else:
            raise AssertionError(url)
        assert exe.read_bytes() == NEUF
    maj.API += '/prive'  # a private repository, as seen without an account
    try:
        maj.nouvelle('2.5', exe)
    except OSError as e:
        assert '404' in str(e), e
    else:
        raise AssertionError('404')
print('OK')
