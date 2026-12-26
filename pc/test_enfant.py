"""Checks enfant.py on a made-up game, without a sound.
usage: py -3.14 test_enfant.py"""
import subprocess
import sys
import time
from pathlib import Path

from enfant import Enfant

NOUS = f'import sys, os, time; sys.path.insert(0, {str(Path(__file__).parent)!r}); from enfant import rejoindre, _winapi; '
ECHO = NOUS + '''jeu = rejoindre(*map(int, sys.argv[1:]))
for l in sys.stdin: print(os.getppid(), l.strip(), flush=True)
print('fin')'''
AVEC_LE_JEU = NOUS + '_winapi.WaitForSingleObject(rejoindre(*map(int, sys.argv[1:])), 20000)'


def jeu():
    return subprocess.Popen([sys.executable, '-c', 'input()'], stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)


g = jeu()
try:
    p = Enfant([sys.executable, '-c', ECHO], g.pid)  # the game's child, that hears and answers, until its input is closed
    p.stdin.write('Léa écoute\n')
    p.stdin.flush()
    assert p.stdout.readline() == f'{g.pid} Léa écoute\n' and p.poll() is None
    p.stdin.close()
    assert p.wait(5) == 0 and p.stdout.read() == 'fin\n'
    lent = Enfant([sys.executable, '-c', 'import time; time.sleep(30)'], g.pid)  # one that would not leave is cut short
    t = time.monotonic()
    assert lent.wait(.3) == 1 and time.monotonic() - t < 1.5 and lent.stdout.read() == ''
    p = Enfant([sys.executable, '-c', AVEC_LE_JEU], g.pid)  # one that ends with the game
    time.sleep(1.5)
    assert p.poll() is None
finally:
    g.kill()
t = time.monotonic()
assert p.wait(5) == 0 and time.monotonic() - t < 2
for parent in (g.pid, 1):  # a game that has just gone: refused, or over at once; no process at all: refused
    try:
        assert Enfant([sys.executable, '-c', AVEC_LE_JEU], parent).wait(5) == 0 and parent != 1
    except OSError:
        pass
print('OK')
