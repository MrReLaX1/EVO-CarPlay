"""Self-check for evo_carplay.py on a fake game, its window never shown: its buttons put the app in the game and take it
out, and the PC part follows (it reads Windows' real player). Writes only in the work folder.
usage: py -3.14 test_evo_carplay.py <a real page> <empty work folder>"""
import hashlib
import os
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

page, work = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).resolve()
pkg = work / 'fake.kspkg'
os.environ['ECP_ACE'], os.environ['ECP_JEU'] = str(work / 'ACE'), str(pkg)  # read when installation.py loads
import evo_carplay as evo  # noqa: E402
from faux_paquet import build  # noqa: E402

inst = evo.inst
assert str(inst.ECP).startswith(str(work))
avant = build(pkg, [(p, page) for p in inst.PAGES])
(work / 'ACE' / 'mods' / 'uiresources').mkdir(parents=True)
evo.pystray = SimpleNamespace(Icon=lambda *a: SimpleNamespace(run_detached=lambda: None, stop=lambda: None, notify=lambda *a: None),
                              Menu=lambda *a: None, MenuItem=lambda *a, **k: None)
evo.Fenetre.ouvrir = lambda self: self.travailler('etat')
f = evo.Fenetre(evo.ctypes.windll.kernel32.CreateEventW(None, False, False, None))
f.root.report_callback_exception = lambda *e: (traceback.print_exception(*e), os._exit(1))


def attendre(quoi, s=15):
    fin = time.monotonic() + s
    while not quoi():
        assert time.monotonic() < fin, f.c.itemcget(f.titre, 'text') + ' / ' + f.c.itemcget(f.detail, 'text')
        f.root.update()
        time.sleep(.01)


titre = lambda: f.c.itemcget(f.titre, 'text')
sha = lambda: hashlib.sha256(pkg.read_bytes()).hexdigest()
vivant = lambda: bool(f.pc and f.pc.is_alive())
attendre(lambda: titre() == 'Pas installé')
assert not vivant()
detail = lambda: f.c.itemcget(f.detail, 'text')
inst.crochet.game_running = lambda: True
f.installer()
attendre(lambda: detail() == 'Ferme le jeu d’abord.')
assert sha() == avant and not inst.ECP.exists()
inst.crochet.game_running = lambda: False
f.installer()
attendre(lambda: titre() == 'Installé' and vivant() and evo.chanson(inst.ECP) is not None and list(inst.ECP.glob('m-*.json')))
assert sha() != avant and len(inst.etat(pkg)[0]) == evo.N
# the PC part: at ease while the game is closed, twenty times a second as soon as it runs
def rythme():
    fin = time.monotonic() + 2.5  # over the two seconds between two looks at the game
    attendre(lambda: time.monotonic() > fin)
    n = max(int(m.stem[2:]) for m in inst.ECP.glob('m-*.json'))
    vus, fin = set(), time.monotonic() + 1
    attendre(lambda: vus.update(m.name for m in inst.ECP.glob('m-*.json') if int(m.stem[2:]) > n) or time.monotonic() > fin)
    return len(vus)


assert rythme() <= 3
inst.crochet.game_running = lambda: True
assert rythme() >= 17
inst.crochet.game_running = lambda: False
f.desinstaller(), f.desinstaller()  # a double click only asks
f.root.update()
assert detail() == 'Tout retirer du jeu ?' and not f.occupe
time.sleep(.7)
f.desinstaller()
attendre(lambda: titre() == 'Pas installé')
assert sha() == avant and not inst.ECP.exists() and not vivant()
# the game's file held by another program: said, and nothing offered
f.fichiers = ''
inst.etat = lambda jeu: open(work)  # PermissionError
f.travailler('etat')
attendre(lambda: titre() == 'Jeu illisible')
f.file.put((f.quitter,))  # as the icon's menu does
f.root.mainloop()
print('OK: in, the PC part at work, asked twice, out, the package as it was')
