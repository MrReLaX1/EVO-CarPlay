"""Checks habitacle.py without a sound: its sums, then its care for the player's channels, with a made-up player.
usage: py -3.14 test_habitacle.py"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import habitacle as h

B = h.BLOC
rng = np.random.default_rng(1)


def passer(cabine, x, tour=lambda i: 0):
    return np.concatenate([cabine.bloc(x[:, i:i + B].astype('f4'), tour(i // B)) for i in range(0, x.shape[1], B)], axis=1)


# the cabin: a click in the left door comes out as its response, one block later
with np.load(Path(h.__file__).with_name('habitacle.npz')) as z:
    droit, dehors = z['dedans'][36].astype('f4'), z['dehors'].astype('f4')
x = np.zeros((2, 6 * B))
x[0, 100] = .1
for tour, reponse in ((0, droit), (None, dehors)):
    y = passer(h.Cabine(), x, lambda i: tour)
    assert abs(y[:, B + 100:B + 100 + 2048] - .1 * reponse[0]).max() < 1e-6 and abs(y[:, :B + 100]).max() < 1e-6
# about as loud as before, whichever way the head is turned, on music-like noise
bruit = np.fft.irfft(np.fft.rfft(rng.standard_normal((2, 100 * B))) / np.sqrt(np.arange(1, 50 * B + 2)), 100 * B)
bruit *= .05 / bruit.std()
for tour in (-180, -40, 0, 40):
    assert abs(20 * np.log10(passer(h.Cabine(), bruit, lambda i: tour).std() / .05)) < 5, tour
# the head turning all the way round, out of the car and back: no click (a step steeper than the note itself)
note = np.tile(.2 * np.sin(2 * np.pi * 220 * np.arange(200 * B) / h.TAUX), (2, 1))
y = passer(h.Cabine(), note, lambda i: None if 120 < i < 150 else (i * 7) % 360 - 180)
assert abs(np.diff(y[:, 4 * B:])).max() < .2 * 2 * np.pi * 220 / h.TAUX * 2.5
# the limiter
y = passer(h.Cabine(), np.concatenate((bruit, 40 * bruit, bruit), axis=1))
assert .9 < abs(y).max() <= .9701

# what is in hand: ten minutes with a clock 0.02 % ahead, then behind, and never a gap nor a jump in the note
for ecart in (2e-4, -2e-4):
    f, n, du, garde = h.File(), 0, 0.0, []
    for i in range(30000):
        du += B * (1 + ecart)
        k = int(du) - n
        f.ajouter(np.tile(np.sin(2 * np.pi * 440 * np.arange(n, n + k) / h.TAUX), (2, 1)).astype('f4'))
        n += k
        y = f.lire()
        if i == 28500:
            garde = []
        if 5 < i < 1500 or i >= 28500:
            garde.append(y[0].copy())
        if i in (1499, 29999):
            s = np.concatenate(garde)
            assert abs(s).max() < 1.001 and abs(np.diff(s)).max() < 2 * np.pi * 440 / h.TAUX * 1.01, (ecart, i)
    assert abs(f.x.shape[1] + B - f.VISE) < 2 * B, (ecart, f.x.shape)
f = h.File()
f.ajouter(np.ones((2, 2 * B), 'f4'))
assert not f.lire().any()  # not enough in hand yet
f.ajouter(np.ones((2, B), 'f4'))
assert f.lire().all() and f.lire().all() and not f.lire().any()  # then it runs out
f.ajouter(np.ones((2, 40 * B), 'f4'))
assert f.lire().all() and f.x.shape[1] < 3 * B  # a hitch: caught up at once


# the share: the music found in the game's sound even far louder, a tune that repeats itself included; not found when it is not there
air = sum(np.sin(2 * np.pi * f * np.arange(3 * h.TAUX) / h.TAUX) for f in (220, 330, 440)) * .02 + rng.standard_normal(3 * h.TAUX) * .003
moteur = np.convolve(rng.standard_normal(h.TAUX + 200), np.ones(200) / 14, 'valid')[:h.TAUX] * .2
for avec, attendu in ((1, True), (.5, True), (0, False)):
    la, combien = h.part(avec * air[90000:90000 + h.TAUX] + moteur, air)
    assert la == attendu and (not la or abs(combien - avec) < .35), (avec, la, combien)
assert h.part(moteur, 0 * air) is None  # nothing was played

# the player's channels, with a made-up player, card and game
class Son:
    def __init__(self, pid=7, voies=1.0):
        self.State, self.ProcessId, self.voies, self.sortie = 1, pid, voies, ('casque', 'son casque')

    def channelAudioVolume(self):
        return self

    def GetChannelCount(self):
        return 1

    def GetChannelVolume(self, i):
        return self.voies

    def SetChannelVolume(self, i, v, _):
        assert self.State != 2, 'too late: it has ended'
        self.voies = v


class Carte:
    """Captures what the player plays, a note at half volume, as Windows does, after its channels; plays at the pace of time."""
    fort, sur = [], None

    def __init__(self, pid_ou_sortie):
        if isinstance(pid_ou_sortie, str):
            Carte.sur = pid_ou_sortie
        self.pris = self.t0 = time.perf_counter()
        self.joue, self.client = 0, SimpleNamespace(Stop=lambda: None)

    def lire(self):
        t, avant = time.perf_counter(), self.pris
        self.pris = t
        yield avant, np.full((2, max(1, int((t - avant) * h.TAUX))), sum(.5 * s.voies for s in monde.sons if s.State == 1), 'f4')

    def en_main(self):
        return max(0, self.joue - int((time.perf_counter() - self.t0) * h.TAUX))

    def jouer(self, y):
        self.joue += y.shape[1]
        Carte.fort.append(float(abs(y).max()))


class Fil:
    """The process's standard input."""
    lignes = ['{"joueur": "Spotify", "jeu": 1, "cameras": 2}']

    def __iter__(self):
        while True:
            if self.lignes:
                ligne = self.lignes.pop(0)
                if ligne is None:
                    return
                yield ligne
            time.sleep(.005)


