"""Checks radio.py without a sound nor the network: the orders of the screen, on a made-up process, then the logos, on made-up pictures.
usage: py -3.14 test_radio.py"""
import base64
import io
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image

import radio as r

FAUX = '''import json, sys
for l in sys.stdin:
    o = json.loads(l)
    print("vu", json.dumps(o), file=sys.stderr, flush=True)
    if o["url"]: print("charge\\npanne" if "mort" in o["url"] else "charge\\njoue", flush=True)'''


def attendre(test):
    fin = time.monotonic() + 8
    while not test():
        assert time.monotonic() < fin, (R.etat(), dit)
        time.sleep(.01)


assert all(len(s) == 3 and s[1][0] == '#' and s[2].startswith('http') for s in r.STATIONS.values())
for texte, nom, attendu in (('SKYROCK - Cut Killer Show', 'Skyrock', 'Cut Killer Show'), ('BLU CANTRELL & SEAN PAUL - BREATHE', 'Contact', 'BLU CANTRELL & SEAN PAUL - BREATHE'),
                            ('9999999 - 9999999', 'Nostalgie', ''), ('Now Playing info goes here', 'OÜI FM', ''), ('Unknown - ,', 'Tropiques FM', ''), ('  ', 'RTL', ''),
                            ('Skyrock en Non Stop', 'Skyrock', 'Skyrock en Non Stop'), ('Mika - Relax', 'M Radio', 'Mika - Relax')):
    assert r.propre(texte, nom) == attendu, (texte, r.propre(texte, nom))

lus, cherches, dit = [], [], []
r.titre = lambda url: lus.append(url) or 'Un titre'
r.curl = lambda *a, **k: cherches.append(a) or type('C', (), {'communicate': lambda self: (json.dumps([{'url_resolved': 'http://ailleurs'}]), None)})()
with tempfile.TemporaryDirectory() as d:
    f, envoye = Path(d) / 'radio.json', []
    R = r.Radio([sys.executable, '-c', FAUX], f, dit.append)
    envoyer = R.envoyer
    R.envoyer = lambda: (envoyer(), envoye.append((R.url if R.joue else None, R.vol, R.bas)))
    assert R.etat() is None and R.pid() is None and json.loads(R.liste({'nrj': 'data:x'}))[:2] == [
        ['nrj', 'NRJ', r.STATIONS['nrj'][1], 'data:x'], ['skyrock', 'Skyrock', r.STATIONS['skyrock'][1], '']]
    assert not R.ordre('format c:') and R.etat() is None
    assert R.ordre('rtl')  # a station: its sound, then its title
    attendre(lambda: R.etat()['live'] and R.etat()['title'] == 'Un titre')
    assert R.etat() == {'id': 'rtl', 'title': 'Un titre', 'playing': True, 'live': True, 'down': False, 'vol': 60} and R.pid() == R.p.pid
    p = R.p
    assert R.ordre('next') and R.id == 'rtl2' and R.etat()['title'] == '' and R.pid() == p.pid  # the same process: the car keeps its sound
    assert R.ordre('prev') and R.ordre('prev') and R.id == 'fun'
    for _ in range(6):
        assert not R.ordre('vol+')
    assert R.vol == 100 and not R.ordre('vol-') and R.vol == 90
    assert not R.ordre('toggle') and R.pid() is None and R.etat()['playing'] is False and R.id == 'fun'
    assert R.ordre('toggle') and R.id == 'fun' and R.p is p
    R.baisser(True)
    assert envoye[-1] == (r.STATIONS['fun'][2], 90, True)
    R.baisser(False)
    r.STATIONS['fip'] = 'FIP', '#c026d3', 'http://mort'  # it moved: found again through the directory
    R.ordre('fip')
    attendre(lambda: R.etat()['live'])
    assert R.url == 'http://ailleurs' and 'name=FIP' in cherches[0], (R.url, cherches)
    R.arreter()
    assert R.etat() is None and p.poll() is not None and R.pid() is None
    R = r.Radio([sys.executable, '-c', FAUX], f, dit.append)  # the next start: the same station, as loud
    assert R.vol == 90 and R.ordre('toggle') and R.id == 'fip'
    R.arreter()
    f.write_text('{"id": "rien", "vol": "x"}')
    assert r.Radio([], f, dit.append).derniere == 'nrj'


# the logos: one for each station, made square
def image(w, h, fond, boite=None, couleur='#0000ff'):
    im = Image.new('RGBA', (w, h), fond)
    if boite:
        im.paste(couleur, boite)
    b = io.BytesIO()
    im.save(b, 'PNG')
    return b.getvalue()


assert set(r.LOGOS) == set(r.STATIONS) and all(x[0].startswith('https://') for x in r.LOGOS.values())
BLEU, BLANC, NOIR = (0, 0, 255), (255, 255, 255), (0, 0, 0)
for octets, reste, points in (
        (image(200, 100, '#0000ff'), (), {(0, 192): BLEU, (383, 192): BLEU, (192, 40): BLANC}),  # a wide one: its whole width, white above
        (image(300, 300, (0, 0, 0, 0), (100, 100, 200, 200)), (), {(0, 0): BLEU, (383, 383): BLEU}),  # its empty edges left out
        (image(90, 90, '#0000ff'), (.25, '#000000'), {(90, 192): NOIR, (102, 192): BLEU, (281, 192): BLEU, (293, 192): NOIR}),
        (image(100, 100, '#ff0000', (4, 4, 96, 96)), (-.05,), {(0, 0): BLEU, (383, 383): BLEU})):  # its frame cut off
    c = r.carre(octets, *reste)
    assert c.size == (384, 384) and all(c.getpixel(p) == v for p, v in points.items()), (reste, [c.getpixel(p) for p in points])

pris = []
r.curl = lambda *a, **k: pris.append(a[-1]) or type('C', (), {'communicate': lambda self: (b'<html>404</html>' if a[-1] == 'mort' else image(50, 50, '#0000ff'), None)})()
r.LOGOS.clear()
r.LOGOS.update(nrj=('a',), rtl=('b', .1), fip=('mort',))
with tempfile.TemporaryDirectory() as d:
    del dit[:]
    L, marche = r.Logos(Path(d) / 'logos', dit.append), threading.Event()
    assert L.url('nrj', 96) == ''
    L.chercher(marche)
    assert sorted(pris) == ['a', 'b', 'mort'] and set(L.petits) == {'nrj', 'rtl'} and L.url('fip', 96) == '' and L.url('skyrock', 96) == ''
    assert dit == ['Logo de FIP : UnidentifiedImageError', 'Logos des radios : 2 sur 3, 3 à prendre'], dit
    assert Image.open(io.BytesIO(base64.b64decode(L.petits['nrj'].split(',', 1)[1]))).size == (96, 96)
    del pris[:]
    r.LOGOS['rtl'] = 'b', .2  # its line changed: fetched again, the old one gone
    r.Logos(Path(d) / 'logos', dit.append).chercher(marche)
    assert sorted(pris) == ['b', 'mort'] and len(list((Path(d) / 'logos').iterdir())) == 2
    r.LOGOS['skyrock'] = 'c',
    marche.set()  # the app is closing
    del pris[:]
    r.Logos(Path(d) / 'logos', dit.append).chercher(marche)
    assert pris == []
print('OK')
