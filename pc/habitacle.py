"""The player's sound as if it came out of the car's doors (« Son : Voiture »), in a process of its own which ecp_pc.py starts (enceintes):
the app's window and its other threads can't make it crackle.

Windows hands over the sound of one program only (process loopback), after its volumes. The player's channels are turned down a hundredfold,
too low to be heard, and what is captured is turned up as much, run through the cabin (habitacle.npz) and played. These channels are not the
volume in Windows' mixer, which still works. But Windows keeps them for the program's next runs, and one that has ended can't be put right:
- they are down only while the player plays and somebody drives, and back up the moment it stops;
- a file, marque, stands for as long as they are down: the player, then the outputs where they are. Found at the start, or left behind by a
  player that was killed, it keeps this process going until the player is seen again and put right on each of them.

usage: habitacle.py <marque>   on its standard input, a line of JSON each time something changes: {"joueur": 'Spotify', 'Apple Music' or
null, "jeu": the game's process, "cameras": the address in its log}. Or 'Radio', the app's own (radio.py), which turns itself down when it is
told to: "pid", its process, "bas", whether it is down; asked for by a line @bas 1 or @bas 0 on the standard output. Its input closed, it puts everything back and ends. Three more
arguments when it runs as the game's child, for Discord's screen shares to have the music too: see enfant.py."""
import _winapi
import collections
import contextlib
import ctypes
import json
import math
import sys
import threading
import time
from ctypes import HRESULT, POINTER, byref, wintypes
from pathlib import Path

import numpy as np

sys.coinit_flags = 0  # COM without a window: its objects go from one thread to another
import comtypes  # noqa: E402
import psutil  # noqa: E402
from comtypes import COMMETHOD, GUID, COMObject, IUnknown  # noqa: E402
from pycaw.api.audioclient import WAVEFORMATEX, IAudioClient  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402

from enfant import rejoindre  # noqa: E402
from regard import regard  # noqa: E402
from son import sessions, sorties  # noqa: E402

TAUX, BLOC = 48000, 960  # samples per second; worked on 20 ms at a time
BAS = 0.01  # the player's channels while the cabin plays instead
FORMAT = WAVEFORMATEX(3, 2, TAUX, TAUX * 8, 8, 32, 0)  # two channels of floats


def dire(texte):
    with contextlib.suppress(OSError, ValueError, AttributeError):  # nobody listens any more
        print(texte, flush=True)


# ---------------------------------------------------------------- the sums

class Cabine:
    """Blocks of 2 × BLOC samples in, as many out one block later: through the cabin, the head turned as it is, then a limiter."""
    N = 3072  # of the Fourier transforms: a response and a block fit in

    def __init__(self, fichier=Path(__file__).with_name('habitacle.npz')):
        with np.load(fichier) as z:
            self.reponses = {i: np.fft.rfft(r, self.N) for i, r in enumerate(z['dedans'].astype('f4'))}  # every 5° from -180
            self.reponses['dehors'] = np.fft.rfft(z['dehors'].astype('f4'), self.N)
        self.monte = np.linspace(0, 1, BLOC, endpoint=False, dtype='f4')
        self.cle, self.queue = None, np.zeros((2, self.N - BLOC), 'f4')
        self.attente, self.limite, self.gain = np.zeros((2, BLOC), 'f4'), 1.0, 1.0

    def bloc(self, x, tour):
        """tour: how far the head is turned, in degrees to the left; None: from outside the car."""
        cle, avant = 'dehors' if tour is None else (round(tour / 5) + 36) % 72, self.cle
        self.cle = cle
        if avant in (None, cle):
            y = self.filtrer(x, cle)
        else:  # from one response to the other over the block
            y = self.filtrer(x * (1 - self.monte), avant) + self.filtrer(x * self.monte, cle)
        y = np.fft.irfft(y, self.N)
        y[:, :-BLOC] += self.queue
        self.queue = y[:, BLOC:]
        return self.limiter(y[:, :BLOC])

    def filtrer(self, x, cle):
        return np.einsum('pf,pof->of', np.fft.rfft(x, self.N), self.reponses[cle])  # speakers p, ears o

    def limiter(self, y):
        """Never over 0.97: the gain is down by the time a peak gets out, and comes back up 9 dB a second."""
        limite = min(1.0, 0.97 / max(float(abs(y).max()), 1e-9))
        gain = min(self.limite, limite, self.gain * 1.02)
        out = self.attente * np.linspace(self.gain, gain, BLOC, dtype='f4')
        self.attente, self.limite, self.gain = y, limite, gain
        return out


