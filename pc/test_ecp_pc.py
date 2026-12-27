"""Checks the parts of ecp_pc.py that don't need Windows' media session.
usage: py -3.14 test_ecp_pc.py"""
import asyncio
import base64
import ctypes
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
    for a in (1, 2):
        e.ecrire(d, f'noms-{a}.txt', '{}')
    e.ecrire(d, 'calibrage.json', '{}')
    e.nettoyer(d, t, ['prev', 'cur', '2'])
    left = sorted(p.name for p in d.iterdir())
    want = sorted([f'm-{n}.json' for n in range(t - e.GARDE, t + 1)] + ['art-cur.txt', 'art-prev.txt', 'calibrage.json', 'noms-2.txt'])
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
assert e.homographie([(0, 0), (1, 1), (2, 2), (3, 3)], e.CIBLES) is None  # four points on a line

# where the screen is, worked out from the car, the seat and the lean, against the player's own clicks on its four corners
# (22 and 26/12, 2560×1440, angle of view 67°): (car, pitch, roll, seat if moved), and what was clicked, by hand
P911, RS6 = 'ks_porsche_992_gt3_rs', 'ks_audi_rs_6_avant'
SIEGE = [0.34, 1.044, -0.267], [-0.955, 180.0]
VUS = [(P911, -1.4, -2.9, SIEGE, [(1687, 1050), (2013, 1049), (2028, 1154), (1700, 1159)]),
       (P911, 2.7, 2.5, SIEGE, [(1675, 1035), (1992, 1034), (1998, 1153), (1674, 1142)]),
       (RS6, 0.1, -0.1, (e.ECRANS[RS6][4], (e.ECRANS[RS6][5], 180.0)), [(1757, 1106), (2100, 1127), (2134, 1266), (1778, 1244)])]


def vue(tangage, roulis, siege, champ=67, verrou=0.4, regard=0, tete=(0, 0, 0)):
    return (*map(math.radians, (tangage, roulis, champ)), verrou, [a + b for a, b in zip(siege[0], tete)],
            [math.radians(a) for a in (*siege[1], regard)])


def coins(voiture, *v, **k):
    return [(x * 2560, y * 1440) for x, y in e.placer(e.ECRANS[voiture][:4], 16 / 9, *vue(*v, **k))]


for voiture, tangage, roulis, siege, clics in VUS:
    c = coins(voiture, tangage, roulis, siege)
    assert max(math.dist(a, b) for a, b in zip(c, clics)) < 10, (voiture, c)
assert math.dist(coins(P911, -1.4, -2.9, SIEGE)[0], coins(P911, 2.7, 2.5, SIEGE)[0]) > 20  # the lean does move the screen
a, b = coins(P911, 9, 4, SIEGE, verrou=0), coins(P911, 0, 0, SIEGE, verrou=0)  # not without « Verrouillage horizon »
assert all(close(x, y, 1e-6) for x, y in zip(a, b))
# 26/12: the head turned (degrees, to the left) and thrown (metres), against the game's own function run on the same numbers
for regard, tete, la in ((-35, (0, 0, 0), [(996.2, 1009.3), (1257.3, 964.6), (1260.6, 1053.8), (999.3, 1113.4)]),
                         (-35, (0, 0.00272, 0.04893), [(1023.8, 1032.6), (1293.7, 982.3), (1297.2, 1075.8), (1027.3, 1142.8)]),
                         (20, (0, 0, 0), [(2204.8, 1087.4), (2766.2, 1134.1), (2775.7, 1287.4), (2209.9, 1221.1)])):
    c = coins(P911, 3, -2, SIEGE, regard=regard, tete=tete)
    assert max(math.dist(a, b) for a, b in zip(c, la)) < 0.5, (regard, c)


