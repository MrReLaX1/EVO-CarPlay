"""Checks the parts of ecp_pc.py that don't need Windows' media session.
usage: py -3.14 test_ecp_pc.py"""
import base64
import datetime as dt
import io
import json
import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

import ecp_pc as e

UTC = dt.timezone.utc

# Apple Music: « artist — album » in the artist field; position rounded and kept inside the track
s = e.etat('Titre', 'Artiste — Album', '', True, 64.04, 212.0, 'ab12', 1000)
assert s == {'title': 'Titre', 'artist': 'Artiste', 'album': 'Album', 'playing': True, 'pos': 64.0,
             'dur': 212.0, 'at': 1000, 'art': 'ab12'}, s
assert e.etat('', 'x', '', False, 0, 0, '', 0) == {}
assert e.etat('T', 'A', 'B', False, 300, 212, '', 0)['pos'] == 212
assert e.etat('T', 'A', 'B', False, 30, 0, '', 0)['pos'] == 30  # a stream without length

# position: moved on only while playing, never from a nonsense date
now = dt.datetime(2026, 12, 19, 23, 0, 0, tzinfo=UTC)
tl = SimpleNamespace(position=dt.timedelta(seconds=10), last_updated_time=now - dt.timedelta(seconds=5))
assert e.position(tl, True, now) == 15
assert e.position(tl, False, now) == 10
tl.last_updated_time = dt.datetime(1601, 1, 1, tzinfo=UTC)
assert e.position(tl, True, now) == 10

# which player: Spotify or Apple Music only, the playing one first, Windows' current one breaks ties
def ses(i, playing):
    return SimpleNamespace(source_app_user_model_id=i, playing=playing)


def playing(s):
    return s.playing


brave, spot, am = ses('Brave', True), ses('Spotify.exe', False), ses('AppleInc.AppleMusicWin_nzyj5cx40ttqa!App', False)
assert e.choisir([brave, spot], 'Brave', playing) is spot  # a video in the browser never shows
assert e.choisir([brave], 'Brave', playing) is None
assert e.choisir([spot, am], 'AppleInc.AppleMusicWin_nzyj5cx40ttqa!App', playing) is am  # both paused: current
am.playing = True
assert e.choisir([spot, am], 'Spotify.exe', playing) is am  # the one playing wins
spot.playing = True
assert e.choisir([am, spot], 'Spotify.exe', playing) is spot  # both playing: current
store = ses('SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify', False)
assert e.source(store) == 'Spotify' and e.source(am) == 'Apple Music' and e.source(brave) is None

# covers: always a JPEG data: URL, at most 512 px
for size, mode in (((300, 300), 'RGBA'), ((1000, 800), 'RGB')):
    buf = io.BytesIO()
    Image.new(mode, size, (200, 30, 90)).save(buf, 'PNG')
    url = e.data_url(buf.getvalue())
    head, b64 = url.split(',', 1)
    assert head == 'data:image/jpeg;base64', head
    im = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert im.format == 'JPEG' and max(im.size) == min(512, max(size)), (im.format, im.size)

# files: a new name each fifth of a second, the last 10 s kept, covers kept only while named
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    t = 9_000_000_000
    for n in range(t - 60, t + 1):
        e.ecrire(d, f'm-{n}.json', '{}')
    for a in ('old', 'prev', 'cur'):
        e.ecrire(d, f'art-{a}.txt', 'data:')
    e.ecrire(d, 'calibrage.json', '{}')
    e.nettoyer(d, t, ['prev', 'cur'])
    left = sorted(p.name for p in d.iterdir())
    want = sorted([f'm-{n}.json' for n in range(t - e.GARDE, t + 1)] + ['art-cur.txt', 'art-prev.txt', 'calibrage.json'])
    assert left == want, left
    e.nettoyer(d, t + e.GARDE + 1)  # start and stop: everything goes but the touch set-up
    assert [p.name for p in d.iterdir()] == ['calibrage.json']


# touch: the perspective from four points is exact, everywhere on the screen
def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