class File:
    """What is captured and not played yet. The clock that captures and the one that plays never keep quite the same pace: it is read a
    hair faster or slower, 0.05 % at most, so that VISE stays in hand."""
    VISE = 3 * BLOC

    def __init__(self):
        self.vider()

    def vider(self):
        self.x, self.pos, self.moyen, self.prete = np.zeros((2, 0), 'f4'), 0.0, self.VISE, False

    def ajouter(self, x):
        self.x = np.concatenate((self.x, x), axis=1)

    def lire(self):
        """The next block; silence until there is enough in hand, or when it runs out."""
        reste = self.x.shape[1] - self.pos
        if reste > 4 * self.VISE:  # after a hitch: caught up at once
            self.pos += reste - self.VISE
            reste = self.moyen = self.VISE
        self.prete = reste >= (BLOC + 4 if self.prete else self.VISE)
        if not self.prete:
            self.moyen = self.VISE
            return np.zeros((2, BLOC), 'f4')
        self.moyen += (reste - self.moyen) * 0.02
        pas = 1 + min(max((self.moyen - self.VISE) / (20 * TAUX), -5e-4), 5e-4)
        t = self.pos + 1 + np.arange(BLOC) * pas
        i = t.astype(int)
        f = (t - i).astype('f4')
        a, b, c, d = (self.x[:, i + k] for k in (-1, 0, 1, 2))
        y = b + f / 2 * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))  # a curve through four samples
        n = int(self.pos + BLOC * pas)
        self.x, self.pos = self.x[:, n:], self.pos + BLOC * pas - n
        return y


# ---------------------------------------------------------------- Windows' sound

class IAudioCaptureClient(IUnknown):
    _iid_ = GUID('{C8ADBD64-E71E-48a0-A4DE-185C395CD317}')
    _methods_ = [COMMETHOD([], HRESULT, 'GetBuffer', (['out'], POINTER(ctypes.c_void_p)), (['out'], POINTER(wintypes.UINT)),
                           (['out'], POINTER(wintypes.DWORD)), (['out'], POINTER(ctypes.c_uint64)), (['out'], POINTER(ctypes.c_uint64))),
                 COMMETHOD([], HRESULT, 'ReleaseBuffer', (['in'], wintypes.UINT)),
                 COMMETHOD([], HRESULT, 'GetNextPacketSize', (['out'], POINTER(wintypes.UINT)))]


class IAudioRenderClient(IUnknown):
    _iid_ = GUID('{F294ACFC-3146-4483-A7BF-ADDCA7C260E2}')
    _methods_ = [COMMETHOD([], HRESULT, 'GetBuffer', (['in'], wintypes.UINT), (['out'], POINTER(ctypes.c_void_p))),
                 COMMETHOD([], HRESULT, 'ReleaseBuffer', (['in'], wintypes.UINT), (['in'], wintypes.DWORD))]


class IOperation(IUnknown):  # IActivateAudioInterfaceAsyncOperation
    _iid_ = GUID('{72A22D78-CDE4-431D-B8CC-843A71199B6D}')
    _methods_ = [COMMETHOD([], HRESULT, 'GetActivateResult', (['out'], POINTER(HRESULT)), (['out'], POINTER(POINTER(IUnknown))))]


class IFini(IUnknown):  # IActivateAudioInterfaceCompletionHandler
    _iid_ = GUID('{41D949AB-9862-444A-80F6-C261334DA5EB}')
    _methods_ = [COMMETHOD([], HRESULT, 'ActivateCompleted', (['in'], POINTER(IOperation)))]


class IAgileObject(IUnknown):  # called from any thread
    _iid_ = GUID('{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}')
    _methods_ = []