def refus(pid):
    refus.fois += 1
    assert monde.sons[0].voies == 1
    raise OSError('refused')


refus.fois = 0
monde = SimpleNamespace(sons=[Son()], lieu=False)  # nobody drives yet
h.sons = lambda joueur: [s for s in monde.sons if s.State != 2]
h.Entree = h.Sortie = Carte
h.sessions, h.sorties, h.nom = lambda joueur: monde.sons, lambda: [('casque', 'son casque'), ('enceintes', 'ses enceintes')], str
h.lieu = lambda ordres: monde.lieu
h.sys.stdin = Fil()


def attendre(test, s=3):
    fin = time.monotonic() + s
    while not test():
        assert time.monotonic() < fin, (monde, [vars(s) for s in monde.sons], marque.exists(), Carte.fort[-5:])
        time.sleep(.005)


with tempfile.TemporaryDirectory() as d:
    marque = Path(d) / 'son.txt'
    fil = threading.Thread(target=h.main, args=(marque,), daemon=True)
    fil.start()
    time.sleep(.5)
    son = monde.sons[0]
    assert son.voies == 1 and not marque.exists() and not Carte.fort
    h.Entree = refus  # a Windows too old to hand the sound over: it is left alone
    monde.lieu = -40.0
    attendre(lambda: refus.fois > 1, 4)
    assert son.voies == 1 and not marque.exists() and not Carte.fort
    h.Entree = Carte
    attendre(lambda: son.voies == h.BAS and marque.exists())
    attendre(lambda: Carte.fort and Carte.fort[-1] > .2)  # through the cabin, as loud as it was
    son.State = 0  # paused: back up at once
    attendre(lambda: son.voies == 1 and not marque.exists(), .15)
    son.State = 1
    attendre(lambda: son.voies == h.BAS and marque.exists(), .15)
    neuf = Son()  # another sound of the player's, at full volume: never turned up a hundredfold
    Carte.fort.clear()
    monde.sons.append(neuf)
    attendre(lambda: neuf.voies == h.BAS, 1)
    time.sleep(.3)
    assert max(Carte.fort) <= .9701 and son.voies == h.BAS
    son.State = neuf.State = 2  # killed while it played: its next run starts low, and is put right
    time.sleep(.9)
    assert marque.exists()
    son = Son(9, h.BAS)
    son.State = 0
    monde.sons = [son]
    attendre(lambda: son.voies == 1 and not marque.exists(), 3)
    son.State = 1
    attendre(lambda: son.voies == h.BAS)
    monde.lieu = False  # out of the car
    attendre(lambda: son.voies == 1 and not marque.exists(), 1.5)
    monde.lieu = None  # seen from outside
    attendre(lambda: son.voies == h.BAS)
    Carte.fort.clear()
    assert Carte.sur == 'son casque'
    ailleurs = Son(9)  # it goes on, on another output (Windows', or Wave Link's for music): opened again there, the old one put right
    ailleurs.sortie = 'enceintes', 'ses enceintes'
    son.State = 0
    monde.sons = [son, ailleurs]
    attendre(lambda: ailleurs.voies == h.BAS and Carte.sur == 'ses enceintes' and Carte.fort)
    assert son.voies == 1
    son = ailleurs
    Fil.lignes.append('{"joueur": null}')  # « Son : Normal »
    attendre(lambda: son.voies == 1 and not marque.exists(), 1)
    Fil.lignes.append('{"joueur": "Spotify"}')
    attendre(lambda: son.voies == h.BAS)
    Fil.lignes.append(None)  # the app is gone
    fil.join(2)
    assert not fil.is_alive() and son.voies == 1 and not marque.exists()
    # as the game's child: it ends with the game, at once, the player back up
    for parti in (False, True):
        jeu = subprocess.Popen([sys.executable, '-c', 'input()'], stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        h.rejoindre = lambda *a: int(jeu._handle)
        Fil.lignes.append('{"joueur": "Spotify", "jeu": 1, "cameras": 2}')
        fil = threading.Thread(target=h.main, args=(marque, 1, 2, 3), daemon=True)
        fil.start()
        attendre(lambda: son.voies == h.BAS and marque.exists())
        if parti:  # killed low just before: it does not wait for its return
            son.State = 2
        jeu.kill()
        fil.join(3)
        assert not fil.is_alive() and marque.exists() == parti and (parti or son.voies == 1), parti
        Fil.lignes.append(None)  # what listened for it in this process
        attendre(lambda: not Fil.lignes)
    # on its own, the app gone: it waits for that player, but not once another one of these has turned one down
    monde.sons = []
    for autre in (False, True):
        marque.write_text('Spotify\ncasque')
        Fil.lignes.append(None)
        fil = threading.Thread(target=h.main, args=(marque,), daemon=True)
        fil.start()
        time.sleep(.5)
        assert fil.is_alive() and marque.exists()
        monde.sons = [Son(11, h.BAS)]  # on that same output: a sound of it elsewhere would not do
        if autre:
            marque.write_text('Spotify')
        fil.join(3)
        assert not fil.is_alive() and marque.exists() == autre and monde.sons[0].voies == (h.BAS if autre else 1), autre
        monde.sons = []

print('OK')
