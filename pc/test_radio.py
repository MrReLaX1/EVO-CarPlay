"""Checks radio.py without a sound nor the network: the orders of the screen, on a made-up process.
usage: py -3.14 test_radio.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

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
    assert R.etat() is None and R.pid() is None and json.loads(R.liste)[0] == ['nrj', 'NRJ', r.STATIONS['nrj'][1]]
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
print('OK')
