"""Checks volant.py on the game's own program, mapped by another process and never started: the wheel its code draws, as it comes, smoothed,
then put back. The game may be running: it is not looked at.
usage: py -3.14 test_volant.py <AssettoCorsaEVO.exe>"""
import ctypes
import os
import struct
import subprocess
import sys

import volant

EXE = sys.argv[1]
ICI, AVANT, _ = volant.passage(EXE, 0)


def enfant():
    """The game's stand-in. « mesurer »: that piece of its code draws a wheel pushed to its stop, in the player's car then in another one;
    says how many steps each takes from 10 to 90 % of the way."""
    k = ctypes.windll.kernel32
    k.LoadLibraryExW.restype = k.VirtualAlloc.restype = ctypes.c_void_p
    base = k.LoadLibraryExW(ctypes.c_wchar_p(EXE), None, 1)  # DONT_RESOLVE_DLL_REFERENCES: none of it runs
    pont = k.VirtualAlloc(None, 4096, 0x3000, 0x40)

    def ecrire(place, octets):
        k.VirtualProtect(ctypes.c_void_p(place), len(octets), 0x40, ctypes.byref(ctypes.c_ulong()))
        ctypes.memmove(place, octets, len(octets))

    def aller(place):
        return b'\x48\xb8' + struct.pack('<Q', place) + b'\xff\xe0'
    # in: rsi = the car, rdi = what is drawn of it, xmm9 = 0; out, 185 bytes on: the angle is drawn, and kept for the next step
    ecrire(pont, bytes.fromhex('56574883ec68c578294c24204889ce4889d7c4413057c9') + aller(base + ICI))
    ecrire(pont + 128, bytes.fromhex('c578284c24204883c4685f5ec3'))
    ecrire(base + ICI + 185, aller(pont + 128))
    dessiner = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(pont)
    joueur, butee, direction, angle, reste = (struct.unpack_from('<I', AVANT, i)[0] for i in (2, 11, 19, 29, 59))
    for ordre in map(str.strip, sys.stdin):
        if ordre == 'changer':  # as another version of the game would be
            ecrire(base + ICI + 24, b'\x13')
        if ordre != 'mesurer':
            print(ctypes.string_at(base + ICI, len(AVANT)).hex(), flush=True)
            continue
        pas = []
        for c_est_lui in (True, False):
            auto, dessin, parts = ctypes.create_string_buffer(0xa000), ctypes.create_string_buffer(0x1000), []
            struct.pack_into('<?', auto, joueur, c_est_lui)
            for place, v in ((butee, 320), (direction, 1), (reste, .95)):
                struct.pack_into('<f', auto, place, v)
            for _ in range(1000):
                dessiner(auto, dessin)
                parts.append(struct.unpack_from('<f', dessin, angle)[0] / 320)
            assert .999 < parts[-1] <= 1.001
            pas.append(sum(.1 < p < .9 for p in parts))
        print(*pas, flush=True)


if sys.argv[2:] == ['enfant']:
    enfant()
    sys.exit()

p = subprocess.Popen([sys.executable, '-B', __file__, EXE, 'enfant'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                     creationflags=subprocess.CREATE_NO_WINDOW)


def dire(ordre):
    p.stdin.write(ordre + '\n')
    p.stdin.flush()
    return p.stdout.readline().strip()


def refuse(pid, erreur):
    try:
        volant.regler(pid, .97)
    except erreur:
        return True


try:
    assert dire('relire') == AVANT.hex() and dire('mesurer') == '0 42'  # the player's wheel jumps, the others' take their time
    for reste in (None, *volant.RESTES, .99, None, .97, None):  # from any of them to any other
        volant.regler(p.pid, reste)
        pas = sum(.1 < 1 - reste ** n < .9 for n in range(1, 1001)) if reste else 0
        assert dire('mesurer') == (f'{pas} {pas}' if reste else '0 42'), reste
    assert dire('relire') == AVANT.hex()
    autre = dire('changer')
    assert autre != AVANT.hex() and refuse(p.pid, LookupError) and dire('relire') == autre  # not written in what it doesn't know
    assert refuse(os.getpid(), OSError) and refuse(0, OSError)  # no game there
finally:
    p.kill()
print('OK')
