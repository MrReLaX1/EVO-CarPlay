"""Self-check for evo_carplay.py on a fake game, its window never shown: its buttons put the app in the game and take it
out, the PC part follows (it reads Windows' real player, and is never told anything here), what is clicked for the music, the
radio or the style is asked in the words of the car's screen, and the steering wheel is only touched once one of its settings is picked
(test_volant.py does the rest). Writes only in the work folder.
usage: py -3.14 test_evo_carplay.py <a real page> <empty work folder>"""
import hashlib
import json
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
evo.radio.LOGOS.clear()  # nothing is fetched here
assert str(inst.ECP).startswith(str(work))
avant = build(pkg, [(p, page) for p in inst.PAGES])
(work / 'ACE' / 'mods' / 'uiresources').mkdir(parents=True)
evo.pystray = SimpleNamespace(Icon=lambda *a: SimpleNamespace(run_detached=lambda: None, stop=lambda: None, notify=lambda *a: None, update_menu=lambda: None),
                              Menu=lambda *a: None, MenuItem=lambda *a, **k: None)
evo.Fenetre.ouvrir = lambda self: self.travailler('etat')
f = evo.Fenetre(evo.ctypes.windll.kernel32.CreateEventW(None, False, False, None))
f.root.report_callback_exception = lambda *e: (traceback.print_exception(*e), os._exit(1))
titre, detail = lambda: f.tr(f.titre), lambda: f.detail


def attendre(quoi, s=15):
    fin = time.monotonic() + s
    while not quoi():
        assert time.monotonic() < fin, titre() + ' / ' + detail()
        f.root.update()
        f.tic()  # a hidden window is not looked after by itself
        time.sleep(.01)


def souris(x, y, *evenements):
    for ev in ('<Motion>', *evenements):
        f.c.event_generate(ev, x=round(x * f.d.k), y=round(y * f.d.k))
    f.root.update()


def clic(nom, dx=0):
    x0, y0, x1, y1 = f.zones[nom].boite
    souris((x0 + x1) / 2 + dx, (y0 + y1) / 2, '<Button-1>', '<ButtonRelease-1>')


def textes():
    return [f.c.itemcget(i, 'text') for i in f.c.find_withtag('vif') if f.c.type(i) == 'text']


sha = lambda: hashlib.sha256(pkg.read_bytes()).hexdigest()
vivant = lambda: bool(f.pc and f.pc.is_alive())
attendre(lambda: titre() == 'Pas installé')
assert not vivant() and detail() == '21 voitures' and {'Installer', evo.NOM} <= set(textes())
f.c.winfo_id()  # a window never shown has none yet, and gets no event
assert list(f.zones) == ['musique', 'reglages', 'astuces', 'langue', 'action']  # no radio, nothing to pilot
clic('reglages')
assert 'journal' in f.zones and 'retirer' not in f.zones and 'style a' not in f.zones
regles, refus = [], []


def regler(jeu, reste):  # the running game: a made-up one
    regles.append((jeu, reste))
    if refus:
        raise refus[0]


def deux_secondes():  # over the time between two looks at the game
    fin = time.monotonic() + 2.3
    attendre(lambda: time.monotonic() > fin)


evo.volant.regler = regler
assert not f.volant and not evo.VOLANT.exists()  # the smooth wheel is off until it is asked for
inst.crochet.game_running = lambda: 7
deux_secondes()
assert not regles
clic('volant 3')
attendre(lambda: regles == [(7, .97)])
assert f.volant == 3 == evo.volant_garde()
deux_secondes()
assert len(regles) == 1  # done once in that game
inst.crochet.game_running = lambda: 8
attendre(lambda: regles[1:] == [(8, .97)])  # and again in the next one
for n, reste in enumerate(evo.volant.RESTES, 1):  # from one to the other while it runs
    clic(f'volant {n}')
    attendre(lambda: regles[-1] == (8, reste))
    assert f.volant == n == evo.volant_garde()
evo.VOLANT.write_text('')
assert evo.volant_garde() == 3  # what the 4.4 left
clic('volant 0')
attendre(lambda: regles[-1] == (8, None))
assert not f.volant and not evo.VOLANT.exists() and not evo.volant_garde()
for refus[:], mot, fois in (([LookupError('x')], 'Pas possible avec cette version du jeu.', 1), ([OSError('x')], 'Windows refuse l’accès au jeu.', 2)):
    del regles[:]
    clic('volant 5')
    attendre(lambda: mot in textes())
    deux_secondes()
    assert len(regles) == fois and {r[1] for r in regles} == {.99}  # an unknown version stays so, a game that starts is tried again
    clic('volant 0')
    attendre(lambda: regles[-1] == (8, None) and mot not in textes())
