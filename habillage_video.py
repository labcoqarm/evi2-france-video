"""Habillage de la vidéo EVI2 exportée par france_evi2_video.js (étape 2 sur 2).

Assemble les vidéos des 6 territoires dans une image carrée de 1080 x 1080 px, puis ajoute noms, date, frise, légende, échelles, flèches du nord et sources.
Usage : python habillage_video.py DOSSIER_DES_MP4 france_evi2_dates.csv (sans argument, cherche GEE_exports à côté du script).
--cps règle le nombre de composites affichés par seconde (4 : une année dure environ 5,7 s).
"""
import argparse
import csv
import glob
import os
import re
import datetime as dt
import sys

import imageio.v2 as imageio
import numpy as np
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

# Mise en page (tailles natives et m/px doivent correspondre à ZONES dans france_evi2_video.js)
W, H = 1080, 1080 # carré : lisible sur téléphone comme sur ordinateur
M = 16


def _cell(x0, y0, native_wh, scale):
    w, h = round(native_wh[0] * scale), round(native_wh[1] * scale)
    return (x0, y0, x0 + w, y0 + h), scale


# Vignettes GEE (taille native) redimensionnées dans leur cellule
_NATIVE = {'FRA': (1074, 1008), 'GUF': (364, 558), 'GLP': (364, 272), 'MTQ': (364, 272), 'REU': (364, 272), 'MYT': (364, 272)}
_MPP = {'FRA': 1173.0, 'GLP': 388.0, 'GUF': 1044.0, 'MTQ': 279.0, 'REU': 300.0, 'MYT': 210.0}
_LAY = {
    # métropole + Guyane à la même hauteur (603 px), occupant toute la largeur
    'FRA': _cell(M, 160, _NATIVE['FRA'], 603 / 1008),
    'GUF': _cell(670, 160, _NATIVE['GUF'], 603 / 558),
    'GLP': _cell(M, 775, _NATIVE['GLP'], 254 / 364),
    'MTQ': _cell(280, 775, _NATIVE['MTQ'], 254 / 364),
    'REU': _cell(544, 775, _NATIVE['REU'], 254 / 364),
    'MYT': _cell(808, 775, _NATIVE['MYT'], 254 / 364),
}
_NOMS = {'FRA': 'France métropolitaine', 'GLP': 'Guadeloupe', 'GUF': 'Guyane', 'MTQ': 'Martinique', 'REU': 'La Réunion', 'MYT': 'Mayotte'}
PANELS = {k: (_NOMS[k], c, _MPP[k] / sc) for k, (c, sc) in _LAY.items()} # nom, cellule, m/px affiché

PALETTE = ['f5ebad', 'e1cd73', 'c3b73b', '98a512', '6a9508', '39831c', '116d2a', '10542c', '193b23']
EVI2_MIN, EVI2_MAX = 0.0, 0.7
COL = dict(bg='#12161b', border='#3a424c', text='#f2f4f5', muted='#9aa5b1', faint='#5f6a75', accent='#98a512', nodata='#5b636d', snow='#dde8f2')

SOURCES = 'Sources : NASA LP DAAC (MODIS MOD13Q1 v6.1), US Dept. of State (LSIB 2017), JRC (Global Surface Water). Réalisation : A. Lecoq, 2026'

MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']


def font(size, bold=False):
    """Police Arial trouvée par matplotlib ; le script s'arrête si elle est absente."""
    chemin = font_manager.findfont(font_manager.FontProperties(family='Arial', weight='bold' if bold else 'regular'), fallback_to_default=False)
    return ImageFont.truetype(chemin, size)


def hex2rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ramp(n):
    """Interpolation linéaire de la palette sur n pixels."""
    stops = np.array([hex2rgb(c) for c in PALETTE], float)
    x = np.linspace(0, 1, len(stops))
    t = np.linspace(0, 1, n)
    return np.stack([np.interp(t, x, stops[:, k]) for k in range(3)], 1).astype(np.uint8)


def nice_length_km(mpp, max_px):
    for km in [500, 300, 200, 100, 50, 30, 20, 10, 5, 2, 1]:
        if km * 1000 / mpp <= max_px:
            return km
    return 1


def date_label(d0):
    """Mois du milieu du composite de 16 jours, puis l'année."""
    mid = d0 + dt.timedelta(days=7)
    return f'{MOIS[mid.month - 1].capitalize()} {mid.year}'


def wrap(d, text, f, width):
    lines, line = [], ''
    for w in text.split(' '): # ne coupe pas aux espaces insécables
        if d.textlength(f'{line} {w}'.strip(), font=f) > width:
            lines.append(line)
            line = w
        else:
            line = f'{line} {w}'.strip()
    return lines + [line]