class Fini(COMObject):
    _com_interfaces_ = [IFini, IAgileObject]

    def __init__(self):
        super().__init__()
        self.pret = threading.Event()

    def ActivateCompleted(self, operation):
        self.pret.set()
        return 0


class Cible(ctypes.Structure):  # AUDIOCLIENT_ACTIVATION_PARAMS
    _fields_ = [('genre', wintypes.DWORD), ('pid', wintypes.DWORD), ('mode', wintypes.DWORD)]


class Blob(ctypes.Structure):  # a PROPVARIANT holding one
    _fields_ = [('genre', ctypes.c_uint64), ('taille', wintypes.ULONG), ('octets', ctypes.c_void_p)]


def service(client, interface):
    return client.GetService(byref(interface._iid_)).QueryInterface(interface)


class Entree:
    """The sound of a program and its children. Windows 10 from 2020 (2004) on."""

    def __init__(self, pid):
        ouvrir = ctypes.WinDLL('mmdevapi').ActivateAudioInterfaceAsync
        ouvrir.restype = HRESULT
        ouvrir.argtypes = wintypes.LPCWSTR, POINTER(GUID), ctypes.c_void_p, POINTER(IFini), POINTER(POINTER(IOperation))
        cible = Cible(1, pid, 0)  # process loopback, the process and its children
        blob = Blob(65, ctypes.sizeof(cible), ctypes.addressof(cible))  # VT_BLOB
        fini, operation = Fini(), POINTER(IOperation)()
        ouvrir('VAD\\Process_Loopback', byref(IAudioClient._iid_), byref(blob), fini.QueryInterface(IFini), byref(operation))
        if not fini.pret.wait(3):
            raise OSError('le son du lecteur ne vient pas')
        erreur, client = operation.GetActivateResult()
        if erreur:
            raise OSError(f'le son du lecteur est refusé ({erreur & 0xffffffff:#x})')
        self.client = client.QueryInterface(IAudioClient)
        self.client.Initialize(0, 0x20000, 2000000, 0, byref(FORMAT), None)  # shared, loopback, 0.2 s
        self.tampon = service(self.client, IAudioCaptureClient)
        self.client.Start()

    def lire(self):
        """What came since last time: (when it was played, by time.perf_counter(), 2 × so many samples)."""
        while self.tampon.GetNextPacketSize():
            octets, n, drapeaux, _, t = self.tampon.GetBuffer()
            if drapeaux & 2:  # silence: what the buffer holds means nothing
                x = np.zeros((2, n), 'f4')
            else:
                x = np.ctypeslib.as_array((ctypes.c_float * (2 * n)).from_address(octets)).reshape(n, 2).T.copy()
            self.tampon.ReleaseBuffer(n)
            yield t / 1e7, x


class Sortie:
    """The output the player plays on, for whoever mixes it apart (Wave Link) to go on doing so."""

    def __init__(self, sortie):
        self.client = sortie.Activate(IAudioClient._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioClient)
        self.client.Initialize(0, 0x88000000, 1000000, 0, byref(FORMAT), None)  # shared, converted to the card's own format, 0.1 s
        self.tampon = service(self.client, IAudioRenderClient)
        self.client.Start()

    def en_main(self):
        """Samples still to be played."""
        return self.client.GetCurrentPadding()

    def jouer(self, y):
        x = np.ascontiguousarray(y.T, 'f4')
        ctypes.memmove(self.tampon.GetBuffer(len(x)), x.ctypes.data, x.nbytes)
        self.tampon.ReleaseBuffer(len(x), 0)


def sons(joueur):
    """The player's sounds, but for those that ended."""
    return [s for s in sessions(joueur) if s.State != 2]


def mettre(s, niveau):
    """That sound's channels at niveau."""
    v = s.channelAudioVolume()
    for i in range(v.GetChannelCount()):
        if abs(v.GetChannelVolume(i) - niveau) > 1e-4:
            v.SetChannelVolume(i, niveau, None)