def objet(classe):
    """A C++ object as the game's memory holds it, its class named the way the compiler does; (the bytes, where they are)."""
    b = ctypes.create_string_buffer(0x300)
    a = ctypes.addressof(b)
    struct.pack_into('<Q', b, 0, a + 0x208)  # its table of functions, and just before it what leads to the name
    struct.pack_into('<Q', b, 0x200, a + 0x220)
    struct.pack_into('<6I', b, 0x220, 1, 0, 0, 0x240, 0, 0x220)
    struct.pack_into('<16x64s', b, 0x240, classe)
    return b, a


# how the head is turned, read in a process's memory: this one's, with the game's three objects made up
cockpit, a = objet(b'.?AVCockpitCamera@@')
mode, m = objet(b'.?AVCameraDrivableManager@@')
gestion, G = objet(b'.?AVCameraManager@@')
struct.pack_into('<Q', mode, 0x28, a)
struct.pack_into('<Q', gestion, 0x28, m)
struct.pack_into('<f16x3f32xf', cockpit, 0x3c, -35, 0.01, -0.02, 0.03, 0)  # the look keys
nom, tourne, tete = e.regard(os.getpid(), G)
assert nom == 'CockpitCamera' and tourne == -35 and close(tete, (0.01, -0.02, 0.03), 1e-6), (tourne, tete)
struct.pack_into('<f', cockpit, 0x3c, 0)
struct.pack_into('<f', cockpit, 0x7c, 12.5)  # « regarder avec le volant »
assert e.regard(os.getpid(), G)[1] == 12.5
autre, x = objet(b'.?AVBonnetCamera@@')


def illisible(pid, adresse):
    try:
        e.regard(pid, adresse)
    except OSError:
        return True


assert illisible(0, G) and illisible(True, G) and illisible(os.getpid(), 0) and illisible(os.getpid(), G + 8)
struct.pack_into('<Q', mode, 0x28, x)  # the bonnet's camera in use: no head there
assert e.regard(os.getpid(), G) == ('BonnetCamera', 0, [0, 0, 0])
struct.pack_into('<Q', mode, 0x28, a)
salon, s = objet(b'.?AVCameraOrbit@@')
struct.pack_into('<Q', gestion, 0x28, s)  # in the menus: nobody drives
assert illisible(os.getpid(), G)
struct.pack_into('<Q', gestion, 0x28, m)
for faux in (500, math.nan):  # not an angle: the game's objects are no longer made that way
    struct.pack_into('<f', cockpit, 0x3c, faux)
    assert illisible(os.getpid(), G), faux
struct.pack_into('<f', cockpit, 0x3c, -35)
struct.pack_into('<f', cockpit, 0x7c, 0)

# what the game says of its camera: the page it shares with outside apps, and two of its settings files
f32 = lambda n, v: bytes([n << 3 | 5]) + struct.pack('<f', v)
bloc = lambda n, b: bytes([n << 3 | 2, len(b)]) + b
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    lire = lambda voiture, *jeu: e.camera(d, voiture, *jeu, page='Local\\ecp_essai')
    with mmap.mmap(-1, 800, 'Local\\ecp_essai') as page:
        struct.pack_into('<3f', page, 208, 1.5, 0.05, -0.03)  # heading, pitch, roll
        v = lire(RS6)  # nothing ever changed: no file, the game's own values
        assert close(v[:4], (0.05, -0.03, math.radians(55), 0.4), 1e-6) and v[4] == e.ECRANS[RS6][4], v
        assert close(v[5], (math.radians(-0.325), math.pi, 0), 1e-9), v
        v = lire(RS6, os.getpid(), G)  # the head, in the game's memory
        assert close(v[5], map(math.radians, (-0.325, 180, -35)), 1e-9), v
        assert close(v[4], [a + b for a, b in zip(e.ECRANS[RS6][4], (0.01, -0.02, 0.03))], 1e-6), v
        (d / 'camerasettings.camerasettings').write_bytes(bytes.fromhex('55000020415d0000904065cdcc4c3e6dcdcc4c3ea00101'))
        place, angles = f32(1, 0.34) + f32(2, 1.044) + f32(3, -0.267), f32(1, -0.955) + f32(2, 180)
        voiture = bloc(1, P911.encode()) + bloc(2, bloc(1, place) + bloc(1, f32(1, 9)) + bloc(2, angles) + bloc(2, f32(1, 9)))
        (d / 'CarCameras.carcamerausersettings').write_bytes(bloc(1, bloc(1, struct.pack('<6f', 67, 50, 55, 55, 55, 55)) + bloc(2, voiture)))
        v = lire(P911)  # its seat was moved
        assert close(v[2:4], (math.radians(67), 0.2), 1e-6) and close(v[4], SIEGE[0], 1e-6) and close(v[5], map(math.radians, (*SIEGE[1], 0)), 1e-6), v
        assert lire(RS6)[4] == e.ECRANS[RS6][4]  # not this one's
        (d / 'camerasettings.camerasettings').write_bytes(b'')  # a setting at 0 is not written
        assert lire(P911)[3] == 0
        sans_angle = bloc(2, bloc(1, P911.encode()) + bloc(2, bloc(1, place)))
        for abime in (b'\x0a\xff', b'\xff' * 40, b'', bloc(1, sans_angle)):  # cut short, or not what it was: the game's own values
            (d / 'CarCameras.carcamerausersettings').write_bytes(abime)
            assert lire(P911)[4] == e.ECRANS[P911][4], abime

