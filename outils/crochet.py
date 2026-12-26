"""EVO-CarPlay hook: adds one <script> line to a page inside AC EVO's content.kspkg (a car screen page: ecp.js,
the HUD uiresources\\hud.html: ecp-hud.js), rewriting the page in place at the same size (CRLF -> LF and
indentation removed make the room), so the file table is never touched. The script it loads lives in
Saved Games\\ACE\\mods\\uiresources\\ecp.
usage: python -I crochet.py <content.kspkg> <page path in the package> test|poser|retirer <backup folder>
  test     shows the page as it would be written, writes nothing
  poser    saves the original bytes in the backup folder, then writes the page
  retirer  writes the saved original bytes back"""
import ctypes, hashlib, json, os, re, sys
from ctypes import wintypes
sys.path.insert(0, os.path.dirname(__file__))
from kspkg import load, unxor

HOOK = b"<script src='coui://uiresources/ecp/ecp.js'></script>\n"
HUD_HOOK = b"<script src='coui://uiresources/ecp/ecp-hud.js'></script>\n"


def hook_for(name):
    return HUD_HOOK if name.lower().endswith('hud.html') else HOOK


def hooked(page, size, hook=HOOK):
    lines = page.replace(b'\r\n', b'\n').split(b'\n')
    text = b'\n'.join(l.strip() for l in lines if l.strip())
    assert text.count(b'</body>') == 1, 'pas un seul </body> dans la page'
    text = text.replace(b'</body>', hook + b'</body>') + b'\n'
    assert len(text) <= size, f'la page crochetée fait {len(text)} octets, la place est de {size}'
    return text + b' ' * (size - len(text))  # trailing spaces after </html> are ignored by the parser


class Processus(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [('taille', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD), ('tas', ctypes.c_size_t),
                ('module', wintypes.DWORD), ('fils', wintypes.DWORD), ('parent', wintypes.DWORD), ('priorite', wintypes.LONG),
                ('drapeaux', wintypes.DWORD), ('nom', wintypes.WCHAR * 260)]


def game_running(nom='AssettoCorsaEVO.exe'):
    """The game's process number, 0 when it is closed, in Windows' own list: a few ms, when running tasklist takes 0.2 s."""
    k = ctypes.WinDLL('kernel32')
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = wintypes.HANDLE, ctypes.POINTER(Processus)
    k.CloseHandle.argtypes = wintypes.HANDLE,
    liste, p = k.CreateToolhelp32Snapshot(2, 0), Processus(ctypes.sizeof(Processus))
    try:
        ok = k.Process32FirstW(liste, p)
        while ok and p.nom.lower() != nom.lower():
            ok = k.Process32NextW(liste, p)
        return p.pid if ok else 0
    finally:
        k.CloseHandle(liste)


def run(pkg, name, cmd, bdir, check_game=True, paquet=None):
    """paquet: what load(pkg) gave, to read the file table once for many pages (writing never moves anything)."""
    f, key, table = paquet or load(pkg)
    flag, size, off = table[name]
    f.seek(off)
    enc = f.read(size)
    if not paquet:
        f.close()
    plain = unxor(enc, 0, key)
    hook = hook_for(name)
    backup = os.path.join(bdir, re.sub(r'[\\/:]', '_', name) + '.json')
    saved = json.load(open(backup)) if os.path.exists(backup) else None

    if cmd == 'test':
        if hook in plain:
            print('already hooked')
            return
        new = hooked(plain, size, hook)
        print(f'{name}: {size} bytes at offset {off}, the hooked page fills {len(new.rstrip())} of them\n')
        print(new.decode())
        return

    assert not (check_game and game_running()), 'ferme le jeu d’abord'
    if cmd == 'poser':
        if hook in plain:
            print('already hooked')
            return 'already hooked'
        # saved again each time: after a game update the page is no longer the one saved before
        os.makedirs(bdir, exist_ok=True)
        with open(backup, 'w') as b:
            json.dump({'package': pkg, 'package_size': os.path.getsize(pkg), 'page': name, 'offset': off,
                       'size': size, 'original': enc.hex(), 'sha256': hashlib.sha256(enc).hexdigest()}, b, indent=1)
        new = unxor(hooked(plain, size, hook), 0, key)
    elif cmd == 'retirer':
        if hook not in plain:  # never hooked, or given back by a game update
            print('not hooked')
            return 'not hooked'
        assert saved and saved['offset'] == off and saved['size'] == size, 'pas de sauvegarde pour cette page'
        new = bytes.fromhex(saved['original'])
        assert hashlib.sha256(new).hexdigest() == saved['sha256'], 'sauvegarde abîmée'
        assert unxor(enc, 0, key) == hooked(unxor(new, 0, key), size, hook), \
            'la page a changé depuis la sauvegarde'
    else:
        sys.exit(__doc__)

    with open(pkg, 'r+b') as w:
        w.seek(off)
        assert w.read(size) == enc
        w.seek(off)
        w.write(new)
    with open(pkg, 'rb') as r:
        r.seek(off)
        assert r.read(size) == new, 'relecture différente'
    print(cmd, 'done:', name)
    return 'done'


if __name__ == '__main__':
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    run(*sys.argv[1:5])
