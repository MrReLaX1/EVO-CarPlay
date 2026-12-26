"""EVO-CarPlay PC: tells the car's centre screen what Windows is playing, and where the screen is clicked.

Every 50 ms it writes m-<n>.json (n = the time in 50 ms steps) in the game's mods\\uiresources\\ecp folder, a
name the game has never read: the game hands back an old copy of a file it already read, and opening a file while
it is being rewritten once crashed it. The cover goes once into art-<id>.txt (a data: URL). Old files go after
2.5 s.

Clicks: the game gives the mouse to its HUD only, never to a car's screen. ecp-hud.js, in the HUD, writes each
click into the game's log, which this app reads as it grows. Where the screen is on the monitor is worked out at each
click from its place in the car (ecrans.py), the seat, the angle of view, the car's lean and the way the driver's head is
turned (camera, regard, placer); a click on it is a tap the screen reads in m-<n>.json. Were it still a little off, one
click on the target the screen shows (Réglages, Régler) moves it: calibrage.json in the same folder, one shift per car. The
click that brings the game's window back to the front is no tap. The screen sends its own orders (play, next, volume...)
through the log too, and the HUD the other cars of the open world, which the screen can't read itself.

Runs in its own console (Lancer EVO-CarPlay PC.bat) or inside EVO-CarPlay.exe (installateur\\evo_carplay.py), which
calls tourner() in a thread and takes the messages through dire. One of the two at a time: two would play each tap twice.
usage: py -3.14 ecp_pc.py [folder] [log folder]   (Ctrl+C or closing the window stops it)
"""
import asyncio
import base64
import contextlib
import ctypes
import datetime
import hashlib
import io
import json
import math
import mmap
import os
import queue
import struct
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image

from ecrans import ECRANS

DOSSIER = Path.home() / 'Saved Games' / 'ACE' / 'mods' / 'uiresources' / 'ecp'
JOURNAUX = Path.home() / 'Saved Games' / 'ACE' / 'Logs'
TRANCHE = 50  # ms between two m-*.json: a click reaches the screen in about 0.1 s
GARDE = 50  # m-*.json left for the screen: 2.5 s
UTC = datetime.timezone.utc
# Spotify (Spotify.exe, or SpotifyAB.SpotifyMusic_… from the Store) and Apple Music (AppleInc.AppleMusicWin_…!App)
SOURCES = {'spotify': 'Spotify', 'applemusic': 'Apple Music'}
# the four points of each screen ecrans.py gives the place of, in fractions of its area
CIBLES = [(0.1, 0.15), (0.9, 0.15), (0.9, 0.85), (0.1, 0.85)]
ORDRES = {'toggle': 'try_toggle_play_pause_async', 'next': 'try_skip_next_async', 'prev': 'try_skip_previous_async'}
VOLUME = {'vol+': 0.1, 'vol-': -0.1}  # Spotify's slider goes by tenths


def dire(texte):
    """The app's messages; EVO-CarPlay.exe puts its own in its place."""
    print(texte, flush=True)


def jeu_ouvert():
    """The .bat is there only while playing; EVO-CarPlay.exe, there all day, puts a real look in its place, which gives the game's
    process number."""
    # shortcut: without that number the driver is taken to look straight ahead; look it up here if the .bat is used again
    return True


def source(s):
    i = s.source_app_user_model_id.lower()
    return next((nom for cle, nom in SOURCES.items() if cle in i), None)


def choisir(sessions, courante_id, joue):
    """Spotify or Apple Music, never a video in a browser: the one playing (Windows' current one first),
    else the current one, else any."""
    a = sorted((s for s in sessions if source(s)), key=lambda s: s.source_app_user_model_id != courante_id)
    return next((s for s in a if joue(s)), a[0] if a else None)


def ecrire(dossier, nom, texte):
    """Written under a temporary name, then renamed: the game never meets a half-written file."""
    tmp = dossier / (nom + '.tmp')
    tmp.write_text(texte, encoding='utf-8')
    os.replace(tmp, dossier / nom)