# touch: taps at once on any car; the one-click set-up; what the log says (car, clic, calib, media)
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / 'calibrage.json'
    f.write_text(json.dumps({P911: [[0.5, 0.5], [0.7, 0.5], [0.7, 0.7], [0.5, 0.7]]}))  # four corners by hand, as before 26/12: ignored
    sur = lambda voiture, u, v, dx=0, dy=0: 'clic {} {} 2560 1440'.format(*(a + b for a, b in zip(
        e.projeter(e.homographie(e.CIBLES, coins(voiture, 0, 0, SIEGE)), u, v), (dx, dy))))
    t = e.Toucher(f, lambda voiture: vue(0, 0, SIEGE))
    e.traiter(t, 'clic 1800 1100 2560 1440', 500)  # no car yet
    assert t.etat(500) == {}
    assert e.traiter(t, f'car {P911}', 600) is None and t.voiture == P911
    e.traiter(t, sur(P911, 0.5, 0.25), 1000)
    taps = t.etat(1000)['taps']
    assert len(taps) == 1 and taps[0][0] == 1000 and close(taps[0][1:], (0.5, 0.25), 1e-3), taps
    e.traiter(t, sur(P911, 0.5, 0.25), 1100)  # a double click is one touch
    e.traiter(t, 'clic 5 5 2560 1440', 1400)  # beside the screen: nothing
    assert len(t.etat(1400)['taps']) == 1
    assert t.etat(2000) == {}  # each tap listed for a second
    # 20/12: a little past an edge (B's buttons line the bottom, A's the left) is pulled onto it; further out is beside
    e.traiter(t, sur(P911, -0.08, 1.04), 7000)
    e.traiter(t, sur(P911, 0.5, 1.2), 7200)
    assert [k[1:] for k in t.etat(7200)['taps']] == [[0.0, 1.0]]
    # « Régler »: one click on the target in the middle moves the screen, here 30 px right and 12 up; one far from it does not
    e.traiter(t, 'calib', 9000)
    assert t.etat(9000) == {'calib': True}
    e.traiter(t, 'clic 700 300 2560 1440', 9300)
    assert t.etat(9300) == {'calib': True}
    e.traiter(t, sur(P911, 0.5, 0.5, 30, -12), 9600)
    assert t.etat(9600) == {}
    for toucher in (t, e.Toucher(f, t.camera)):  # kept for the next run
        toucher.voiture = P911
        e.traiter(toucher, sur(P911, 0.9, 0.2, 30, -12), 12000)
        assert close(toucher.etat(12000)['taps'][0][1:], (0.9, 0.2), 1e-3), toucher.taps
    # a set-up left by changing car does not go on in the next one, which has no shift of its own
    e.traiter(t, 'calib', 13000)
    e.traiter(t, f'car {RS6}', 13100)
    e.traiter(t, sur(RS6, 0.3, 0.3), 14000)
    assert t.etat(14000)['taps'][0][0] == 14000 and close(t.taps[-1][1:], (0.3, 0.3), 1e-3), t.taps
    # 20/12: the click that brings the game back (2 ms after the game's line) is no tap; the next one, a second later, is
    e.traiter(t, 'retour', 20000)
    e.traiter(t, sur(RS6, 0.3, 0.3), 20002)
    assert t.etat(20002) == {}
    e.traiter(t, sur(RS6, 0.3, 0.3), 21100)
    assert len(t.etat(21100)['taps']) == 1
    # 26/12: the head turned towards the screen: a tap where it is seen, none where it was; turned away, none at all
    t = e.Toucher(f, lambda voiture: vue(3, -2, SIEGE, regard=t.tourne))
    t.voiture, t.tourne = RS6, 0
    droit = sur(RS6, 0.3, 0.3)
    t.tourne = -35
    vers = e.homographie(e.CIBLES, coins(RS6, 3, -2, SIEGE, regard=-35))
    e.traiter(t, 'clic {} {} 2560 1440'.format(*e.projeter(vers, 0.3, 0.3)), 40000)
    assert close(t.taps[-1], (40000, 0.3, 0.3), 1e-3), t.taps
    e.traiter(t, droit, 41000)
    t.tourne = 90
    e.traiter(t, droit, 42000)
    assert len(t.taps) == 1, t.taps
    assert e.traiter(t, 'media toggle', 0) == 'toggle' and e.traiter(t, 'media vol+', 0) == 'vol+' and e.traiter(t, 'media format c:', 0) is None
    assert e.traiter(t, 'clic 1 2', 0) is None and e.traiter(t, 'clic 1 2 0 0', 0) is None
    # 20/12: the other cars, sent by the HUD once a second, reach the screen as they came while they keep coming
    assert e.traiter(t, 'autos 10,-20,90 -5,7,180', 30000) is None
    assert t.etat(32000)['autos'] == '10,-20,90 -5,7,180' and 'autos' not in t.etat(32600)
    # 26/12: the players' names by car number: new, changed hands, gone (one without a name is no news), all over again with a new HUD
    e.traiter(t, 'noms 7,L%C3%A9a_GT 12,a%2Cb%20c 40,', 33000)
    assert t.noms == {'7': 'Léa_GT', '12': 'a,b c'}, t.noms
    e.traiter(t, 'noms 7, 12,Nico', 34000)
    assert t.noms == {'12': 'Nico'}, t.noms
    e.traiter(t, 'noms', 35000)
    assert t.noms == {}
    assert not t.habitacle and e.traiter(t, 'son voiture', 36000) is None and t.habitacle
    e.traiter(t, 'son normal', 37000)
    assert not t.habitacle
    # 27/12: what is chosen on the screen outlives the game
    for ligne in ('garde style b', 'garde mates %5B%22L%C3%A9a_GT%22%2C%22Nico%2067%22%5D', 'garde light 3', 'garde light 2', 'garde rien x'):
        assert e.traiter(t, ligne, 38000) is None
    attendu = {'style': 'b', 'mates': '["Léa_GT","Nico 67"]', 'light': '2'}
    assert t.choix == attendu and e.Toucher(t.fichier, None).choix == attendu, t.choix
    t.garde.write_text('["autre chose"]')
    assert e.Toucher(t.fichier, None).choix == {}