def noter(marque, joueur, basses):
    """In marque, before they go down: the player and its outputs, with those already there."""
    avant = marque.read_text(encoding='utf-8').splitlines() if marque.exists() else []
    marque.write_text('\n'.join([joueur, *sorted(basses.union(avant[1:] if avant[:1] == [joueur] else ()))]), encoding='utf-8')


def rendre(marque, vus=None):
    """The player named in marque back up, wherever it is there to be put right. vus: its sounds, when they are known."""
    joueur, *basses = marque.read_text(encoding='utf-8').splitlines()
    vus = sons(joueur) if vus is None else vus
    for s in vus:
        mettre(s, 1.0)
    remises = {s.sortie[0] for s in vus if s.State != 2}  # one that ended meanwhile did not take it
    if remises and remises.issuperset(basses):
        marque.unlink()


# ---------------------------------------------------------------- the log

def nom(sortie):
    return AudioUtilities.CreateDevice(sortie).FriendlyName


def inventaire(joueur):
    """Every output, the usual one first, and what the player does there."""
    vus = collections.defaultdict(list)
    for s in sessions(joueur):
        vus[s.sortie[0]].append(('en pause', 'joue', 'fini')[s.State])
    return ' ; '.join(f'{nom(d)} : {", ".join(vus[ident]) or "rien"}' for ident, d in sorties())


def part(pris, joue):
    """(whether what was played is in what was captured, how much of it, 1 being all); None when it was too low to tell. The spectrum is
    flattened to find the delay: a tune looks too much like itself a little later, and the game may be far louder."""
    n = 1 << 18
    x = np.fft.rfft(joue, n) * np.conj(np.fft.rfft(pris, n))
    delais = np.fft.irfft(x / (abs(x) + 1e-12), n)[:len(joue) - len(pris)]
    k = int(delais.argmax())
    morceau = joue[k:k + len(pris)]
    force = float((morceau ** 2).sum())
    return (float(delais[k]) > 8 * float(delais.std()), float((morceau * pris).sum()) / force) if force > 1e-9 * len(pris) else None


