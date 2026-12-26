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
sys.modules['son'] = SimpleNamespace(trouver=lambda joueur: None)  # the real Spotify's window stays as it is
import evo_carplay as evo  # noqa: E402
from faux_paquet import build  # noqa: E402

inst = evo.inst
assert str(inst.ECP).startswith(str(work))
avant = build(pkg, [(p, page) for p in inst.PAGES])
(work / 'ACE' / 'mods' / 'uiresources').mkdir(parents=True)
evo.pystray = SimpleNamespace(Icon=lambda *a: SimpleNamespace(run_detached=lambda: None, stop=lambda: None, notify=lambda *a: None, update_menu=lambda: None),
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


# the language: French, then English by the flag and its list; the window, the car's screen and the next start follow
f.c.winfo_id()  # a window never shown has none yet, and gets no event


def clic(x, y):
    for ev in ('<Motion>', '<ButtonRelease-1>'):
        f.c.event_generate(ev, x=round(x * f.d.k), y=round(y * f.d.k))
    f.root.update()


drapeau, francais, english = (690, 80), (620, 123), (620, 157)
ecran = lambda: evo.chanson(inst.ECP).get('lang')
boutons = lambda: [b.cget('text') for b, place in zip(f.boutons, f.places) if f.c.itemcget(place, 'state') == 'normal']
demandes, tr = set(), f.tr
f.tr = lambda t: (demandes.add(t), tr(t))[1]
assert evo.langue_gardee() == 'fr' and ecran() is None and boutons() == ['Désinstaller']
clic(*english)  # nothing there while the list is closed
assert f.langue == 'fr' and not f.depliee
clic(*drapeau)
assert f.depliee
clic(300, 200)  # beside it: closed, nothing chosen
assert not f.depliee and f.langue == 'fr'
montres = []
evo.montrer_journal = lambda: montres.append(1)
clic(40, 424)  # « Journal »
assert montres == [1] and not f.depliee and f.c.itemcget(f.lien, 'text') == 'Journal'
clic(*drapeau), clic(*english)
assert not f.depliee and titre() == 'Installed' and detail() == 'EVO-CarPlay PC is running' and boutons() == ['Uninstall']
assert evo.langue_gardee() == 'en' and f.c.itemcget(f.lien, 'text') == 'Log'
attendre(lambda: ecran() == 'en')
assert rythme() <= 3
inst.crochet.game_running = lambda: True
assert rythme() >= 17
inst.crochet.game_running = lambda: False
f.desinstaller(), f.desinstaller()  # a double click only asks
f.root.update()
assert detail() == 'Remove everything from the game?' and boutons() == ['Yes, remove all'] and not f.occupe
time.sleep(.7)
f.desinstaller()
attendre(lambda: titre() == 'Not installed')
assert sha() == avant and not inst.ECP.exists() and not vivant() and detail() == '21 cars' and boutons() == ['Install']
assert not evo.REGLAGE.exists()  # gone with the rest, and back with the app
f.installer()
attendre(lambda: titre() == 'Installed' and vivant() and evo.langue_gardee() == 'en')
f.nouvelle = ('9.9', '')
f.ecrire()
assert titre() == 'Update needed' and detail() == 'Version 9.9 available' and boutons() == ['Update', 'Uninstall']
f.nouvelle = None
clic(*drapeau), clic(*francais)
assert titre() == 'Installé' and evo.langue_gardee() == 'fr'
attendre(lambda: list(inst.ECP.glob('m-*.json')) and ecran() is None)
assert not [t for t in demandes - set(evo.ANGLAIS) - set(inst.VOITURES.values()) if t and not t[0].isdigit() and not t.startswith('Version ')], demandes
# the game's file held by another program: said, and nothing offered
f.fichiers = ''
inst.etat = lambda jeu: open(work)  # PermissionError
f.travailler('etat')
attendre(lambda: titre() == 'Jeu illisible')
# the log: kept from one start to the next, cut short when it grows, the user's folder left out
evo.JOURNAL = work / 'essai.log'
evo.JOURNAL.write_text('\n'.join(f'ligne {i}' for i in range(60_000)), encoding='utf-8')
j = evo.Journal()
print(f"{Path.home()}\\x", FileNotFoundError(2, 'absent', str(Path.home() / 'y')), file=j)
t = evo.JOURNAL.read_text(encoding='utf-8')
assert 250_000 < len(t) < 400_000 and t.startswith('ligne ') and t.endswith("~\\x [Errno 2] absent: '~\\\\y'\n") and Path.home().name not in t, t[-200:]
f.file.put((f.quitter,))  # as the icon's menu does
f.root.mainloop()
print('OK: in, the PC part at work, asked twice, out, the package as it was')
