# PyInstaller: a single windowed file, named by its properties in Windows' lists. Run by fabriquer.py.
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

projet = Path(SPECPATH).parent
a = Analysis(['evo_carplay.py'], pathex=[str(projet / 'pc'), str(projet / 'outils')],
             datas=[(str(projet / 'app' / 'ecp'), 'app/ecp'), ('icone.ico', '.'), ('marque.png', '.')],
             excludes=['numpy', 'ssl', '_ssl', '_hashlib', 'PIL._avif'])
# it unpacks itself at each start: 750 small files of time zones and translations made it a second longer
a.datas = [d for d in a.datas if not Path(d[0]).as_posix().startswith(('_tcl_data/tzdata', '_tcl_data/msgs', '_tk_data/msgs', '_tk_data/images'))]
EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name='EVO-CarPlay', console=False, upx=False, icon='icone.ico',
    version=VSVersionInfo(ffi=FixedFileInfo(filevers=(1, 0, 0, 0), prodvers=(1, 0, 0, 0)), kids=[
        StringFileInfo([StringTable('040c04b0', [StringStruct(c, 'EVO-CarPlay') for c in ('FileDescription', 'ProductName')])]),
        VarFileInfo([VarStruct('Translation', [1036, 1200])])]))