class Controle:
    """What nobody can see from outside: how loud the player comes in and the cabin goes out, the gaps, and whether a share of the game has
    the music, the game's sound being captured for a second as Discord does."""

    def __init__(self, joueur, jeu):
        self.joueur, self.jeu, self.passe = joueur, jeu, collections.deque(maxlen=3 * TAUX // BLOC)  # the last 3 s played
        self.recu, self.joue, self.trous, self.plein, maintenant = 0.0, 0.0, 0, False, time.monotonic()
        self.bilan, self.partage = maintenant + 5, maintenant + 3  # when each is due

    def sort(self, y, prete):
        self.passe.append(y.mean(axis=0))
        self.joue = max(self.joue, float(abs(y).max()))
        self.plein = self.plein or prete  # filling up at the start is no gap
        self.trous += self.plein and not prete

    def faire(self):
        maintenant = time.monotonic()
        if maintenant > self.bilan:
            db = lambda v: f'{20 * math.log10(v):.0f} dB' if v > 1e-5 else 'rien'
            dire(f'Son : reçu {db(self.recu / BAS)}, joué {db(self.joue)}, {self.trous} trous')
            self.recu, self.joue, self.trous, self.bilan = 0.0, 0.0, 0, maintenant + 60
        if maintenant > self.partage:
            self.partage = math.inf
            threading.Thread(target=self.ecouter, daemon=True).start()

    def ecouter(self):
        """In a thread of its own: it takes far longer than a block."""
        try:
            dire(f'Son : {inventaire(self.joueur)}')
            jeu, fin, x = Entree(self.jeu), time.monotonic() + 1, []
            while time.monotonic() < fin:
                x += [b.mean(axis=0) for _, b in jeu.lire()]
                time.sleep(0.01)
            jeu.client.Stop()
            p = part(np.concatenate(x), np.concatenate(list(self.passe)))
        except (OSError, ValueError, comtypes.COMError) as e:
            dire(f'Son : partage du jeu pas vérifié, {e!r}')
            return
        if p:
            dire(f'Son : un partage du jeu a {"" if p[0] else "PAS "}la musique ({100 * p[1]:.0f} %)')
        else:  # a silence in the song
            self.partage = time.monotonic() + 10


# ---------------------------------------------------------------- the ride

def lieu(ordres):
    """How far the head is turned, None when the car is seen from outside, False when nobody drives (why, in ordres['refus'])."""
    try:
        vue, tour, _ = regard(ordres['jeu'], ordres['cameras'])
    except OSError as e:
        ordres['refus'] = str(e)
        return False
    return tour if vue in ('CockpitCamera', 'DashCamera') else None


class Gardien(threading.Thread):
    """The player's channels: down while it plays, up as soon as it stops, 50 looks a second. Apart from what plays the sound: listing
    Windows' sounds takes long enough to make it crackle."""

    def __init__(self, joueur, marque):
        super().__init__(daemon=True)
        self.joueur, self.marque, self.fin = joueur, marque, threading.Event()
        self.pret = False  # the cabin is ready to play instead: nothing is turned down before
        self.pid = self.sortie = None  # the process its sound comes out of, and the output it goes to
        self.basses = set()  # the outputs where they are down
        self.sur = None  # what was captured after that time went through channels that were down; None: they are up
        self.doute = False  # set by who captures, when it is too loud for that
        self.perdu = False  # that process no longer has any sound, or plays on another output

    def run(self):
        presents, revoir = [], 0
        try:
            while not self.fin.wait(0.02):
                if self.doute or time.monotonic() > revoir:
                    presents, revoir, self.doute = sons(self.joueur), time.monotonic() + 0.5, False
                    siens = [s for s in presents if s.ProcessId == self.pid]
                    ou = [s.sortie[0] for s in siens if s.State == 1]
                    self.perdu = bool(self.pid and (not siens or ou and self.sortie[0] not in ou))
                if self.perdu:
                    continue
                presents = [s for s in presents if s.State != 2]
                joue = [s for s in presents if s.State == 1]
                if joue and not self.pid:  # its output first: jouer waits for the process
                    self.sortie, self.pid = joue[0].sortie, joue[0].ProcessId
                hauts = [s for s in joue if s.channelAudioVolume().GetChannelVolume(0) > 2 * BAS]
                if self.pret and (hauts or joue and not self.sur):
                    self.sur = None
                    self.basses.update(s.sortie[0] for s in joue)
                    noter(self.marque, self.joueur, self.basses)
                    for s in hauts:
                        mettre(s, BAS)
                    self.sur = time.perf_counter() + 0.05
                elif not joue:  # it stopped, maybe for good
                    self.sur = None
                    if presents and self.basses:
                        rendre(self.marque, presents)
                        self.basses.clear()
        except (OSError, comtypes.COMError, psutil.Error) as e:
            dire(f'Son : {e!r}')
        self.perdu = True
        if self.marque.exists():
            rendre(self.marque)


class Poste(threading.Thread):
    """In Gardien's place for the app's own radio: nothing of Windows' to turn down nor to put right."""

    def __init__(self, ordres):
        super().__init__(daemon=True)
        self.ordres, self.source, self.fin = ordres, ordres['pid'], threading.Event()
        self.pid = self.sortie = self.sur = None
        self.pret = self.perdu = self.doute = False

    def run(self):
        demande, revoir = False, 0
        try:
            while not self.fin.wait(0.02):
                self.perdu = self.ordres['pid'] != self.source
                if not self.pid and time.monotonic() > revoir:
                    vus, revoir = sessions(self.source), time.monotonic() + 0.1
                    if vus:
                        self.sortie, self.pid = vus[0].sortie, self.source
                if self.pret and not demande:
                    demande = True
                    dire('@bas 1')
                if demande and self.ordres['bas'] and not self.sur:
                    self.sur = time.perf_counter() + 0.1
        except (OSError, comtypes.COMError) as e:
            dire(f'Son : {e!r}')
            self.perdu = True
        if demande:
            dire('@bas 0')


def jouer(ordres, fini, marque):
    """The player through the cabin, until nobody drives, another player is asked for or this one is gone."""
    joueur = ordres['joueur']
    gardien, qui = (Poste(ordres), ordres['pid']) if joueur == 'Radio' else (Gardien(joueur, marque), joueur)
    gardien.start()
    entree = sortie = None
    muet = time.monotonic() + 3
    try:
        while not gardien.pid:
            if gardien.perdu or fini.wait(0.02) or ordres['joueur'] != joueur or lieu(ordres) is False:
                return
            if time.monotonic() > muet:
                muet = math.inf
                dire(f'Son : {joueur} ne joue nulle part. {inventaire(qui)}')
        entree, sortie, cabine, file = Entree(gardien.pid), Sortie(gardien.sortie[1]), Cabine(), File()
        gardien.pret = True
        ctypes.WinDLL('avrt').AvSetMmThreadCharacteristicsW('Audio', byref(wintypes.DWORD()))  # Windows' own rank for sound
        dire(f'Son : {joueur} dans la voiture')
        ou, vu, volume, controle = lieu(ordres), time.monotonic(), 0.0, Controle(qui, ordres['jeu'])
        while True:
            la = lieu(ordres)
            if la is not False:
                ou, vu = la, time.monotonic()
            partir = gardien.perdu or fini.is_set() or ordres['joueur'] != joueur or time.monotonic() - vu > 0.7
            for t, x in entree.lire():
                sur = gardien.sur
                if not sur or t < sur:
                    file.vider()
                    continue
                fort = float(abs(x).max())
                if fort > 1.2 * BAS:  # the channels are not down: turned up, it would be deafening
                    gardien.doute, x = True, np.zeros_like(x)
                else:
                    controle.recu = max(controle.recu, fort)
                file.ajouter(x / BAS)
            while sortie.en_main() < 3 * BLOC:
                suivant = max(0.0, volume - 0.25) if partir else min(1.0, volume + 0.1)
                y = cabine.bloc(file.lire(), ou) * np.linspace(volume, suivant, BLOC, dtype='f4')
                sortie.jouer(y)
                controle.sort(y, file.prete)
                volume = suivant
            if partir and not volume:
                return
            if gardien.sur:  # it plays
                controle.faire()
            time.sleep(0.005)
    finally:
        gardien.fin.set()
        gardien.join(3)
        for bout in (sortie, entree):
            if bout:
                bout.client.Stop()
        if entree:
            dire('Son : normal')


def main(marque, *app):
    """app: given to the game's child only (enfant). That one ends with the game, and leaves a player it could not put right to the next."""
    ordres, fini = {'joueur': None, 'jeu': 0, 'cameras': 0, 'pid': None, 'bas': False}, threading.Event()
    jeu = None
    if app:
        try:
            jeu = rejoindre(*app)
        except OSError:  # the app or the game is gone already
            return
    sys.stderr = sys.stdout  # what goes wrong reaches the log too
    if jeu:
        def veiller():
            _winapi.WaitForSingleObject(jeu, _winapi.INFINITE)
            fini.set()
        threading.Thread(target=veiller, daemon=True).start()

    def entendre():
        with contextlib.suppress(OSError, ValueError, TypeError):
            for ligne in sys.stdin:
                ordres.update(json.loads(ligne))
        fini.set()
    threading.Thread(target=entendre, daemon=True).start()

    def trace():
        """When marque was made, None without one."""
        with contextlib.suppress(OSError):
            return marque.stat().st_mtime_ns
    laissee, attente = None, ''
    while True:
        if fini.is_set():  # only a player left low keeps it here, until another one of these is at work: it makes marque anew
            laissee = laissee or trace()
            if app or not laissee or trace() != laissee:
                return
        try:
            if marque.exists():
                rendre(marque)
            if ordres['joueur'] and not fini.is_set():
                if lieu(ordres) is not False:
                    attente = ''
                    jouer(ordres, fini, marque)
                elif attente != ordres.get('refus'):
                    attente = ordres.get('refus')
                    dire(f'Son : en attente, {attente}')
        except (OSError, comtypes.COMError, psutil.Error) as e:
            dire(f'Son : {e!r}')
            time.sleep(1)
        time.sleep(2 if marque.exists() else 0.2)


if __name__ == '__main__':
    main(Path(sys.argv[1]), *map(int, sys.argv[2:]))