# the game's log: what it held before the start only gives the car; a line being written waits
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    old, cur = d / 'log-261219-230000.txt', d / 'log-261219-234741.txt'
    old.write_bytes(b'[t] [gameface] [info] [ECP>] car old_car\n')
    cur.write_bytes(b'[t] [gameplay] [info] CameraManager ctor (0x280ce847f50)\n[t] [gameplay] [info] CameraManager dtor (0x280ce847f50)\n'
                    b'[t] [gameplay] [info] CameraManager ctor (0x280d94e5ae0)\n[t] [gameplay] [info] CameraManager init\n'
                    b'[t] [gameface] [info] [ECP>] noms\n[t] [gameface] [info] [ECP>] noms 7,Nico\n'
                    b'[t] [gameface] [info] [ECP>] son normal\n[t] [gameface] [info] [ECP>] garde light 4\n[t] [gameface] [info] [ECP>] son voiture\n'
                    b'[t] [gameface] [info] [ECP>] car ks_a \n[t] [gameface] [info] [ECP>] clic 1 2 3 4\n'
                    b'[t] [ui] [info] Entering occluded state (isMinimized=false isForeground=false)\n'
                    b'[t] [gameface] [info] [ECP-] ......\n[t] [gameface] [info] [ECP>] car ks_x\n')
    os.utime(old, (1, 1))
    j = e.Journal(d)
    textes = lambda: [c for _, c in j.lire()]
    assert textes() == ['car ks_x', 'son voiture', 'noms', 'noms 7,Nico', 'garde light 4'] and j.cameras == 0x280d94e5ae0, 'before'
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
    assert j.lire() == [(None, 'car ks_y'), (None, 'clic 1 1 2 2')] and j.cameras == 0  # a new run of the game: everything counts