def place_scale_bar(key, cell, mpp, land):
    """Choisit coin et longueur de la barre pour qu'elle ne touche aucune terre."""
    x0, y0, x1, y1 = cell
    kms = [k for k in [500, 300, 200, 100, 50, 30, 20, 10, 5, 2, 1] if k * 1000 / mpp <= max(0.3 * (x1 - x0), 80)]
    best = None
    for km in kms:
        Lb = km * 1000 / mpp
        coins = [(x1 - 12 - Lb, y1 - 18), (x0 + 12, y1 - 18)] # bas droite, bas gauche
        if key != 'FRA': # haut droite (pas sous la flèche du nord)
            coins.append((x1 - 12 - Lb, y0 + 34))
        for bx, by in coins:
            box = land[int(by - 26):int(by + 10), int(bx - 6):int(bx + Lb + 6)]
            n = int(box.sum())
            if best is None or n < best[0]:
                best = (n, bx, by, km, Lb)
            if n == 0:
                return bx, by, km, Lb
    return best[1:]


def draw_north(d, key, cell, land, bar_box):
    x0, y0, x1, y1 = cell
    sz = 44 if key == 'FRA' else 36 if key == 'GUF' else 28 # hauteur de la pointe
    half, lab = sz * 0.32, max(14, int(sz * 0.45))
    w, h = 2 * half, sz + lab + 4
    coins = [(x1 - 12 - w, y0 + 10), (x1 - 12 - w, y1 - 10 - h), (x0 + 12, y1 - 10 - h)]
    best = None
    for bx, by in coins: # bx, by = coin haut gauche de la boîte de la flèche
        box = (bx - 4, by - 2, bx + w + 4, by + h + 2)
        n = int(land[int(box[1]):int(box[3]), int(box[0]):int(box[2])].sum())
        if bar_box and not (box[2] < bar_box[0] or box[0] > bar_box[2] or box[3] < bar_box[1] or box[1] > bar_box[3]):
            n += 10 ** 6 # jamais sur la barre d'échelle
        if best is None or n < best[0]:
            best = (n, bx, by)
        if n == 0:
            break
    _, bx, by = best
    cx, top = bx + half, by + lab + 4
    d.polygon([(cx, top), (cx - half, top + sz), (cx, top + sz * 0.77)], fill=COL['text'])
    d.polygon([(cx, top), (cx + half, top + sz), (cx, top + sz * 0.77)], fill=COL['faint'])
    f = font(lab, True)
    d.text((cx - d.textlength('N', font=f) / 2, by - 2), 'N', font=f, fill=COL['text'])


def static_overlay(sources, land, scale_bars=True, north=True):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    bar_boxes = {}
    # Cadres, noms, barres d'échelle
    for key, (name, (x0, y0, x1, y1), mpp) in PANELS.items():
        d.rectangle([x0, y0, x1, y1], outline=COL['border'], width=1)
        f = font(22 if key == 'FRA' else 19, True)
        tw = d.textlength(name, font=f)
        d.rounded_rectangle([x0 + 6, y0 + 6, x0 + 18 + tw, y0 + 36], 5, fill=(18, 22, 27, 210))
        d.text((x0 + 12, y0 + 9), name, font=f, fill=COL['text'])
        if not scale_bars:
            continue
        bx, by, km, Lb = place_scale_bar(key, (x0, y0, x1, y1), mpp, land)
        bar_boxes[key] = (bx - 6, by - 26, bx + Lb + 6, by + 10)
        d.rectangle([bx, by, bx + Lb / 2, by + 6], fill=COL['text'])
        d.rectangle([bx + Lb / 2, by, bx + Lb, by + 6], fill=COL['faint'])
        f = font(18)
        lab = f'{km} km'
        d.text((bx + Lb - d.textlength(lab, font=f), by - 23), lab, font=f, fill=COL['text'])

    # Légende en bandeau, sous les cartouches
    ly = 985
    d.text((M, ly - 4), 'EVI2', font=font(26, True), fill=COL['text'])
    lx, bw, bh = 96, 380, 18
    im.paste(Image.fromarray(np.repeat(ramp(bw)[None], bh, 0)), (lx, ly))
    f = font(18)
    for v in np.arange(EVI2_MIN, EVI2_MAX + 1e-9, 0.1):
        x = lx + (v - EVI2_MIN) / (EVI2_MAX - EVI2_MIN) * (bw - 1)
        d.line([x, ly + bh, x, ly + bh + 5], fill=COL['muted'])
        lab = f'{v:.1f}'.replace('.', ',')
        d.text((x - d.textlength(lab, font=f) / 2, ly + bh + 6), lab, font=f, fill=COL['muted'])
    sx = lx + bw + 44
    for c, t in [(COL['snow'], 'Neige'), (COL['nodata'], 'Pas de donnée (nuages)')]:
        d.rectangle([sx, ly, sx + 20, ly + 18], fill=c)
        d.text((sx + 30, ly - 3), t, font=font(20), fill=COL['text'])
        sx += 30 + d.textlength(t, font=font(20)) + 36

    # Flèche du nord dans chaque case, dans un coin sans terre ni barre d'échelle
    if north:
        for key, (_, cell, _) in PANELS.items():
            draw_north(d, key, cell, land, bar_boxes.get(key))

    # Sources et réalisation sur une seule ligne (police réduite si besoin)
    if sources:
        size = 16
        while size > 10 and d.textlength(sources, font=font(size)) > W - 2 * M:
            size -= 1
        d.text((M, H - 12 - size), sources, font=font(size), fill=COL['muted'])
    return im