q = [(0.52, 0.60), (0.70, 0.58), (0.72, 0.75), (0.50, 0.78)]  # the four targets as seen on the monitor
h, g = e.homographie(q, e.CIBLES), e.homographie(e.CIBLES, q)
assert all(close(e.projeter(h, *p), c) for p, c in zip(q, e.CIBLES))
for uv in [(0.5, 0.5), (0, 0), (1, 1), (0.3, 0.9)]:
    assert close(e.projeter(h, *e.projeter(g, *uv)), uv)
assert e.convexe(q) and not e.convexe(q[::-1]) and not e.convexe([q[0], q[2], q[1], q[3]])
assert not e.convexe([q[0], q[0], q[2], q[3]])
SLIVER = [[0.66563, 0.76111], [0.76719, 0.77986], [0.77695, 0.7875], [0.65195, 0.76319]]  # 20/12, clicks beside the targets
assert not e.convexe(SLIVER)
assert not e.convexe([[0.65664, 0.74097], [0.78164, 0.74236], [0.67539, 0.81944], [0.64883, 0.79792]])  # 20/12, 2nd try
assert e.homographie([(0, 0), (1, 1), (2, 2), (3, 3)], e.CIBLES) is None  # four points on a line

# touch: the set-up, then taps; what the log says (car, clic, calib, media)
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / 'calibrage.json'
    t = e.Toucher(f)
    assert e.traiter(t, 'car ks_x', 0) is None and t.voiture == 'ks_x'
    assert t.etat(0) == {}
    e.traiter(t, 'clic 100 100 1000 500', 1000)  # not set up: the first click brings the first target
    assert t.etat(1000) == {'calib': 0}
    px = [(x * 1000, y * 500) for x, y in q]
    for i, (x, y) in enumerate(px):
        e.traiter(t, f'clic {x} {y} 1000 500', 2000 + 600 * i)
        if i < 3:  # the same target again while it moves on: still one corner
            e.traiter(t, f'clic {x + 3} {y} 1000 500', 2300 + 600 * i)
        assert t.etat(2300 + 600 * i) == ({'calib': i + 1} if i < 3 else {})
    assert json.loads(f.read_text(encoding='utf-8'))['ks_x']
    x, y = e.projeter(g, 0.5, 0.25)
    e.traiter(t, f'clic {x * 1000} {y * 500} 1000 500', 5000)
    taps = t.etat(5000)['taps']
    assert len(taps) == 1 and taps[0][0] == 5000 and close(taps[0][1:], (0.5, 0.25), 1e-4), taps
    e.traiter(t, f'clic {x * 1000} {y * 500} 1000 500', 5100)  # a double click is one touch
    e.traiter(t, 'clic 5 5 1000 500', 5400)  # beside the screen: nothing
    assert len(t.etat(5400)['taps']) == 1
    assert t.etat(6000) == {}  # each tap listed for a second
    # 20/12: a little past an edge (B's buttons line the bottom, A's the left) is pulled onto it; further out is beside
    x, y = e.projeter(g, -0.08, 1.04)
    e.traiter(t, f'clic {x * 1000} {y * 500} 1000 500', 7000)
    x, y = e.projeter(g, 0.5, 1.2)
    e.traiter(t, f'clic {x * 1000} {y * 500} 1000 500', 7200)
    assert [k[1:] for k in t.etat(7200)['taps']] == [[0.0, 1.0]]
    # kept for the next run; four clicks that make no screen start the set-up again
    t2 = e.Toucher(f)
    t2.voiture = 'ks_x'
    e.traiter(t2, 'calib', 0)
    for i, (x, y) in enumerate([px[0], px[2], px[1], px[3]]):
        e.traiter(t2, f'clic {x} {y} 1000 500', 300 * i)
    assert t2.etat(900) == {'calib': 0}
    # a sliver saved before the shape check counts as no set-up
    e.ecrire(f.parent, f.name, json.dumps({'ks_x': SLIVER}))
    t3 = e.Toucher(f)
    t3.voiture = 'ks_x'
    e.traiter(t3, 'clic 500 250 1000 500', 0)
    assert t3.etat(0) == {'calib': 0}
    # 20/12: the click that brings the game back (2 ms after the game's line) is no corner, the set-up goes on;
    # back by the keyboard, the next click a second later is one
    t4 = e.Toucher(Path(d) / 'vide.json')
    t4.voiture = 'ks_x'
    e.traiter(t4, 'clic 500 250 1000 500', 0)
    e.traiter(t4, f'clic {px[0][0]} {px[0][1]} 1000 500', 300)
    assert t4.etat(300) == {'calib': 1}
    e.traiter(t4, 'retour', 9000)
    e.traiter(t4, f'clic {px[1][0]} {px[1][1]} 1000 500', 9002)
    assert t4.etat(9002) == {'calib': 1}
    e.traiter(t4, 'retour', 20000)
    e.traiter(t4, f'clic {px[1][0]} {px[1][1]} 1000 500', 21100)
    assert t4.etat(21100) == {'calib': 2}
    assert e.traiter(t2, 'media toggle', 0) == 'toggle' and e.traiter(t2, 'media format c:', 0) is None
    assert e.traiter(t2, 'clic 1 2', 0) is None and e.traiter(t2, 'clic 1 2 0 0', 0) is None
    # 20/12: the other cars, sent by the HUD once a second, reach the screen as they came while they keep coming
    assert e.traiter(t2, 'autos 10,-20,90 -5,7,180', 30000) is None
    assert t2.etat(32000)['autos'] == '10,-20,90 -5,7,180' and 'autos' not in t2.etat(32600)

