"""Self-check for crochet.py and installation.py, on fake packages built in the same format (key-XOR'd data,
256-byte records, footer, key padding): poser then retirer must give back the exact same file, and so must
installer then desinstaller, also across a game update. Writes only in the work folder.
usage: python -I test_crochet.py <a real page> <empty work folder> [its path in the package]"""
import hashlib, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from kspkg import load, read
import crochet
from faux_paquet import build

page_src, work = map(os.path.abspath, sys.argv[1:3])
page = open(page_src, 'rb').read()
other = ('content\\cars\\x\\displays\\display.js', b'console.log(1);\n' * 40)
name = sys.argv[3] if len(sys.argv) > 3 else 'content\\cars\\x\\displays\\display_2.html'


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


assert crochet.game_running(os.path.basename(sys.executable)) and not crochet.game_running('pas-un-jeu.exe')
pkg = os.path.join(work, 'fake.kspkg')
before = build(pkg, (other, (name, page)))


def page_now(n):
    f, k, table = load(pkg)
    try:
        return read(f, k, table[n])
    finally:
        f.close()


assert page_now(name) == page
bdir = os.path.join(work, 'sauvegarde')
assert crochet.run(pkg, name, 'poser', bdir, check_game=False) == 'done'
got = page_now(name)
assert crochet.hook_for(name) in got and len(got) == len(page) and page_now(other[0]) == other[1]
assert crochet.run(pkg, name, 'poser', bdir, check_game=False) == 'already hooked'
assert crochet.run(pkg, name, 'retirer', bdir, check_game=False) == 'done'
assert sha(pkg) == before, 'not back to the exact original'
assert crochet.run(pkg, name, 'retirer', bdir, check_game=False) == 'not hooked' and sha(pkg) == before
print('OK: poser then retirer give back the exact original file')

# installation.py (EVO-CarPlay.exe's two buttons) on a package holding every page it hooks, with fake game folders
os.environ['ECP_ACE'], os.environ['ECP_JEU'] = os.path.join(work, 'ACE'), pkg
import installation as inst  # noqa: E402  (after the two variables: it reads them when it loads)

rects = re.search(r'var RECTS = \{(.*?)\};', open(inst.APP / 'ecp.js', encoding='utf-8').read(), re.S).group(1)
assert sorted(re.findall(r'(ks_\w+):', rects)) == sorted(inst.VOITURES), 'the pages hooked are not the cars of ecp.js RECTS'
pages, quiet = list(inst.PAGES), lambda i, nom: None
assert inst.trouver_jeu() == inst.Path(pkg) and str(inst.ECP).startswith(work) and str(inst.SAUVEGARDE).startswith(work)
before = build(pkg, [other] + [(p, page) for p in pages])
assert inst.etat(pkg) == ([], 'absents')
assert inst.installer(pkg, quiet, check_game=False) == []
assert inst.etat(pkg) == (pages, 'à jour') and all(crochet.hook_for(p) in page_now(p) for p in pages)
saved = {f.name: f.read_bytes() for f in inst.SAUVEGARDE.iterdir()}
assert len(saved) == len(pages)
assert inst.installer(pkg, quiet, check_game=False) == []  # again: nothing changes
assert {f.name: f.read_bytes() for f in inst.SAUVEGARDE.iterdir()} == saved
(inst.ECP / 'calibrage.json').write_text('{}')  # made by the PC app: goes too
assert inst.desinstaller(pkg, quiet, check_game=False) == [] and sha(pkg) == before
assert not inst.ECP.exists() and not inst.SAUVEGARDE.parent.exists()
assert inst.desinstaller(pkg, quiet, check_game=False) == [] and sha(pkg) == before
# a game update: new pages (one changed, all moved) while the old backups are still there
assert inst.installer(pkg, quiet, check_game=False) == []
updated = build(pkg, [other, ('content\\cars\\y\\displays\\display.js', b'x' * 999)] +
                [(p, page.replace(b'</body>', b'<!-- v2 --></body>') if i == 3 else page) for i, p in enumerate(pages)])
assert inst.etat(pkg) == ([], 'à jour')
assert inst.installer(pkg, quiet, check_game=False) == []
assert inst.desinstaller(pkg, quiet, check_game=False) == [] and sha(pkg) == updated
# a hooked page without its saved original: said, not touched, and the other originals kept
assert inst.installer(pkg, quiet, check_game=False) == []
perdue = inst.SAUVEGARDE / (re.sub(r'[\\/:]', '_', pages[0]) + '.json')
perdue.unlink()
rates = inst.desinstaller(pkg, quiet, check_game=False)
assert [r[0] for r in rates] == [inst.PAGES[pages[0]]] and inst.etat(pkg)[0] == pages[:1] and inst.SAUVEGARDE.exists()
print('OK: installer then desinstaller give back the exact package, also after a game update; a lost original is said')
