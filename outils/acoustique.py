"""Makes pc\\habitacle.npz: what the music sounds like in the driver's ears when it comes out of the car's two doors, for each way the head can
be turned. Worked out from a box with the size and the walls of a cabin (image sources) and a ball for a head: nothing recorded.
usage: py -3.14 acoustique.py   (half a minute)"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

TAUX, LONG = 48000, 2048  # samples per second, samples kept: 43 ms, a cabin is dull
SON = 343.0
LARGE, HAUT, PROFOND = 1.45, 1.15, 2.3  # the inside, in metres: x from the right window to the left one, y up, z ahead
TETE = np.array([LARGE / 2 + .36, .92, 1.05])  # left-hand drive, as the 21 cars
GRAVES = np.array([LARGE - .06, .38, 1.75]), np.array([.06, .38, 1.75])  # the doors, left then right
AIGUS = np.array([LARGE - .1, .82, 2.05]), np.array([.1, .82, 2.05])  # the feet of the windscreen
# how much each wall gives back: windows, floor, roof, windscreen and seats
VITRES, SOL, TOIT, BOUTS = .55, .30, .62, .50
F = np.fft.rfftfreq(2 * LONG, 1 / TAUX)
FS = np.maximum(F, 1)


def images(source, ordre=5):
    """The source seen in the walls, mirrors of mirrors: (place, strength, bounces)."""
    for i in range(-ordre, ordre + 1):
        for j in range(abs(i) - ordre, ordre - abs(i) + 1):
            for k in range(abs(i) + abs(j) - ordre, ordre - abs(i) - abs(j) + 1):
                place = [n * cote + (cote - x if n % 2 else x) for n, cote, x in zip((i, j, k), (LARGE, HAUT, PROFOND), source)]
                sol, toit = (abs(j) + (j < 0)) // 2, (abs(j) + (j > 0)) // 2
                yield np.array(place), VITRES ** abs(i) * SOL ** sol * TOIT ** toit * BOUTS ** abs(k), abs(i) + abs(j) + abs(k)


def bosse(f0, db, q):
    return 10 ** (db / 20 / (1 + ((FS / f0 - f0 / FS) * q) ** 2))


def dedans(tour):
    """2 speakers × 2 ears × LONG samples, the head turned by so many degrees to the left."""
    a = np.radians(tour)
    gauche = np.array([np.cos(a), 0, -np.sin(a)])  # where the left ear points
    r = np.zeros((2, 2, len(F)), complex)
    for voie in (0, 1):
        for source, filtre in ((GRAVES[voie], 1 / (1 + (FS / 3000) ** 4)),
                               (AIGUS[voie], 1.1 / (1 + (3000 / FS) ** 4) / (1 + (FS / 15000) ** 4))):
            for place, force, rebonds in images(source):
                terne = filtre * force / np.sqrt(1 + (FS * (1 + rebonds) / 9000) ** 2)  # each bounce dulls
                for oreille, cote in ((0, gauche), (1, -gauche)):
                    v = place - TETE - .0875 * cote
                    d = np.linalg.norm(v)
                    # the shadow of the head: up to 6 dB more on the ear's side, down to -20 on the other, above 1250 Hz
                    ombre = (1 + 1j * F / 1250 * (1 + .9 * v @ cote / d)) / (1 + 1j * F / 1250)
                    r[voie, oreille] += terne / max(d, .3) * ombre * np.exp(-2j * np.pi * F * d / SON)
    r *= bosse(120, 4, 1.2) * bosse(260, -2.5, 1.5) * bosse(1000, -2, 1.4) / (1 + (55 / FS) ** 4)
    return court(r)


def dehors():
    """From outside, windows up: the low notes, the same everywhere."""
    s = 1j * F / 330
    return court(np.array([[.62, .5], [.62, .5]])[..., None] / 2 / (1 + 1.414 * s + s * s) * (1j * F / 40 / (1 + 1j * F / 40)) * bosse(90, 5, 1))


def court(r):
    r = np.fft.irfft(r, 2 * LONG)[..., :LONG]
    r[..., -LONG // 4:] *= np.linspace(1, 0, LONG // 4)
    return r


def force(r):
    """How loud ordinary music comes out (pink, mostly the same on both sides), to the ear: the K weighting of broadcasters."""
    h = np.fft.rfft(r, 2 * LONG)
    k = (1 + 1.55 / (1 + (1500 / FS) ** 4)) / (1 + (45 / FS) ** 4) / FS
    pareil = .7
    return float(((pareil * abs(h.sum(0)) ** 2 + (1 - pareil) * (abs(h) ** 2).sum(0)) * k)[:, F > 20].sum() / (2 * k[F > 20].sum()))


if __name__ == '__main__':
    tours = range(-180, 180, 5)
    with ProcessPoolExecutor() as ex:
        r = np.array(list(ex.map(dedans, tours)))
    droit = force(r[36])  # turned on, it is as loud as before
    d = dehors()
    fichier = Path(__file__).resolve().parent.parent / 'pc' / 'habitacle.npz'
    np.savez_compressed(fichier, dedans=(r / np.sqrt(droit)).astype(np.float16), dehors=(d / np.sqrt(force(d)) * 10 ** (-7 / 20)).astype(np.float16))
    print(fichier.name, fichier.stat().st_size // 1024, 'Ko')