# the game's log: what it held before the start only gives the car; a line being written waits
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    old, cur = d / 'log-261219-230000.txt', d / 'log-261219-234741.txt'
    old.write_bytes(b'[t] [gameface] [info] [ECP>] car old_car\n')
    cur.write_bytes(b'[t] [gameface] [info] [ECP>] car ks_a \n[t] [gameface] [info] [ECP>] clic 1 2 3 4\n'
                    b'[t] [ui] [info] Entering occluded state (isMinimized=false isForeground=false)\n'
                    b'[t] [gameface] [info] [ECP-] ......\n[t] [gameface] [info] [ECP>] car ks_x\n')
    os.utime(old, (1, 1))
    j = e.Journal(d)
    textes = lambda: [c for _, c in j.lire()]
    assert textes() == ['car ks_x'], 'before'
    with open(cur, 'ab') as w:
        w.write(b'[t] [gameface] [info] [ECP>] clic 5 6 7 8\n[t] [gameface] [info] [ECP>] media tog')
    assert textes() == ['clic 5 6 7 8']
    with open(cur, 'ab') as w:
        w.write('gle\n[t] [gameface] [info] [ECP] écran\n'.encode())
    assert textes() == ['media toggle']
    # the game's own time of each line (its line on the way back waits in the log until the next click)
    with open(cur, 'ab') as w:
        w.write(b'[2026-12-20 13:29:24.846] [ui] [info] Entering occluded state (isMinimized=false isForeground=false)\n'
                b'[2026-12-20 13:29:27.825] [ui] [info] Exiting occluded state (isMinimized=false isForeground=true)\n'
                b'[2026-12-20 13:29:28.949] [gameface] [info] [ECP>] clic 1903 1133 2560 1440\n')
    t0 = int(dt.datetime(2026, 12, 20, 13, 29, 27, 825000).timestamp() * 1000)
    assert j.lire() == [(t0, 'retour'), (t0 + 1124, 'clic 1903 1133 2560 1440')]
    new = d / 'log-261220-000000.txt'
    new.write_bytes(b'[t] [ECP>] car ks_y\n[t] [ECP>] clic 1 1 2 2\n')
    os.utime(new, (time.time() + 10, time.time() + 10))
    assert j.lire() == []  # a new log is looked for every 2 s
    j.vu = -9.0
    assert j.lire() == [(None, 'car ks_y'), (None, 'clic 1 1 2 2')]  # a new run of the game: everything counts

print('OK')