del refus[:]
clic('volant 2')  # left on: taking the app out turns it off
inst.crochet.game_running = lambda: True
clic('action')
attendre(lambda: detail() == 'Ferme le jeu d’abord.')
assert sha() == avant and not inst.ECP.exists()
inst.crochet.game_running = lambda: False
clic('action')
attendre(lambda: titre() == 'Installé' and vivant() and list(inst.ECP.glob('m-*.json')))
assert sha() != avant and len(inst.etat(pkg)[0]) == evo.N and f'EVO-CarPlay v{evo.VERSION}' in textes() and 'action' not in f.zones


# the PC part: at ease while the game is closed, twenty times a second as soon as it runs
def rythme():
    fin = time.monotonic() + 2.5  # over the two seconds between two looks at the game
    attendre(lambda: time.monotonic() > fin)
    n = max(int(m.stem[2:]) for m in inst.ECP.glob('m-*.json'))
    vus, fin = set(), time.monotonic() + 1
    attendre(lambda: vus.update(m.name for m in inst.ECP.glob('m-*.json') if int(m.stem[2:]) > n) or time.monotonic() > fin)
    return len(vus)


# the language: French, then English by the flag and its list; the window, the car's screen and the next start follow
ecran = lambda: evo.chanson(inst.ECP).get('lang')
demandes, tr = set(), f.tr
f.tr = lambda t: (demandes.add(t), tr(t))[1]
assert evo.langue_gardee() == 'fr' and ecran() is None and 'en' not in f.zones
clic('langue')
assert f.depliee and 'en' in f.zones
souris(500, 200, '<Button-1>', '<ButtonRelease-1>')  # beside it: closed, nothing chosen, nothing pressed under it
assert not f.depliee and f.langue == 'fr' and f.page == 'reglages'
montres = []
evo.montrer_journal = lambda: montres.append(1)
f.cle = None  # drawn again, with that one
f.tic()
clic('journal')
assert montres == [1] and {'Journal', 'Ouvrir', 'Désinstaller', 'Volant fluide à la manette'} <= set(textes()) and f.volant
assert evo.HAUT_PAGE + sum(f.decor[2]) <= evo.PAGE[3]  # four rows, above the card


def astuces(nom):  # all of them, whole, and above the card
    clic('astuces')
    vus = textes()
    assert nom in vus and not [t for t in vus if t.endswith('…')]
    for titre_, texte in evo.ASTUCES[f.langue]:
        assert titre_ in vus and ' '.join(texte.split()) in ' '.join(vus), titre_
    assert evo.HAUT_PAGE + sum(f.decor[2]) <= evo.PAGE[3]
    clic('reglages')


assert len(evo.ASTUCES['fr']) == len(evo.ASTUCES['en'])
astuces('Astuces')
clic('langue'), clic('en')
astuces('Tips')
assert not f.depliee and titre() == 'Installed' and {'Settings', 'Log', 'Open', 'Uninstall', 'Remove from the game'} <= set(textes())
assert evo.langue_gardee() == 'en'
attendre(lambda: ecran() == 'en')
assert rythme() <= 3
inst.crochet.game_running = lambda: True
assert rythme() >= 17
inst.crochet.game_running = lambda: False
# the car's style, through the PC part, which keeps it and tells the car's screen
clic('style b')
attendre(lambda: f.style == 'b' and evo.chanson(inst.ECP).get('style', [0, ''])[1] == 'b')
assert json.loads((inst.ECP / 'choix.json').read_text(encoding='utf-8')) == {'style': 'b'}
clic('retirer'), clic('retirer')  # a double click only asks
assert {'Remove everything from the game?', 'Yes, remove all'} <= set(textes()) and not f.occupe
time.sleep(.7)
clic('retirer')
attendre(lambda: titre() == 'Not installed')
assert sha() == avant and not inst.ECP.exists() and not vivant() and detail() == '21 cars' and 'Install' in textes()
assert not evo.REGLAGE.exists()  # gone with the rest, and back with the app
assert not f.volant and not evo.VOLANT.exists()  # this one is gone for good
clic('action')
attendre(lambda: titre() == 'Installed' and vivant() and evo.langue_gardee() == 'en')
f.nouvelle = ('9.9', '')
f.ecrire()
assert titre() == 'Update needed' and {'Version 9.9 available', 'Update', 'Uninstall'} <= set(textes())
f.nouvelle = None

# what is clicked for the music and the radio; f.ordonner is cut: the real player is told nothing
dits, vraie = [], evo.chanson
f.ordonner = dits.append
joue = {'title': 'Un titre bien trop long pour tenir sur une seule ligne, et même sur deux, dans la fenêtre', 'artist': 'A', 'album': '', 'playing': True,
        'pos': 61.0, 'dur': 200.0, 'at': int(time.time() * 1000), 'art': '', 'lecteur': 'Spotify', 'vol': 60}