class Timeline:
    """Date + frise annuelle en en-tête, redessinées à chaque image."""

    def __init__(self, dates):
        self.t0 = dt.date(dates[0].year, 1, 1)
        self.t1 = dt.date(dates[-1].year + 1, 1, 1)
        self.x0, self.x1, self.y = M + 8, W - M - 8, 112
        self.fbig, self.ftick = font(62, True), font(18)
        self.base = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.base)
        d.line([self.x0, self.y, self.x1, self.y], fill=COL['border'], width=5)
        for yr in range(self.t0.year, self.t1.year + 1):
            x = self.xof(dt.date(yr, 1, 1))
            major = yr % 5 == 0
            d.line([x, self.y + 7, x, self.y + (16 if major else 11)], fill=COL['faint'])
            if major and yr < self.t1.year:
                d.text((x - d.textlength(str(yr), font=self.ftick) / 2, self.y + 18), str(yr), font=self.ftick, fill=COL['muted'])
        self._cache = {}

    def xof(self, date):
        f = (date - self.t0).days / (self.t1 - self.t0).days
        return self.x0 + f * (self.x1 - self.x0)

    def text_layer(self, d0):
        if d0 not in self._cache:
            im = Image.new('RGBA', (W - 2 * M, 80), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((0, 0), date_label(d0), font=self.fbig, fill=COL['text'])
            self._cache = {d0: im}
        return self._cache[d0]

    def draw(self, frame, d0, cursor_date):
        frame.alpha_composite(self.base)
        frame.alpha_composite(self.text_layer(d0), (M + 6, 16))
        d = ImageDraw.Draw(frame)
        x = self.xof(cursor_date)
        d.line([self.x0, self.y, x, self.y], fill=COL['accent'], width=5)
        d.ellipse([x - 9, self.y - 9, x + 9, self.y + 9], fill=COL['text'], outline=COL['bg'], width=2)


def read_dates(path):
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    key = 'date' if 'date' in rows[0] else list(rows[0])[0]
    return [dt.date.fromisoformat(r[key][:10]) for r in rows]


ZONE_RE = re.compile(r'_(FRA|GLP|GUF|MTQ|REU|MYT)_\d{4}', re.I)


def list_inputs(sources):
    """Dossiers, motifs (*.mp4, utile sous Windows) ou fichiers, regroupés en {zone: [mp4 triés]}."""
    files = []
    for src in sources:
        if os.path.isdir(src): # cherche aussi dans les sous-dossiers (zip Drive)
            files += [os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs if f.lower().endswith('.mp4')]
        else:
            files += glob.glob(src) or [src]
    groups = {}
    for f in sorted(set(files), key=os.path.basename):
        m = ZONE_RE.search(os.path.basename(f))
        if m:
            groups.setdefault(m.group(1).upper(), []).append(f)
    return groups


def zone_frames(files, size):
    w, h = size
    for f in files:
        # lecteur ffmpeg imposé : sans lui, imageio peut choisir un autre format et lire du bruit
        for fr in imageio.get_reader(f, format='FFMPEG'):
            fr = np.asarray(fr)[..., :3]
            if fr.shape[:2] != (h, w):
                fr = np.asarray(Image.fromarray(fr).resize((w, h), Image.LANCZOS))
            yield fr


def canvas_frames(groups):
    """Colle à chaque pas une image de chaque territoire dans sa cellule."""
    its = {k: zone_frames(groups[k], (c[2] - c[0], c[3] - c[1])) for k, (_, c, _) in PANELS.items() if k in groups}
    bg = np.array(hex2rgb(COL['bg']), np.uint8)
    while True:
        canvas = np.empty((H, W, 3), np.uint8)
        canvas[:] = bg
        for k, (_, c, _) in PANELS.items():
            if k not in its: # territoire pas encore exporté : cartouche vide
                continue
            fr = next(its[k], None)
            if fr is None:
                return
            canvas[c[1]:c[3], c[0]:c[2]] = fr
        yield canvas.astype(np.float32)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cartes', nargs='*', help="dossier des MP4 puis CSV des dates (défaut : GEE_exports et france_evi2_dates.csv à côté du script, pratique avec le bouton Run)")
    p.add_argument('-o', '--sortie', default='france_evi2_final.mp4')
    p.add_argument('--cps', type=float, default=4, help='composites par seconde (défaut 4)')
    p.add_argument('--fps', type=int, default=24, help='images par seconde de la vidéo finale')
    p.add_argument('--fondu', type=float, default=0.5, help='part de chaque composite en fondu (0-1)')
    p.add_argument('--pause-debut', type=float, default=1.5, help='secondes')
    p.add_argument('--pause-fin', type=float, default=3.0, help='secondes')
    p.add_argument('--sources', default=SOURCES, help="ligne de sources ('' pour aucune)")
    p.add_argument('--sans-echelle', action='store_true', help='masquer les barres d\'échelle')
    p.add_argument('--sans-nord', action='store_true', help='masquer la flèche du nord')
    p.add_argument('--max', type=int, default=0, help='ne traiter que N composites (test)')
    a = p.parse_args()

    if not a.cartes: # bouton Run de Spyder : pas d'arguments
        ici = os.path.dirname(os.path.abspath(__file__))
        csv_def = os.path.join(ici, 'france_evi2_dates.csv')
        if not os.path.exists(csv_def):
            trouves = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(ici, 'GEE_exports')) for f in fs if f.lower() == 'france_evi2_dates.csv']
            csv_def = trouves[0] if trouves else csv_def
        a.cartes = [os.path.join(ici, 'GEE_exports'), csv_def]
        a.sortie = os.path.join(ici, os.path.basename(a.sortie))
        print('Entrées par défaut :', *a.cartes, sep='\n  ')
    *sources, csv_path = a.cartes
    if not sources or not csv_path.lower().endswith('.csv'):
        p.error('donner le dossier des MP4 (ou les MP4) puis le CSV des dates en dernier')
    groups = list_inputs(sources)
    if not groups:
        p.error('aucune vidéo france_evi2_<ZONE>_<ANNEE>.mp4 trouvée')
    for k in PANELS:
        print(f'{k} : {len(groups.get(k, []))} fichier(s)' + ('' if k in groups else ' (cartouche vide)'))
    print('La vidéo s\'arrête à la fin du territoire le plus court.')
    dates = read_dates(csv_path)
    frames_in = canvas_frames(groups)
    n = len(dates) if not a.max else min(a.max, len(dates))

    per = max(1, round(a.fps / a.cps)) # images de sortie par composite
    fade = int(round(per * a.fondu))
    cur = next(frames_in)
    land = np.abs(cur - np.array(hex2rgb(COL['bg']), np.float32)).max(axis=2) > 12
    overlay = static_overlay(a.sources, land, not a.sans_echelle, not a.sans_nord)
    tl = Timeline(dates)
    span = [(dates[min(i + 1, len(dates) - 1)] - dates[i]) for i in range(len(dates))]

    writer = imageio.get_writer(a.sortie, format='FFMPEG', fps=a.fps, codec='libx264', quality=None, macro_block_size=8, pixelformat='yuv420p', ffmpeg_params=['-crf', '18', '-preset', 'veryfast', '-movflags', '+faststart'])

    def emit(rgb, i, frac):
        img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert('RGBA')
        img.alpha_composite(overlay)
        tl.draw(img, dates[i], dates[i] + frac * span[i])
        writer.append_data(np.asarray(img.convert('RGB')))

    for _ in range(int(a.pause_debut * a.fps)):
        emit(cur, 0, 0.0)
    for i in range(n):
        nxt = next(frames_in, None) if i + 1 < n else None
        if nxt is None and i + 1 < n:
            print(f'Attention : la vidéo contient moins d\'images que le CSV ({i + 1}).', file=sys.stderr)
            n = i + 1
        for k in range(per):
            frac = k / per
            if nxt is not None and k >= per - fade:
                w = (k - (per - fade) + 1) / (fade + 1)
                w = w * w * (3 - 2 * w) # smoothstep
                emit(cur * (1 - w) + nxt * w, i, frac)
            else:
                emit(cur, i, frac)
        if nxt is None:
            break
        cur = nxt
        if i % 50 == 0:
            print(f'{i}/{n}  {dates[i]}', flush=True)
    for _ in range(int(a.pause_fin * a.fps)):
        emit(cur, n - 1, 0.0)
    writer.close()
    dur = (a.pause_debut + n / a.cps + a.pause_fin)
    print(f'OK : {a.sortie}  ({n} composites, ~{dur / 60:.1f} min)')


if __name__ == '__main__':
    main()