def nettoyer(dossier, n, arts=()):
    """Removes the m-*.json more than GARDE fifths of a second old and the covers not in arts."""
    for f in list(dossier.glob('m-*.json')) + list(dossier.glob('art-*.txt')):
        if f.name.startswith('m-'):
            vieux = not f.stem[2:].isdigit() or int(f.stem[2:]) < n - GARDE
        else:
            vieux = f.stem[4:] not in arts
        if vieux:
            try:
                f.unlink()
            except OSError:  # the game is reading it: next time
                pass


def position(tl, joue, maintenant=None):
    """Seconds into the track now; the player only updates it now and then."""
    pos = tl.position.total_seconds()
    lu = tl.last_updated_time
    if joue and lu:
        if lu.tzinfo is None:
            lu = lu.replace(tzinfo=UTC)
        ecart = ((maintenant or datetime.datetime.now(UTC)) - lu).total_seconds()
        if 0 <= ecart < 86400:  # some players leave a 1601 date
            pos += ecart
    return pos


def etat(titre, artiste, album, joue, pos, fin, art, maintenant_ms):
    """What the screen shows; at = when pos was true, so the screen can move the bar on its own."""
    if not titre:
        return {}
    if not album and ' — ' in artiste:  # Apple Music puts « artist — album » in the artist field
        artiste, album = artiste.split(' — ', 1)
    return {'title': titre, 'artist': artiste or '', 'album': album or '', 'playing': bool(joue),
            'pos': round(max(0.0, min(pos, fin) if fin > 0 else pos), 1), 'dur': round(max(fin, 0.0), 1),
            'at': maintenant_ms, 'art': art}


def data_url(octets):
    """The cover as a light JPEG data: URL (Spotify hands a 300 px PNG of ~150 KB)."""
    im = Image.open(io.BytesIO(octets))
    im.thumbnail((512, 512))
    tampon = io.BytesIO()
    im.convert('RGB').save(tampon, 'JPEG', quality=88)
    return 'data:image/jpeg;base64,' + base64.b64encode(tampon.getvalue()).decode('ascii')


def resoudre(a, b):
    """a·x = b by Gauss-Jordan with partial pivoting; None when a is singular."""
    m = [ligne[:] + [v] for ligne, v in zip(a, b)]
    n = len(m)
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[r][n] / m[r][r] for r in range(n)]


def homographie(de, vers):
    """The perspective taking the four points de onto the four points vers (a flat screen seen by a camera is
    exactly that), as 9 numbers; None when the points make no quadrilateral."""
    a, b = [], []
    for (x, y), (u, v) in zip(de, vers):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    h = resoudre(a, b)
    return h and h + [1.0]