# « Son : Voiture »: the sound's own process, the game's child, told who plays; closed when turned off; one on its own for a player left low
class Moteur:
    tous = []

    def __init__(self, commande, parent=None, **k):
        if parent and parent == Moteur.refuse:
            raise OSError('refused')
        self.commande, self.parent, self.dit, self.fini, self.stdin, self.stdout = commande, parent, [], None, self, ['Son : essai\n', '@bas 1\n', '@bas 0\n']
        self.tous.append(self)

    refuse = None

    def write(self, ligne):
        self.dit.append(json.loads(ligne))

    def flush(self):
        pass

    def close(self):
        self.fini = 0

    def poll(self):
        return self.fini

    def wait(self, s):
        return self.fini


with tempfile.TemporaryDirectory() as d:
    marque, arret, tenu = Path(d) / 'son.txt', threading.Event(), SimpleNamespace(habitacle=False)
    garde = e.subprocess, e.Enfant, e.jeu_ouvert
    e.subprocess, e.Enfant = SimpleNamespace(Popen=Moteur, PIPE=-1, CREATE_NO_WINDOW=0, TimeoutExpired=TimeoutError), Moteur
    e.jeu_ouvert, e.REPOS = lambda: jeu, 1.5
    jeu = 42
    vu, bas = {'joueur': 'Spotify'}, []
    poste = SimpleNamespace(id=None, bas=False, pid=lambda: poste.id, baisser=bas.append)
    fil = threading.Thread(target=e.enceintes, args=(tenu, SimpleNamespace(cameras=5), vu, marque, arret, poste), daemon=True)
    fil.start()

    def attendre(test):
        fin = time.monotonic() + 8
        while not test():
            assert time.monotonic() < fin, [(m.parent, m.dit, m.fini) for m in Moteur.tous]
            time.sleep(.02)

    def suivant(n, parent, joueur='Spotify'):
        """The nth process, once it has its orders."""
        attendre(lambda: len(Moteur.tous) == n and Moteur.tous[-1].dit)
        m = Moteur.tous[-1]
        assert m.commande[1].endswith('habitacle.py') and m.parent == parent and m.fini is None
        assert m.dit == [{'joueur': joueur, 'jeu': int(tenu.habitacle and jeu), 'cameras': 5, 'pid': None, 'bas': False}], m.dit
        return m
    time.sleep(.5)
    assert not Moteur.tous
    tenu.habitacle = True
    m1 = suivant(1, 42)
    vu['joueur'] = None
    attendre(lambda: len(m1.dit) == 2)
    assert m1.dit[1]['joueur'] is None and m1.fini is None
    poste.id = 777  # a station instead, asked to go down once the car is ready for it
    attendre(lambda: len(m1.dit) == 3)
    assert m1.dit[2] == {'joueur': 'Radio', 'jeu': 42, 'cameras': 5, 'pid': 777, 'bas': False} and True in bas and bas[-1] is False
    poste.id = None
    attendre(lambda: len(m1.dit) == 4)
    tenu.habitacle = False
    attendre(lambda: m1.fini == 0)
    marque.write_text('Spotify')  # left low by a run cut short
    m2 = suivant(2, None, None)
    vu['joueur'], tenu.habitacle = 'Spotify', True  # it is put right first, then the game's child takes over
    attendre(lambda: len(m2.dit) == 2)
    time.sleep(.5)
    assert len(Moteur.tous) == 2 and m2.fini is None and m2.dit[-1]['joueur'] is None, m2.dit
    marque.unlink()
    m3 = suivant(3, 42)
    assert m2.fini == 0
    Moteur.refuse = jeu = 43  # another run of the game, that won't have it: on its own, and the car has its music all the same
    suivant(4, None)
    assert m3.fini == 0
    jeu = 44
    m5, t0 = suivant(5, 44), time.monotonic()
    m5.fini = 1  # it can't live there: not started again at once, then on its own
    suivant(6, None)
    assert time.monotonic() - t0 > 1.5
    jeu = 45
    m7 = suivant(7, 45)
    marque.write_text('Spotify')  # the player goes away low, then the app: one on its own waits for it
    arret.set()
    fil.join(8)
    m8 = Moteur.tous[-1]
    assert not fil.is_alive() and m7.fini == 0 and len(Moteur.tous) == 8 and m8.parent is None and m8.fini is None
    e.subprocess, e.Enfant, e.jeu_ouvert = garde

