"""Checks how son.py wakes up a minimized Spotify, on a made-up window: nobody's Spotify is touched.
usage: py -3.14 test_son.py"""
import ctypes
from types import SimpleNamespace

import son


class Fenetre:
    """A window, minimized though maximized before; its slider is there once it has been shown."""

    def __init__(self, reduite=True, visible=True, muette=False, devant=0):
        self.reduite, self.visible, self.muette, self.devant, self.montree, self.faits = reduite, visible, muette, devant, False, []

    def IsIconic(self, h):
        return self.reduite

    def IsWindowVisible(self, h):
        return self.visible

    def GetForegroundWindow(self):
        return self.devant

    def GetWindowPlacement(self, h, p):
        p._obj.drapeaux, p._obj.etat, p._obj.normale.right = 2, 2, 1200  # to come back maximized

    def SetWindowPos(self, h, apres, *a):
        self.faits.append(('au fond', apres, a[-1]))

    def ShowWindow(self, h, etat):
        self.faits.append(etat)
        self.reduite, self.montree = False, True

    def SetWindowPlacement(self, h, p):
        self.faits.append((p._obj.etat, p._obj.drapeaux, p._obj.normale.right))
        self.reduite = True


def essayer(h, f):
    son.ctypes = SimpleNamespace(WinDLL=lambda nom: f, sizeof=ctypes.sizeof, byref=ctypes.byref)
    son.fenetres, son.curseur = lambda programme: [h], lambda programme='': 'curseur' if f.montree and not f.muette else None
    return son.reveiller()


f = Fenetre()
assert essayer(1, f) == 'curseur' and f.reduite and f.faits == [('au fond', 1, 0x13), 4, (7, 2, 1200)], f.faits
assert essayer(1, f) is None and len(f.faits) == 3  # not again at once
for h, f in ((2, Fenetre(reduite=False)), (3, Fenetre(visible=False))):  # open, or in the tray: left alone
    assert essayer(h, f) is None and not f.faits
f = Fenetre(muette=True)  # nothing to be had from it: minimized again, and never bothered any more
assert essayer(4, f) is None and f.reduite and son.reveils[4] == son.math.inf
f = Fenetre(devant=5)  # its user came to it meanwhile: it stays open
assert essayer(5, f) == 'curseur' and not f.reduite
print('OK')