def projeter(h, x, y):
    w = h[6] * x + h[7] * y + h[8]
    return (h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w


# rotations as quaternions (w, x, y, z)
def mul(a, b):
    (w, x, y, z), (s, i, j, k) = a, b
    return w * s - x * i - y * j - z * k, w * i + x * s + y * k - z * j, w * j - x * k + y * s + z * i, w * k + x * j - y * i + z * s


def autour(axe, angle):
    s = math.sin(angle / 2)
    return math.cos(angle / 2), *(s * (i == axe) for i in range(3))


def inverse(q):
    return q[0], -q[1], -q[2], -q[3]


def tourner_point(q, p):
    return mul(mul(q, (0, *p)), inverse(q))[1:]


def placer(points, forme, tangage, roulis, champ, verrou, oeil, angles):
    """Where these points of the car fall on a view forme times as wide as high, in fractions of it: the cockpit's camera as the
    game's code sets it (0.10.2). The head turns by angles[2] on the seat's own angles; « Verrouillage horizon » then turns the
    whole back by that fraction of the way to the level. Checked at 2560×1440 on the player's own set-ups, 6 on 5 cars, 0.3 px off
    on average, 9 at most, and against the game's own function, head turned: 0.3 px at most."""
    caisse = mul(autour(0, -tangage), autour(2, roulis))
    vue = mul(caisse, mul(mul(autour(1, angles[1]), autour(0, angles[0])), autour(1, angles[2])))
    x, _, z = tourner_point(vue, (1, 0, 0))
    w, *axe = mul(inverse(vue), autour(1, math.atan2(-z, x)))  # what is left to turn to be level
    a = verrou * math.atan2(math.hypot(*axe), w) if w >= 0 else -verrou * math.atan2(math.hypot(*axe), -w)
    n = math.hypot(*axe) or 1
    vers = mul(inverse(mul(vue, (math.cos(a), *(math.sin(a) * c / n for c in axe)))), caisse)
    f, out = 0.5 / math.tan(champ / 2), []
    for p in points:
        x, y, z = tourner_point(vers, [a - b for a, b in zip(p, oeil)])
        if z >= 0:
            raise ArithmeticError('écran derrière la tête')
        out.append((0.5 - f * x / z / forme, 0.5 + f * y / z))
    return out


def champs(b):
    """The fields of a protobuf message, [(number, value)]: the game's settings files are such messages."""
    lu, i = [], 0

    def entier():
        nonlocal i
        v = n = 0
        while True:
            o = b[i]
            i, v, n = i + 1, v | (o & 127) << n, n + 7
            if o < 128:
                return v
    while i < len(b):
        cle = entier()
        if cle & 7 == 0:
            v = entier()
        elif cle & 7 == 2:  # text or a message
            n = entier()
            i, v = i + n, b[i:i + n]
        elif cle & 7 == 5:
            i, v = i + 4, struct.unpack_from('<f', b, i)[0]
        else:
            raise ValueError(f'champ {cle}')
        lu.append((cle >> 3, v))
    return lu


def regard(pid, gestion):
    """The driver's head, beside the seat's own place: how far it is turned (degrees, to the left) by the look keys or with the
    steering wheel, and how far it is thrown (metres) by the car. Only the game's memory has them: it is read, never written.
    gestion: the address of the game's CameraManager, which its log gives. OSError when the cockpit's camera is not the one in use."""
    k = ctypes.WinDLL('kernel32')
    k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.ReadProcessMemory.argtypes = wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p
    k.CloseHandle.argtypes = wintypes.HANDLE,
    jeu = k.OpenProcess(0x10, False, pid)  # PROCESS_VM_READ and nothing more

    def lire(adresse, forme):
        b = ctypes.create_string_buffer(struct.calcsize(forme))
        if not k.ReadProcessMemory(jeu, adresse, b, len(b), None):
            raise OSError('mémoire du jeu illisible')
        return struct.unpack(forme, b)

    def en_cours(objet, classe):
        """What a manager uses now, if it is of that C++ class: names outlive the game's updates, places in memory don't."""
        o, = lire(objet + 0x28, '<Q')
        table, = lire(o, '<Q')
        fiche, = lire(table - 8, '<Q')  # RTTICompleteObjectLocator: 4th, the type's place in the exe; 6th, its own
        *_, genre, _, soi = lire(fiche, '<6I')
        if lire(fiche - soi + genre + 16, f'{len(classe)}s')[0] != classe:
            raise OSError('autre caméra')
        return o
    try:
        cockpit = en_cours(en_cours(gestion, b'.?AVCameraDrivableManager@@\0'), b'.?AVCockpitCamera@@\0')
        touches, *tete, volant = lire(cockpit + 0x3c, '<f16x3f32xf')
    finally:
        k.CloseHandle(jeu)
    if not (abs(touches + volant) <= 180 and max(map(abs, tete)) < 1):
        raise OSError('caméra du jeu changée')
    return touches + volant, tete


def camera(ace, voiture, pid=0, gestion=0, page='Local\\acevo_pmf_physics'):
    """What placer needs after forme, angles in radians: the car's pitch (nose up) and roll (right side down), in the memory page
    the game keeps for outside apps; the cockpit's vertical angle of view, « Verrouillage horizon », the driver's eye and the
    angles it looks at (up, round), in the game's settings; the way the head is turned and thrown (regard). ace: its folder in
    Saved Games."""
    # the game's own values, for what the player never changed (no file then) or what can't be read
    tangage, roulis, champ, verrou, oeil, angles = 0.0, 0.0, 55.0, 0.4, ECRANS[voiture][4], (ECRANS[voiture][5], 180.0)
    illisible = contextlib.suppress(OSError, ValueError, LookupError, TypeError, struct.error)
    with illisible, mmap.mmap(-1, 800, page, mmap.ACCESS_READ) as m:
        tangage, roulis = struct.unpack_from('<2f', m, 212)
    with illisible:
        verrou = dict(champs((ace / 'camerasettings.camerasettings').read_bytes())).get(12, 0.0)
    with illisible:
        for n, v in champs(dict(champs((ace / 'CarCameras.carcamerausersettings').read_bytes()))[1]):
            if n == 1:
                champ = struct.unpack_from('<f', v)[0]  # one angle per camera, the cockpit's first
            elif dict(champs(v))[1] == voiture.encode():  # a car whose seat was moved: places then angles, the cockpit's first
                siege = champs(dict(champs(v))[2])
                places, vises = ([b for k, b in siege if k == n] for n in (1, 2))
                oeil, angles = ([dict(champs(b)).get(i, 0.0) for i in (1, 2, 3)] for b in (places[0], vises[0]))
    tourne, tete = 0.0, (0, 0, 0)
    with illisible:
        tourne, tete = regard(pid, gestion)
    return (tangage, roulis, math.radians(champ), verrou, tuple(a + b for a, b in zip(oeil, tete)),
            [math.radians(a) for a in (*angles[:2], tourne)])


class Toucher:
    """The taps on the car's screen, and the other cars the HUD last saw. camera(car): what placer needs to know."""

    def __init__(self, fichier, camera):
        self.fichier, self.camera, self.voiture, self.reglage, self.taps, self.dernier = fichier, camera, '', False, [], -1000
        self.autos = (-10000, '')
        try:  # [x, y] per car, in fractions of the view's height; four corners = the set-up of before, by hand: no use any more
            self.decalages = {k: v for k, v in json.loads(fichier.read_text(encoding='utf-8')).items() if len(v) == 2}
        except (OSError, ValueError):
            self.decalages = {}

    def clic(self, x, y, forme, ms):
        """A click at (x, y), in fractions of a view forme times as wide as high."""
        if ms - self.dernier < 150 or self.voiture not in ECRANS:  # a quick double click is one touch
            return
        self.dernier = ms
        vue = self.camera(self.voiture)
        dire('Clic : tangage {:.1f}°, roulis {:.1f}°, champ {:.0f}°, regard {:.0f}°, verrouillage {:.2f}'.format(
            *map(math.degrees, (*vue[:3], vue[5][2])), vue[3]))
        coins = placer(ECRANS[self.voiture][:4], forme, *vue)
        if self.reglage:
            cx, cy = projeter(homographie(CIBLES, coins), 0.5, 0.5)
            d = [(x - cx) * forme, y - cy]
            if math.hypot(*d) < 0.1:  # else a click on something else: the target stays
                self.decalages[self.voiture], self.reglage = d, False
                ecrire(self.fichier.parent, self.fichier.name, json.dumps(self.decalages))
                dire(f'Toucher réglé ({self.voiture}) : {d[0]:.3f} {d[1]:.3f}')
            return
        dx, dy = self.decalages.get(self.voiture, (0, 0))
        u, v = projeter(homographie(coins, CIBLES), x - dx / forme, y - dy)
        # a little past an edge is pulled onto it: buttons line the edges, and the head moves a bit under braking
        if -0.1 <= u <= 1.1 and -0.1 <= v <= 1.1:
            self.taps.append([ms, round(min(max(u, 0.0), 1.0), 4), round(min(max(v, 0.0), 1.0), 4)])

    def etat(self, ms):
        """For m-<n>.json: the taps of the last second, whether the screen shows its target, and the other cars
        while the HUD keeps sending them (once a second)."""
        self.taps = [t for t in self.taps if ms - t[0] < 1000]
        e = {'taps': self.taps} if self.taps else {}
        if self.reglage:
            e['calib'] = True
        if ms - self.autos[0] < 2500:
            e['autos'] = self.autos[1]
        return e


def traiter(toucher, ligne, ms):
    """One '[ECP>]' line of the game's log; gives back an order for the player (a key of ORDRES or VOLUME) or None."""
    mot, _, reste = ligne.partition(' ')
    reste = reste.strip()
    if mot == 'car' and reste != toucher.voiture:
        toucher.voiture, toucher.reglage = reste, False
        dire(f'Écran : {reste}')
    elif mot == 'calib':
        toucher.reglage = True
    elif mot == 'retour':  # the click that brings the game back, a few ms later, is no tap
        toucher.dernier = ms
    elif mot == 'clic':
        try:
            x, y, w, h = map(float, reste.split())
        except ValueError:
            return None
        if w > 0 and h > 0:
            # shortcut: lean and head are read when the click gets here, up to 0.1 s after it; keep the last ones if clicks miss on
            # bumps, or while the head is still turning
            try:
                toucher.clic(x / w, y / h, w / h, ms)
            except (OSError, ArithmeticError, TypeError) as e:  # a view the screen is not in
                dire(f'Clic perdu ({e!r})')
    elif mot == 'media' and (reste in ORDRES or reste in VOLUME):
        return reste
    elif mot == 'autos':  # 'number,x,y,heading …': handed to the screen as it is
        toucher.autos = (ms, reste)
    return None


def quand(ligne):
    """The game's own time of one of its log lines, b'[2026-12-20 13:29:27.825] …', in ms since 1970; None without."""
    try:
        return int(datetime.datetime.strptime(ligne[1:24].decode('ascii'), '%Y-%m-%d %H:%M:%S.%f').timestamp() * 1000)
    except ValueError:
        return None


class Journal:
    """(time, text) for the '[ECP>] …' lines of the game's newest log, as it grows, and for 'retour' when the
    game's window gets the foreground back. The game writes its log 4 KB at a time: ecp.js and ecp-hud.js follow
    each line with 4 KB of filler, but the game's own lines have none and can wait there until the next click,
    hence the game's own time of each line. cameras: where the game's CameraManager is in its memory (one per track), for regard."""

    def __init__(self, dossier):
        self.dossier, self.nom, self.pos, self.reste, self.vu, self.debut = dossier, None, 0, b'', -9.0, True
        self.cameras = 0

    def lire(self):
        """New lines, oldest first. What the log held before this app started only gives the car."""
        avant, self.debut = self.debut, False
        if time.monotonic() - self.vu > 2:  # each run of the game starts a new log
            self.vu = time.monotonic()
            try:
                dernier = max(self.dossier.glob('log-*.txt'), key=lambda p: p.stat().st_mtime, default=None)
            except OSError:
                dernier = None
            if dernier and dernier.name != self.nom:
                self.nom, self.pos, self.reste, self.cameras = dernier.name, 0, b'', 0
        if not self.nom:
            return []
        try:
            with open(self.dossier / self.nom, 'rb') as f:
                if f.seek(0, 2) < self.pos:
                    self.pos, self.reste = 0, b''
                f.seek(self.pos)
                lu = f.read()
        except OSError:
            return []
        self.pos += len(lu)
        lignes = (self.reste + lu).split(b'\n')
        self.reste = lignes.pop()  # a line still being written
        out = []
        for l in lignes:
            if b'[ECP>] ' in l:
                out.append((quand(l), l.split(b'[ECP>] ', 1)[1].decode('utf-8', 'replace').strip()))
            elif b'Exiting occluded state' in l:
                out.append((quand(l), 'retour'))
            elif b'CameraManager ctor (0x' in l:
                self.cameras = int(l.split(b'ctor (')[1].split(b')')[0], 16)
        return [c for c in out if c[1].startswith('car ')][-1:] if avant else out


async def ecouter(dossier, vu, ordres, arret):
    """The player's side: what it plays goes into vu ('etat' for the screen, 'joueur' its name, 'arts' the covers in use), the
    screen's orders (keys of ORDRES) come through the queue ordres. It has its own thread: a player can take a second to answer,
    over and over just after a track change, and the clicks must not wait for it (21/12: four of them came 0.3 to 1 s late)."""
    # winrt is in the user's Python 3.14 (user site): never run this with -I
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Gestion
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Statut
    from winrt.windows.storage.streams import Buffer, InputStreamOptions

    def joue(s):
        return s.get_playback_info().playback_status == Statut.PLAYING

    async def pochette(image):
        flux = await image.open_read_async()
        tampon = Buffer(flux.size)
        await flux.read_async(tampon, flux.size, InputStreamOptions.READ_AHEAD)
        return bytes(tampon)

    gestion = await Gestion.request_async()
    morceau, art, essais, s, o, vif = None, '', 0, None, None, 0

    async def regarder():
        """The order first, then what plays."""
        nonlocal morceau, art, essais, s
        if s and o:
            await getattr(s, ORDRES[o])()
        courante = gestion.get_current_session()
        s = choisir(gestion.get_sessions(), courante and courante.source_app_user_model_id, joue)
        p = s and await s.try_get_media_properties_async()
        if not (p and p.title):
            vu.update(etat={}, joueur=None)
            return

        def montrer():
            j, tl = joue(s), s.get_timeline_properties()
            vu.update(joueur=source(s), etat=etat(p.title, p.artist, p.album_title, j, position(tl, j), tl.end_time.total_seconds(),
                                                  art, int(time.time() * 1000)))
        cle = (p.title, p.artist, p.album_title)
        if cle != morceau:
            morceau, art, essais = cle, '', 0
            dire(f'{source(s)} : {p.title} — {p.artist}')
        montrer()  # at once: the cover can take its time, or never come
        if p.thumbnail and not art and essais < 20:  # some players hand the cover a moment after the title
            essais += 1
            try:
                octets = await asyncio.wait_for(pochette(p.thumbnail), 2)
            except TimeoutError:  # it never comes: this song goes without, and the orders don't wait for it again
                octets, essais = b'', 20
            if octets:
                art = hashlib.sha1(octets).hexdigest()[:12]
                if art not in vu['arts']:
                    # named first: suivre removes the others; the one before may still be on its way to the screen
                    vu['arts'] = (vu['arts'] + [art])[-2:]
                    ecrire(dossier, f'art-{art}.txt', data_url(octets))
                montrer()

    while not arret.is_set():
        try:
            await asyncio.wait_for(regarder(), 5)
        except TimeoutError:
            dire('Le lecteur ne répond pas : redemandé.')
            gestion, s = await Gestion.request_async(), None
        except OSError:  # session closed between two reads: the next look tells
            pass
        try:  # an order wakes it at once; the player then takes a moment: looked at every 50 ms for 0.6 s
            o = ordres.get(timeout=0.5 if not jeu_ouvert() else 0.05 if time.monotonic() < vif else 0.2)
            vif = time.monotonic() + 0.6
        except queue.Empty:
            o = None


def accorder(vu, ordres, arret):
    """The volume's side: the level of the player's own slider goes into vu['vol'] (None when it can't be reached), and the screen's
    orders (keys of VOLUME) move it. In a thread of its own, never the player's: see son.py."""
    import son
    volume, joueur, revoir, voulu, limite = None, None, 0, None, 0
    while not arret.is_set():
        try:
            o = ordres.get(timeout=0.3)
        except queue.Empty:
            o = None
        try:
            actuel = vu['joueur'] if jeu_ouvert() else None
            if actuel != joueur or not volume and time.monotonic() > revoir:
                joueur, revoir, voulu = actuel, time.monotonic() + 5, None
                volume = actuel and son.trouver(actuel)
            if not volume:
                vu['vol'] = None
                continue
            lire, regler = volume
            v = lire()
            # a minimized Spotify follows up to a second later, and drops an order for the level it still shows: held for 2 s
            if o:
                voulu, limite = round(min(max((v if voulu is None else voulu) + VOLUME[o], 0), 1), 1), time.monotonic() + 2
            elif time.monotonic() > limite:
                voulu = None
            if voulu is not None and abs(v - voulu) > 0.04:
                regler(voulu)
            vu['vol'] = round(100 * (v if voulu is None else voulu))
        except Exception as x:  # COMError is no OSError: the player was just closed, or its window made again
            volume, revoir, vu['vol'] = None, time.monotonic() + 1, None
            dire(f'Volume : {x!r}')


def suivre(dossier, journaux, arret):
    """The screen's side, every 50 ms: the clicks of the game's log, and what the player's side last said."""
    journal = Journal(journaux)
    toucher = Toucher(dossier / 'calibrage.json', lambda v: camera(journaux.parent, v, jeu_ouvert(), journal.cameras))
    vu, ordres, niveaux = {'etat': {}, 'arts': [], 'joueur': None, 'vol': None}, queue.SimpleQueue(), queue.SimpleQueue()
    lecteur = threading.Thread(target=lambda: asyncio.run(ecouter(dossier, vu, ordres, arret)), daemon=True)
    lecteur.start()
    threading.Thread(target=accorder, args=(vu, niveaux, arret), daemon=True).start()
    while lecteur.is_alive() and not arret.is_set():
        ms = int(time.time() * 1000)
        n = ms // TRANCHE
        lent = not jeu_ouvert()  # nobody at the screen: twice a second is enough
        for t, ligne in journal.lire():
            o = traiter(toucher, ligne, t or ms)
            if o:
                (niveaux if o in VOLUME else ordres).put(o)
        try:
            e = {**vu['etat'], **toucher.etat(ms)}
            if vu['etat'] and vu['vol'] is not None:
                e['vol'] = vu['vol']
            ecrire(dossier, f'm-{n}.json', json.dumps(e, ensure_ascii=False))
            if lent or n % 5 == 0:
                nettoyer(dossier, n, vu['arts'])
        except OSError as x:
            dire(f'Écriture impossible : {x}')
        time.sleep(0.5 if lent else max(0.01, (n + 1) * TRANCHE / 1000 + 0.005 - time.time()))
    arret.set()
    lecteur.join(2)


def en_marche(dossier):
    """True when a PC app is at work there: it writes an m-*.json every 50 ms."""
    try:
        return any(time.time() - f.stat().st_mtime < 3 for f in dossier.glob('m-*.json'))
    except OSError:
        return False


def tourner(dossier, journaux, arret=None):
    """Until arret (a threading.Event) is set, or Ctrl+C."""
    fin = lambda: nettoyer(dossier, int(time.time() * 1000) // TRANCHE + GARDE + 1)
    fin()
    try:
        suivre(dossier, journaux, arret or threading.Event())
    except KeyboardInterrupt:
        pass
    finally:
        fin()


def main():
    dossier = Path(sys.argv[1]) if len(sys.argv) > 1 else DOSSIER
    journaux = Path(sys.argv[2]) if len(sys.argv) > 2 else JOURNAUX
    if not dossier.is_dir():
        sys.exit(f'Dossier introuvable : {dossier}')
    if en_marche(dossier):
        sys.exit('EVO-CarPlay PC tourne déjà (EVO-CarPlay.exe, icône près de l’heure).')
    dire('EVO-CarPlay PC : en marche. Ferme cette fenêtre pour arrêter.')
    tourner(dossier, journaux)


if __name__ == '__main__':
    main()
