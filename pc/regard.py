"""Where the driver looks, for the touch and the sound: in the game's memory, which is read and never written."""
import ctypes
import struct
from ctypes import wintypes


def regard(pid, gestion):
    """(the car's camera in use, how far the head is turned in degrees to the left, how far it is thrown by the car, [x, y, z] in metres).
    The head turns with the look keys or the steering wheel, in the cockpit and dash cameras only. pid: the game's process; gestion: the
    address of its CameraManager, which its log gives. OSError when nobody drives, or when it can't be read."""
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

    def en_cours(objet):
        """What a manager uses now, and its C++ class by name: names outlive the game's updates, places in memory don't."""
        o, = lire(objet + 0x28, '<Q')
        table, = lire(o, '<Q')
        fiche, = lire(table - 8, '<Q')  # RTTICompleteObjectLocator: 4th, the type's place in the exe; 6th, its own
        *_, genre, _, soi = lire(fiche, '<6I')
        return o, lire(fiche - soi + genre + 16, '48s')[0].split(b'\0')[0]
    try:
        mode, classe = en_cours(gestion)
        if classe != b'.?AVCameraDrivableManager@@':
            raise OSError('personne au volant')
        camera, classe = en_cours(mode)
        vue = classe[4:-2].decode('ascii', 'replace')
        touches, *tete, volant = 0.0, 0.0, 0.0, 0.0, 0.0
        if vue in ('CockpitCamera', 'DashCamera'):
            touches, *tete = lire(camera + 0x3c, '<f16x3f')
        if vue == 'CockpitCamera':
            volant, = lire(camera + 0x7c, '<f')
    finally:
        k.CloseHandle(jeu)
    if not (abs(touches + volant) <= 180 and max(map(abs, tete)) < 1):
        raise OSError('caméra du jeu changée')
    return vue, touches + volant, tete
