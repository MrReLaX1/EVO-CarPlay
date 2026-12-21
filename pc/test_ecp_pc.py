"""Checks the parts of ecp_pc.py that don't need Windows' media session.
usage: py -3.14 test_ecp_pc.py"""
import base64
import datetime as dt
import io
import json
import math
import mmap
import os
import struct
import sys
import tempfile
import threading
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

# touch on a slope: the camera leans in the car. 21/12, the Temerario's four targets clicked at 2560×1440 after a start on
# a slope (pitch -7.8°, roll 2.8°, worked out from the clicks), then on the flat: 88 px apart, the same place once straightened
PENTE, PLAT = [(1858, 1165), (2018, 1165), (2147, 1421), (1965, 1431)], [(1854, 1088), (2015, 1081), (2145, 1331), (1954, 1334)]


def droit(points, tangage, roulis, verrou=0.4):
    vue = math.radians(tangage), math.radians(roulis), math.radians(67), verrou
    return [(x * 2560, y * 1440) for x, y in (e.redresser(x / 2560, y / 1440, 16 / 9, *vue) for x, y in points)]


assert min(math.dist(a, b) for a, b in zip(PENTE, PLAT)) > 75
assert max(math.dist(a, b) for a, b in zip(droit(PENTE, -7.76, 2.76), droit(PLAT, -0.32, -0.5))) < 15
for k in (droit(PENTE, 0, 0), droit(PENTE, -7.76, 2.76, 0)):  # on the flat, or without « Verrouillage horizon »: nothing to do
    assert all(close(a, b, 1e-6) for a, b in zip(k, PENTE))

# what the game says of its camera: the page it shares with outside apps, and two of its settings files
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / 'camerasettings.camerasettings').write_bytes(bytes.fromhex('55000020415d0000904065cdcccc3e6dcdcc4c3ea00101'))
    angles = b'\x0a\x18' + struct.pack('<6f', 67, 50, 55, 55, 55, 55)
    corps = angles + b'\x12\x04\x0a\x02ks'  # one angle per camera, then a car's own settings
    (d / 'CarCameras.carcamerausersettings').write_bytes(b'\x0a' + bytes([len(corps)]) + corps)
    with mmap.mmap(-1, 800, 'Local\\ecp_essai') as page:
        struct.pack_into('<3f', page, 208, 1.5, 0.05, -0.03)  # heading, pitch, roll
        vue = e.camera(d, 'Local\\ecp_essai')
    assert close(vue, (0.05, -0.03, math.radians(67), 0.4), 1e-6), vue
    (d / 'camerasettings.camerasettings').write_bytes(b'')  # a setting at 0 is not written
    assert e.camera(d, 'Local\\ecp_essai')[3] == 0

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
    # set up on a slope, clicked on the flat: the lean is taken out of both; a camera that can't be read takes nothing out
    pente = math.radians(-7.76), math.radians(2.76), math.radians(67), 0.4
    t5 = e.Toucher(Path(d) / 'pente.json', lambda: pente)
    t5.voiture = 'ks_x'
    e.traiter(t5, 'calib', 0)
    for i, (x, y) in enumerate(PENTE):
        e.traiter(t5, f'clic {x} {y} 2560 1440', 300 * (i + 1))
    pente = 0.0, 0.0, math.radians(67), 0.4
    e.traiter(t5, f'clic {PLAT[2][0]} {PLAT[2][1]} 2560 1440', 5000)
    assert close(t5.etat(5000)['taps'][0][1:], e.CIBLES[2], 0.08), t5.taps

    def illisible():
        raise FileNotFoundError
    t5.camera = illisible
    e.traiter(t5, f'clic {PENTE[2][0]} {PENTE[2][1]} 2560 1440', 7000)
    assert t5.etat(7000)['taps'][0][2] == 1.0, t5.taps  # 88 px lower on the monitor: past the screen's edge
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



# 21/12: a player that takes a second to answer holds no click back, and gets the screen's orders; a late cover comes through
class Lent:
    source_app_user_model_id, ordres, lus = 'Spotify.exe', [], 0

    def get_playback_info(self):
        return SimpleNamespace(playback_status=4)

    def get_timeline_properties(self):
        return SimpleNamespace(position=dt.timedelta(seconds=3), end_time=dt.timedelta(seconds=200), last_updated_time=None)

    async def try_get_media_properties_async(self):
        time.sleep(1)
        return SimpleNamespace(title='T', artist='A', album_title='B', thumbnail=self)

    async def try_skip_next_async(self):
        self.ordres.append('next')

    async def open_read_async(self):  # empty the first time
        self.lus += 1
        self.octets = buf.getvalue() if self.lus > 1 else b''
        return SimpleNamespace(size=len(self.octets), read_async=self.read_async)

    async def read_async(self, tampon, taille, option):
        tampon[:] = self.octets


async def gestion():
    return SimpleNamespace(get_current_session=lambda: None, get_sessions=lambda: [lent])


lent = Lent()
sys.modules['winrt.windows.media.control'] = SimpleNamespace(
    GlobalSystemMediaTransportControlsSessionManager=SimpleNamespace(request_async=gestion),
    GlobalSystemMediaTransportControlsSessionPlaybackStatus=SimpleNamespace(PLAYING=4))
sys.modules['winrt.windows.storage.streams'] = SimpleNamespace(Buffer=bytearray, InputStreamOptions=SimpleNamespace(READ_AHEAD=2))
with tempfile.TemporaryDirectory() as d:
    d, logs, arret = Path(d) / 'ecp', Path(d) / 'Logs', threading.Event()
    d.mkdir()
    logs.mkdir()
    e.ecrire(d, 'calibrage.json', json.dumps({'ks_x': q}))
    e.ecrire(logs, 'log-1.txt', '[t] [ECP>] car ks_x\n')
    fil = threading.Thread(target=e.tourner, args=(d, logs, arret), daemon=True)
    fil.start()

    def attendre(test):
        fin = time.time() + 8
        while time.time() < fin:
            for f in sorted(d.glob('m-*.json'), reverse=True)[:1]:
                try:
                    v = json.loads(f.read_text(encoding='utf-8'))
                except (OSError, ValueError):  # just removed
                    continue
                if test(v):
                    return v
            time.sleep(0.005)
        raise AssertionError(f'nothing in 8 s, {lent.lus} covers read, orders {lent.ordres}')

    attendre(lambda v: v.get('title') == 'T')
    retards = []
    for _ in range(5):
        t0 = time.time()
        with open(logs / 'log-1.txt', 'ab') as w:
            w.write(b'[t] [ECP>] clic 610 340 1000 500\n[t] [ECP>] media next\n')
        attendre(lambda v: any(k[0] > t0 * 1000 - 5 for k in v.get('taps', [])))
        retards.append(round(time.time() - t0, 3))
        time.sleep(0.2)
    assert max(retards) < 0.5, retards
    v = attendre(lambda v: v.get('art') and lent.ordres)
    assert (d / f'art-{v["art"]}.txt').read_text().startswith('data:image/jpeg'), v
    arret.set()
    fil.join(5)
    assert not fil.is_alive() and [p.name for p in d.iterdir()] == ['calibrage.json']

print('OK')