evo.chanson = lambda ecp: joue
clic('musique')
lignes = [t for t in textes() if t.startswith(('Un titre', 'pour', 'ligne')) or t.endswith('…')]
assert {'Spotify', 'A'} <= set(textes()) and any(t.startswith('1:0') for t in textes()) and len(lignes) == 2 and lignes[1].endswith('…'), textes()
for nom in ('prev', 'lire', 'next'):
    clic(nom)
assert dits == ['media prev', 'media toggle', 'media next']
clic('volume', -24)  # a quarter of the line back from its middle
assert dits[3:] == ['media vol=25'] and f.niveau() == 25  # shown before the player has moved
x0, y0, x1, y1 = f.zones['volume'].boite
souris(x0 + 8, y0 + 10, '<Button-1>')
for x in (x0 + 8 + 48, x1 + 200):  # held and pulled past its end
    f.c.event_generate('<B1-Motion>', x=round(x * f.d.k), y=round(y0 * f.d.k))
f.c.event_generate('<ButtonRelease-1>', x=0, y=0)
assert dits[4:] == ['media vol=0', 'media vol=50', 'media vol=100'], dits
while f.cadre != 'lire':  # by the keyboard
    f.suivante(1)
f.agir(f.cadre)
assert dits[-1] == 'media toggle'
joue = {**joue, 'playing': False, 'radio': {'id': 'nova', 'title': '', 'playing': True, 'live': False, 'down': False, 'vol': 40}}
f.tic()
assert {'Radio', 'LIVE'} <= set(textes()) and textes().count('Nova') == 2 and 'Spotify' not in textes()  # its title, and its name for a cover


def logo(ident):
    c = evo.radio.Logos(inst.ECP / 'logos').chemin(ident)
    c.parent.mkdir(exist_ok=True)
    evo.Image.new('RGB', (384, 384), '#0055a4').save(c)


logo('nova')
f.tic()
assert textes().count('Nova') == 1  # its logo has come: it is the cover
del dits[:]
clic('lire'), clic('volume')
assert dits == ['radio toggle', 'radio vol=50']
clic('radio')
lettres = textes().count('N')
logo('nrj')
f.tic()
assert lettres == 2 and textes().count('N') == 1  # only Nostalgie's is left
vues, pages = [], 0
while f'station {next(iter(evo.radio.STATIONS))}' not in f.zones or not pages:  # round all its pages
    for nom in [z for z in f.zones if z.startswith('station ')]:
        clic(nom)
        vues.append(dits.pop())
    pages += 1
    clic('apres')
assert pages == 3 and vues == ['radio toggle' if i == 'nova' else f'radio {i}' for i in evo.radio.STATIONS] and 'Connecting' not in textes()
clic('apres')
assert 'Connecting' in textes()
for etat, mot in (({'live': True}, 'Live'), ({'playing': False}, 'Paused'), ({'down': True}, 'Unavailable')):
    joue = {**joue, 'radio': {**joue['radio'], **etat}}
    f.tic()
    assert mot in textes(), (mot, textes())
clic('musique')
assert 'Station unavailable' in textes()
joue = {}
f.tic()
assert 'Nothing playing' in textes() and 'lire' not in f.zones
evo.chanson = vraie
clic('langue'), clic('fr')
assert titre() == 'Installé' and evo.langue_gardee() == 'fr'
attendre(lambda: list(inst.ECP.glob('m-*.json')) and ecran() is None)
connus = set(evo.ANGLAIS) | set(inst.VOITURES.values()) | {f'{evo.NOM} v{evo.VERSION}'}
assert not [t for t in demandes - connus if t and not t[0].isdigit() and not t.startswith('Version ')], demandes - connus
# the game's file held by another program: said, and nothing offered
f.fichiers = ''
inst.etat = lambda jeu: open(work)  # PermissionError
f.travailler('etat')
attendre(lambda: titre() == 'Jeu illisible')
assert 'action' not in f.zones
# the log: kept from one start to the next, cut short when it grows, the user's folder left out
evo.JOURNAL = work / 'essai.log'
evo.JOURNAL.write_text('\n'.join(f'ligne {i}' for i in range(60_000)), encoding='utf-8')
j = evo.Journal()
print(f"{Path.home()}\\x", FileNotFoundError(2, 'absent', str(Path.home() / 'y')), file=j)
t = evo.JOURNAL.read_text(encoding='utf-8')
assert 250_000 < len(t) < 400_000 and t.startswith('ligne ') and t.endswith("~\\x [Errno 2] absent: '~\\\\y'\n") and Path.home().name not in t, t[-200:]
f.file.put((f.quitter,))  # as the icon's menu does
f.root.mainloop()
print('OK: in, the PC part at work, the music and the radio asked for, asked twice, out, the package as it was')
