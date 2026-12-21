"""Builds EVO-CarPlay.exe in the project's folder: its icon and mark first (drawn here), then PyInstaller.
usage: py -3.14 fabriquer.py [icone]   (icone: the two pictures only)"""
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ICI = Path(__file__).resolve().parent
C = 1024


def dessiner():
    """An italic E whose middle arm is a play triangle: marque.png (alone), icone.ico (on its tile)."""
    e, t = Image.new('L', (C, C)), Image.new('L', (C, C))
    x = lambda x, y: x + 70 * (512 - y) / 222  # the slant
    for masque, points, w in ((e, [(724, 290), (300, 290), (300, 734), (724, 734)], 112),
                              (t, [(520, 408), (520, 616), (706, 512), (520, 408), (520, 616)], 44)):
        d, p = ImageDraw.Draw(masque), [(x(*q), q[1]) for q in points]
        if masque is t:
            d.polygon(p[:3], fill=255)
        d.line(p, fill=255, width=w, joint='curve')
        for a, b in p:
            d.ellipse((a - w / 2, b - w / 2, a + w / 2, b + w / 2), fill=255)
    corail = Image.composite(Image.new('RGB', (C, C), '#e8307a'), Image.new('RGB', (C, C), '#ff8060'), Image.linear_gradient('L').resize((C, C)))
    marque = Image.new('RGBA', (C, C), (255, 255, 255, 0))
    marque.paste('#ffffff', mask=e)
    marque.paste(corail, mask=t)
    boite = marque.getbbox()
    cote = max(boite[2] - boite[0], boite[3] - boite[1])
    cx, cy = (boite[0] + boite[2]) // 2, (boite[1] + boite[3]) // 2
    marque.crop((cx - cote // 2, cy - cote // 2, cx + cote // 2, cy + cote // 2)).resize((512, 512), Image.LANCZOS).save(ICI / 'marque.png')

    tuile = Image.composite(Image.new('RGB', (C, C), '#0a0c12'), Image.new('RGB', (C, C), '#2b4170'), Image.linear_gradient('L').resize((C, C))).convert('RGBA')
    tuile.alpha_composite(marque)
    forme = Image.new('L', (C, C))
    tours = [math.radians(i / 2) for i in range(720)]
    ImageDraw.Draw(forme).polygon([tuple(C / 2 + C / 2 * math.copysign(abs(f(a)) ** .4, f(a)) for f in (math.cos, math.sin)) for a in tours], fill=255)
    tuile.putalpha(forme)
    tuile.save(ICI / 'icone.ico', sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])


def fabriquer():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--distpath', str(ICI.parent), '--workpath', tmp,
                        str(ICI / 'EVO-CarPlay.spec')], check=True)


if __name__ == '__main__':
    dessiner()
    if sys.argv[1:] != ['icone']:
        fabriquer()