# 21/12: a player that takes a second to answer holds no click back, and gets the screen's orders; a late cover comes through.
# 26/12: a cover that never comes holds neither the next title nor the orders back
class Lent:
    source_app_user_model_id, ordres, lus, titre, fils = 'Spotify.exe', [], 0, 'T', set()

    statut = 4

    def get_playback_info(self):
        return SimpleNamespace(playback_status=self.statut)

    async def try_pause_async(self):
        self.ordres.append('pause')
        self.statut = 5

    def get_timeline_properties(self):
        return SimpleNamespace(position=dt.timedelta(seconds=3), end_time=dt.timedelta(seconds=200), last_updated_time=None)

    async def try_get_media_properties_async(self):
        self.fils.add(threading.get_ident())
        time.sleep(1 if self.titre == 'T' else 0)
        return SimpleNamespace(title=self.titre, artist='A', album_title='B', thumbnail=self)

    async def try_skip_next_async(self):
        self.ordres.append('next')

    async def open_read_async(self):  # empty the first time
        if self.titre != 'T':
            await asyncio.sleep(60)
        self.lus += 1
        self.octets = buf.getvalue() if self.lus > 1 else b''
        return SimpleNamespace(size=len(self.octets), read_async=self.read_async)

    async def read_async(self, tampon, taille, option):
        tampon[:] = self.octets


async def gestion():
    return SimpleNamespace(get_current_session=lambda: None, get_sessions=lambda: [lent])


class Reduit:
    """A slider that behaves as a minimized Spotify's: each move shows 0.5 s later, and one to the level still shown is lost."""
    def __init__(self):
        self.v, self.suite, self.fils = 0.2, [], set()

    def lire(self):
        self.fils.add(threading.get_ident())
        while self.suite and self.suite[0][0] < time.time():
            self.v = self.suite.pop(0)[1]
        return self.v

    def regler(self, v):
        if abs(v - self.v) > 0.001:
            self.suite.append((time.time() + 0.5, v))


lent, reduit = Lent(), Reduit()
MUETTE = 'import json, sys\nfor l in sys.stdin:\n    if json.loads(l)["url"]: print("joue", flush=True)'  # the radio's process, without a sound
vraie = e.Radio
e.Radio = lambda commande, fichier, dire: vraie([sys.executable, '-c', MUETTE], fichier, dire)
radio = sys.modules['radio']
radio.titre = lambda url: ''
radio.LOGOS.clear()  # nothing is fetched here: one logo only, made up
radio.LOGOS['rtl'] = 'son logo',
LOGO = io.BytesIO()
Image.new('RGB', (50, 50), '#d90429').save(LOGO, 'PNG')
radio.curl = lambda *a, **k: SimpleNamespace(communicate=lambda: (LOGO.getvalue(), None))
sys.modules['son'] = SimpleNamespace(trouver=lambda joueur: (reduit.lire, reduit.regler) if joueur == 'Spotify' else None)
sys.modules['winrt.windows.media.control'] = SimpleNamespace(
    GlobalSystemMediaTransportControlsSessionManager=SimpleNamespace(request_async=gestion),
    GlobalSystemMediaTransportControlsSessionPlaybackStatus=SimpleNamespace(PLAYING=4))
sys.modules['winrt.windows.storage.streams'] = SimpleNamespace(Buffer=bytearray, InputStreamOptions=SimpleNamespace(READ_AHEAD=2))
with tempfile.TemporaryDirectory() as d:
    d, logs, arret = Path(d) / 'ecp', Path(d) / 'Logs', threading.Event()
    d.mkdir()
    logs.mkdir()
    e.ecrire(d, 'calibrage.json', '{}')
    e.ecrire(logs, 'log-1.txt', f'[t] [ECP>] car {P911}\n')
    e.camera = lambda ace, voiture, *jeu: vue(0, 0, SIEGE)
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
    listes = []  # the players' names: a new file each time they change
    for ligne, noms in ((b'noms 7,L%C3%A9a', {'7': 'Léa'}), (b'noms 8,Nico', {'7': 'Léa', '8': 'Nico'})):
        with open(logs / 'log-1.txt', 'ab') as w:
            w.write(b'[t] [ECP>] ' + ligne + b'\n')
        listes.append(attendre(lambda v: v.get('noms') and v['noms'] not in listes)['noms'])
        assert json.loads((d / f'noms-{listes[-1]}.txt').read_text(encoding='utf-8')) == noms
    retards = []
    for _ in range(5):
        t0 = time.time()
        with open(logs / 'log-1.txt', 'ab') as w:
            w.write(f'[t] [ECP>] {sur(P911, 0.4, 0.4)}\n[t] [ECP>] media next\n'.encode())
        attendre(lambda v: any(k[0] > t0 * 1000 - 5 for k in v.get('taps', [])))
        retards.append(round(time.time() - t0, 3))
        time.sleep(0.2)
    assert max(retards) < 0.5, retards
    def ordonner(*ordres):
        with open(logs / 'log-1.txt', 'ab') as w:
            w.write(''.join(f'[t] [ECP>] media {o}\n' for o in ordres).encode())

    attendre(lambda v: v.get('vol') == 20)
    for ordres, attendu in ((['vol-'] * 3, 0), (['vol+', 'vol+', 'vol-'], 10)):  # never under 0
        ordonner(*ordres)
        attendre(lambda v: v.get('vol') == attendu)  # shown at once
        time.sleep(2.5)  # and there for good, whatever the slider dropped on the way
        assert abs(reduit.lire() - attendu / 100) < 0.001 and attendre(lambda v: 'vol' in v)['vol'] == attendu, (ordres, reduit.v)
    v = attendre(lambda v: v.get('art') and lent.ordres)
    assert (d / f'art-{v["art"]}.txt').read_text().startswith('data:image/jpeg'), v
    lent.titre, t0 = 'U', time.time()  # its cover never comes
    assert attendre(lambda v: v.get('title') == 'U')['art'] == '' and time.time() - t0 < 1.5
    ordonner('next')
    n = len(lent.ordres)
    attendre(lambda v: len(lent.ordres) > n)
    assert time.time() - t0 < 4, time.time() - t0
    # the radio: a station stops the player, the player a station
    def dire_ecran(ligne):
        with open(logs / 'log-1.txt', 'ab') as w:
            w.write(f'[t] [ECP>] {ligne}\n'.encode())

    assert 'choix' not in attendre(lambda v: True)
    dire_ecran('garde night on')
    choix = attendre(lambda v: v.get('choix'))['choix']
    assert json.loads((d / f'choix-{choix}.txt').read_text(encoding='utf-8')) == {'night': 'on'} == json.loads((d / 'choix.json').read_text(encoding='utf-8'))
    v = attendre(lambda v: 'radio' not in v and v['playing'])
    lire = lambda nom: (d / f'{nom}.txt').read_text(encoding='utf-8')
    v = attendre(lambda v: 'data:' in lire(f'radios-{v["stations"]}'))  # its logo has come: the list was given again
    assert {s[0]: s[3][:16] for s in json.loads(lire(f'radios-{v["stations"]}')) if s[3]} == {'rtl': 'data:image/jpeg;'}
    dire_ecran('radio rtl')
    v = attendre(lambda v: v.get('radio', {}).get('live') and not v['playing'])
    assert v['radio']['id'] == 'rtl' and lent.ordres[-1] == 'pause' and v['title'] == 'U'
    assert v['radio']['art'].startswith('rtl-') and lire('art-' + v['radio']['art']).startswith('data:image/jpeg;')
    dire_ecran('radio next')
    assert attendre(lambda v: v['radio']['id'] == 'rtl2' and v['radio']['live'])['radio']['art'] == ''
    assert lent.ordres[-1] == 'pause' and lent.ordres.count('pause') == 1
    lent.statut = 4  # Spotify started again, on the PC or on its page
    attendre(lambda v: 'radio' not in v and v['playing'])
    # 27/12: EVO-CarPlay.exe's window gives the same orders, and the radio plays from it with the game closed
    e.FENETRE.put('media vol=35')
    assert attendre(lambda v: v.get('vol') == 35)['lecteur'] == 'Spotify'
    e.FENETRE.put('garde style b')
    v = attendre(lambda v: 'style' in v)
    assert v['style'][1] == 'b' and abs(v['style'][0] / 1000 - time.time()) < 1 and json.loads((d / 'choix.json').read_text(encoding='utf-8')) == {'night': 'on', 'style': 'b'}
    dire_ecran('garde style a')  # from the screen itself: nothing to tell it
    attendre(lambda v: 'style' not in v)
    e.FENETRE.put('radio rtl')
    attendre(lambda v: v.get('radio', {}).get('live') and not v['playing'])
    ouvert, e.jeu_ouvert = e.jeu_ouvert, lambda: False
    attendre(lambda v: 'radio' not in v and 'vol' not in v)  # the game closed: no radio, and the player's volume is nobody's business
    e.regardee = lambda: True
    attendre(lambda v: v.get('vol') == 35)
    time.sleep(2.2)  # at ease again
    t0 = time.time()
    for o in ('radio vol=25', 'radio fip'):
        e.FENETRE.put(o)
    v = attendre(lambda v: v.get('radio', {}).get('live'))
    assert v['radio']['id'] == 'fip' and v['radio']['vol'] == 25 and time.time() - t0 < 1, time.time() - t0
    time.sleep(1)
    assert attendre(lambda v: True)['radio']['live']
    e.jeu_ouvert = ouvert
    lent.statut = 4
    attendre(lambda v: 'radio' not in v and v['playing'])
    reduit.fils.discard(threading.get_ident())
    assert reduit.fils and not reduit.fils & lent.fils  # COM starts in the volume's thread: never the player's, which it froze (3.0)
    arret.set()
    fil.join(5)
    assert not fil.is_alive() and [p.name for p in d.iterdir()] == ['calibrage.json', 'choix.json', 'logos', 'radio.json']

print('OK')
