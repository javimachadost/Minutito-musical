"""Estilo visual "pizarra del profe": tiza sobre pizarra verde, trazos a mano que se dibujan solos.

Elementos según el tema (campo "visual" de cada escena de acorde):
  "teclado"    — teclado dibujado en tiza
  "pentagrama" — el acorde escrito en el pentagrama
  "guitarra"   — mapa del mástil (trastes 0–12) con las notas del acorde
"""
import os, math
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

from .theory import Chord, LETTERS, NATURAL, ES, ACC_SYM, parse_note, has_octave, AFINACIONES, ESCRITURA, instrumento_de, escrito

W, H = 1080, 1920
FD = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts")

# --- paleta de tizas ---
TIZA = (238, 236, 226); AMARILLA = (247, 214, 102); ROJA = (242, 118, 118); VERDE = (140, 222, 160)
CELESTE = (132, 196, 245); GRIS = (170, 182, 176)
DIFF_COLORS = {"rojo": ROJA, "verde": VERDE, None: CELESTE}

MARCA = os.environ.get("REEL_MARCA", "Minutito Musical")
HOOK_Y0 = 360      # marca del gancho: debajo de la cabecera de Instagram y dentro del recorte 3:4
HOOK_CAP_Y = 1360  # subtítulo del gancho: por encima del contador de vistas de la grilla
USUARIO = os.environ.get("REEL_USUARIO", "@minutitomusical")
TITLE, HAND, HANDR, SYMF, MUS = "CabinSketch-Bold.ttf", "Kalam-Bold.ttf", "Kalam-Regular.ttf", "DejaVuSans.ttf", "NotoMusic-Regular.ttf"

@lru_cache(maxsize=None)
def F(name, size): return ImageFont.truetype(os.path.join(FD, name), int(size))

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

# ---------------- pizarra de fondo ----------------
@lru_cache(maxsize=1)
def board():
    rng = np.random.default_rng(7)
    def lowfreq(scale, amp):
        n = rng.normal(0, 1, (H // scale + 2, W // scale + 2)).astype(np.float32)
        im = Image.fromarray(((n * 40) + 128).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(scale / 2))
        return (np.asarray(im, np.float32) - 128) / 40 * amp
    base = np.array([33, 47, 41], np.float32)
    v = lowfreq(90, 5) + lowfreq(25, 2.5) + rng.normal(0, 2.2, (H, W)).astype(np.float32)
    img = base[None, None, :] + v[:, :, None]
    # borrones de borrador: manchas claras alargadas
    smear = Image.new("L", (W, H), 0); sd = ImageDraw.Draw(smear)
    for _ in range(9):
        x, y = rng.uniform(-100, W), rng.uniform(150, H - 150); w, h = rng.uniform(300, 700), rng.uniform(60, 140)
        sd.ellipse((x, y, x + w, y + h), fill=int(rng.uniform(10, 22)))
    smear = np.asarray(smear.filter(ImageFilter.GaussianBlur(40)), np.float32)
    img += smear[:, :, None] * 0.55
    # viñeta
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2)
    img *= (1 - 0.35 * np.clip(r - 0.35, 0, 1))[:, :, None]
    im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
    # marco de madera arriba y repisa abajo
    d = ImageDraw.Draw(im)
    for y0, y1 in ((0, 22), (H - 46, H)):
        d.rectangle((0, y0, W, y1), fill=(122, 84, 52))
        for i in range(y0, y1, 3):
            c = int(rng.uniform(-14, 14)); d.line((0, i, W, i), fill=(122 + c, 84 + c // 2, 52 + c // 3))
    d.rectangle((0, H - 46, W, H - 42), fill=(92, 62, 38))
    # tizas y borrador sobre la repisa
    for x, col, wd in ((120, TIZA, 70), (205, AMARILLA, 55), (275, ROJA, 48)):
        d.rounded_rectangle((x, H - 62, x + wd, H - 48), radius=6, fill=col)
    d.rounded_rectangle((W - 260, H - 78, W - 110, H - 48), radius=6, fill=(70, 70, 78))
    d.rectangle((W - 260, H - 58, W - 110, H - 48), fill=(196, 190, 176))
    return im.convert("RGBA")

@lru_cache(maxsize=1)
def grain():
    """Máscara de grano: la tiza no cubre del todo."""
    rng = np.random.default_rng(3)
    g = rng.uniform(0.84, 1.0, (H, W)).astype(np.float32)
    holes = rng.random((H, W)) < 0.025; g[holes] *= 0.6
    im = Image.fromarray((g * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    return im

# ---------------- trazos a mano ----------------
WOBBLE_K = 1.0  # cuánto tiemblan los trazos a mano (la lectura lo baja: tiene que leerse limpio)

def _wobble(pts, seed, amp=1.6):
    rng = np.random.default_rng(seed); out = []; amp *= WOBBLE_K
    for i, (x, y) in enumerate(pts):
        out.append((x + rng.normal(0, amp), y + rng.normal(0, amp)))
    return out

def _line_pts(p0, p1, step=22):
    n = max(2, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / step))
    return [(p0[0] + (p1[0] - p0[0]) * t / n, p0[1] + (p1[1] - p0[1]) * t / n) for t in range(n + 1)]

def _partial(pts, prog):
    if prog >= 1: return pts
    if prog <= 0: return pts[:1]
    L = [0.0]
    for a, b in zip(pts, pts[1:]): L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    target = L[-1] * prog; out = [pts[0]]
    for i in range(1, len(pts)):
        if L[i] <= target: out.append(pts[i])
        else:
            a, b = pts[i - 1], pts[i]; t = (target - L[i - 1]) / max(1e-6, L[i] - L[i - 1])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)); break
    return out

def stroke(d, pts, col, w=5, seed=0, prog=1.0, alpha=255):
    if prog <= 0 or alpha <= 0: return
    c = col + (int(alpha),)
    p = _partial(_wobble(pts, seed), prog)
    if len(p) > 1:
        d.line(p, fill=c, width=w, joint="curve")
        p2 = _partial(_wobble(pts, seed + 99, 1.0), prog)
        d.line([(x + 1.2, y + 0.8) for x, y in p2], fill=col + (int(alpha * 0.45),), width=max(1, w // 2))

def line(d, p0, p1, col, w=5, seed=0, prog=1.0, alpha=255):
    stroke(d, _line_pts(p0, p1), col, w, seed, prog, alpha)

def circle(d, cx, cy, rx, ry, col, w=5, seed=0, prog=1.0, alpha=255):
    rng = np.random.default_rng(seed); a0 = rng.uniform(0, 2 * math.pi); n = 48
    pts = [(cx + rx * (1 + 0.04 * math.sin(3 * t)) * math.cos(a0 + t), cy + ry * (1 + 0.05 * math.cos(2 * t)) * math.sin(a0 + t))
           for t in np.linspace(0, 2 * math.pi * 1.12, n)]
    stroke(d, pts, col, w, seed, prog, alpha)

def arrow(d, p0, p1, col, w=5, seed=0, prog=1.0, alpha=255):
    line(d, p0, p1, col, w, seed, min(1, prog / 0.8), alpha)
    if prog > 0.8:
        k = (prog - 0.8) / 0.2; ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        for s in (-1, 1):
            a = ang + math.pi - s * 0.5
            line(d, p1, (p1[0] + 26 * math.cos(a), p1[1] + 26 * math.sin(a)), col, w, seed + s, k, alpha)

def underline(d, x0, x1, y, col, w=6, seed=0, prog=1.0, alpha=255):
    pts = [(x0 + (x1 - x0) * t, y + 4 * math.sin(t * 7 + seed)) for t in np.linspace(0, 1, 14)]
    stroke(d, pts, col, w, seed, prog, alpha)

def hatch(layer, box, col, alpha=255, spacing=8, seed=0, solid=0.25):
    x0, y0, x1, y1 = [int(v) for v in box]; w, h = max(1, x1 - x0), max(1, y1 - y0)
    m = _hatch_mask(w, h, spacing, seed, solid)
    if alpha < 255: m = m.point(lambda p: int(p * alpha / 255))
    patch = Image.new("RGBA", (w, h), col + (0,)); patch.putalpha(m)
    layer.alpha_composite(patch, (x0, y0))

@lru_cache(maxsize=256)
def _hatch_mask(w, h, spacing, seed, solid):
    m = Image.new("L", (w, h), int(255 * solid)); d = ImageDraw.Draw(m); rng = np.random.default_rng(seed)
    for t in range(-h, w + h, spacing):
        j = rng.normal(0, 1.2)
        d.line((t + j, h, t + h * 0.9 + j, 0), fill=255, width=3)
    return m

# ---------------- texto en tiza ----------------
SPECIAL = {c: SYMF for c in "♭♯♮♪♩→←○●✓✗"}
SPECIAL.update({c: MUS for c in "𝄫𝄪𝄞"})
def _parts(s, font):
    out, buf = [], ""
    for ch in s:
        if ch in SPECIAL and font.path.endswith(SPECIAL[ch]) is False:
            if buf: out.append((buf, font)); buf = ""
            out.append((ch, F(SPECIAL[ch], font.size * 0.95)))
        else: buf += ch
    if buf: out.append((buf, font))
    return out

_meas = ImageDraw.Draw(Image.new("L", (1, 1)))
def tlen(s, font): return sum(_meas.textlength(t, font=f) for t, f in _parts(s, font))

@lru_cache(maxsize=512)
def _text_img(s, fname, size, col):
    font = F(fname, size); w = int(tlen(s, font)) + 20; h = int(size * 1.5)
    try: h = max(h, int(font.getbbox(s)[3] + size * 0.12) + 10)  # glifos que bajan más (el ♮ de la fuente musical)
    except Exception: pass
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = 10
    sw = max(1, int(size / 40))  # trazo un poco más grueso
    for t, f in _parts(s, font):
        d.text((x, int(size * 0.12)), t, font=f, fill=col + (255,), stroke_width=sw, stroke_fill=col + (255,)); x += d.textlength(t, font=f)
    sh = Image.new("RGBA", im.size, (12, 20, 16, 0)); sh.putalpha(im.getchannel("A").point(lambda p: int(p * 0.55)))
    sh = sh.filter(ImageFilter.GaussianBlur(max(2, size / 22)))
    out = Image.new("RGBA", im.size, (0, 0, 0, 0)); out.alpha_composite(sh, (0, 0)); out.alpha_composite(sh, (2, 3)); out.alpha_composite(im)
    return out

def write(layer, s, fname, size, col, x, y, prog=1.0, anchor="c", alpha=255):
    """Escribe texto con efecto de "escritura" de izquierda a derecha. anchor: c (centro) | l (izquierda)."""
    if not s or prog <= 0 or alpha <= 0: return
    im = _text_img(s, fname, int(size), col)
    w = max(1, int(im.width * min(1, prog)))
    part = im.crop((0, 0, w, im.height))
    if alpha < 255:
        part = part.copy(); part.putalpha(part.getchannel("A").point(lambda p: int(p * alpha / 255)))
    x0 = x - im.width / 2 if anchor == "c" else x - 10
    layer.alpha_composite(part, (int(x0), int(y - im.height / 2)))

@lru_cache(maxsize=64)
def acc_extent(sym, size):
    """Cuánta tinta tiene una alteración por encima y por debajo de su punto de anclaje (en píxeles)."""
    if sym == "♮": return (size * 0.62 * 0.62, size * 0.62 * 0.62)
    im = _text_img(sym, MUS, int(size), TIZA)
    bb = im.getchannel("A").getbbox()
    if not bb: return (0, 0)
    ay = _ancla_acc(im, sym, bb)
    return (ay - bb[1], bb[3] - ay)

def _ancla_acc(im, sym, bb):
    l, tp, r, bt = bb; ink_h = bt - tp
    if sym in ("♭", "𝄫"):
        # la panza: las filas donde la tinta es más ancha que el palito (el doble o más); su centro es la línea
        a = np.asarray(im.getchannel("A"))[tp:bt, l:r] > 128
        ancho = a.sum(axis=1)
        palito = np.median(ancho[ancho > 0][: max(1, int(len(ancho) * 0.3))])
        filas = np.where(ancho >= 2 * palito)[0]
        if len(filas): return tp + (filas[0] + filas[-1]) / 2
        return bt - 0.25 * ink_h
    a = np.asarray(im.getchannel("A"), dtype=np.float32)[tp:bt, l:r]  # ♯ y ♮: el centro de la tinta
    filas = a.sum(axis=1)
    return tp + (np.arange(len(filas)) * filas).sum() / max(1.0, filas.sum())

def _becuadro(layer, size, col, x, y, alpha=255):
    """El ♮ dibujado a mano (en la fuente queda corrido hacia abajo): dos palitos y dos barras inclinadas."""
    d = ImageDraw.Draw(layer); h = size * 0.62; w = size * 0.2; lw = max(3, int(size / 13)); c = col + (int(alpha),)
    d.line((x - w / 2, y - h * 0.62, x - w / 2, y + h * 0.28), fill=c, width=lw)   # palito izquierdo (arriba)
    d.line((x + w / 2, y - h * 0.28, x + w / 2, y + h * 0.62), fill=c, width=lw)   # palito derecho (abajo)
    for dy in (-0.16, 0.16):                                                       # barras, subiendo a la derecha
        d.line((x - w / 2, y + h * dy + h * 0.07, x + w / 2, y + h * dy - h * 0.07), fill=c, width=lw + 2)

def write_acc(layer, sym, size, col, x, y, alpha=255):
    """Dibuja una alteración alineada con su nota: el centro del ♯/♮, o la panza del ♭/𝄫, queda a la altura y."""
    if sym == "♮": return _becuadro(layer, size, col, x, y, alpha)
    im = _text_img(sym, MUS, int(size), col)
    bb = im.getchannel("A").getbbox()
    if not bb: return
    l, tp, r, bt = bb
    ancla_y = _ancla_acc(im, sym, bb)
    if alpha < 255:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda p: int(p * alpha / 255)))
    layer.alpha_composite(im, (int(x - (l + r) / 2), int(y - ancla_y)))

def fit(s, fname, size, maxw):
    while size > 30 and tlen(s, F(fname, size)) > maxw: size -= 4
    return size

def wrap(s, font, maxw):
    out = []
    for para in s.split("\n"):
        line_ = ""
        for w_ in para.split():
            t = (line_ + " " + w_).strip()
            if tlen(t, font) <= maxw: line_ = t
            else: out.append(line_); line_ = w_
        out.append(line_)
    return out

# ---------------- elementos musicales ----------------
def is_white(m): return m % 12 in (0, 2, 4, 5, 7, 9, 11)
PC_NAME = {0: "Do", 1: "Do♯", 2: "Re", 3: "Mi♭", 4: "Mi", 5: "Fa", 6: "Fa♯", 7: "Sol", 8: "La♭", 9: "La", 10: "Si♭", 11: "Si"}

def teclado_completo(layer, d, box, a, zoom, t_scene, seed=91):
    """Las 88 teclas del piano (La0–Do8) en una tira chica: se ve en qué parte del piano está lo que se explica.
    Las notas encendidas en amarillo y un recuadro sobre la zona que muestra el teclado grande."""
    lo, hi = 21, 108; x0, y0, x1, y1 = box
    whites = [m for m in range(lo, hi + 1) if is_white(m)]; wk = (x1 - x0) / len(whites); kh = y1 - y0
    p = ease((t_scene - 0.3) / 0.6); al_ = int(255 * p)
    d.rectangle((x0, y0, x1, y1), outline=TIZA + (al_,), width=2)
    for i in range(1, len(whites)):
        d.line((x0 + i * wk, y0, x0 + i * wk, y1), fill=GRIS + (int(al_ * 0.8),), width=1)
    for m in range(lo, hi + 1):
        if is_white(m) and a.get(m, 0) > 0.02:
            i = whites.index(m); d.rectangle((x0 + i * wk + 1, y0 + kh * 0.6, x0 + (i + 1) * wk - 1, y1 - 1), fill=AMARILLA + (int(255 * a[m]),))
    for m in range(lo, hi + 1):
        if is_white(m): continue
        i = whites.index(m - 1); cx = x0 + (i + 1) * wk; bw = wk * 0.6
        col = AMARILLA if a.get(m, 0) > 0.02 else TIZA
        d.rectangle((cx - bw / 2, y0, cx + bw / 2, y0 + kh * 0.58), fill=col + (al_,))
    for m in (24, 36, 48, 60, 72, 84, 96, 108):  # los Do, para orientarse (C4 = Do central)
        i = whites.index(m); write(layer, f"C{m // 12 - 1}", HAND, 22, GRIS, x0 + (i + 0.5) * wk, y1 + 16, alpha=al_)
    zl, zh = zoom
    if zl in whites or zl - 1 in whites:
        i0 = whites.index(zl if is_white(zl) else zl - 1); i1 = whites.index(zh if is_white(zh) else zh + 1)
        d.rounded_rectangle((x0 + i0 * wk - 3, y0 - 6, x0 + (i1 + 1) * wk + 3, y1 + 6), radius=6, outline=AMARILLA + (al_,), width=3)

def keyboard(layer, d, rng, box, a, diff, dcol, names, t_scene, seed=11, azules=()):
    lo, hi = rng; x0, y0, x1, y1 = box
    whites = [m for m in range(lo, hi + 1) if is_white(m)]; wk = (x1 - x0) / len(whites); kh = y1 - y0
    draw_p = ease(t_scene / 0.6)  # el teclado se dibuja al entrar en la escena
    line(d, (x0, y0), (x1, y0), TIZA, 7, seed, draw_p); line(d, (x0, y1), (x1, y1), TIZA, 7, seed + 1, draw_p)
    for i in range(len(whites) + 1):
        line(d, (x0 + i * wk, y0), (x0 + i * wk, y1), TIZA, 5, seed + 10 + i, ease((t_scene - 0.02 * i) / 0.4))
    for m in range(lo, hi + 1):  # teclas blancas resaltadas
        if is_white(m) and a.get(m, 0) > 0.02:
            i = whites.index(m); col = dcol if m in diff else (CELESTE if m in azules else AMARILLA)
            hatch(layer, (x0 + i * wk + 7, y0 + kh * 0.64, x0 + (i + 1) * wk - 7, y1 - 7), col, int(255 * a[m]), 8, m, 0.7)
    for m in range(lo, hi + 1):  # teclas negras
        if is_white(m) or m - 1 < lo or m + 1 > hi + 1: continue
        i = whites.index(m - 1); cx = x0 + (i + 1) * wk; bw = wk * 0.58
        box_ = (cx - bw / 2, y0 + 2, cx + bw / 2, y0 + kh * 0.6)
        al = a.get(m, 0)
        if draw_p > 0.3:
            hatch(layer, box_, TIZA, int(235 * ease((draw_p - 0.3) / 0.5)), 6, m, 0.82)
        if al > 0.02:
            hatch(layer, box_, dcol if m in diff else (CELESTE if m in azules else AMARILLA), int(255 * al), 5, m + 1, 1.0)
    # nombres de las notas debajo
    lab = F(HAND, max(32, min(46, wk * 0.56)))
    for m in range(lo, hi + 1):
        al = a.get(m, 0)
        if al < 0.02: continue
        if is_white(m): i = whites.index(m); cx = x0 + (i + 0.5) * wk; yy = y1 + 30
        else: i = whites.index(m - 1); cx = x0 + (i + 1) * wk; yy = y1 + 72
        col = dcol if m in diff else (CELESTE if m in azules else AMARILLA)
        write(layer, names.get(m) or PC_NAME[m % 12], HAND, lab.size, col, cx, yy, alpha=int(255 * al))
        if m in diff:
            circle(d, cx, yy + 4, 50, 34, dcol, 6, m, ease(al * 1.2 - 0.2))

# claves: nota de la 1ª línea (la de abajo), en pasos diatónicos (letra + 7 × octava)
BASE_CLAVE = {"sol": 2 + 7 * 4, "fa": 4 + 7 * 2, "do": 3 + 7 * 3}  # Mi4 · Sol2 · Fa3 (clave de do en 3ª línea)

# armadura en clave de sol: dónde va cada ♯ y cada ♭, en orden (Fa♯ Do♯ Sol♯… / Si♭ Mi♭ La♭…)
ARM_SOST = [("F", 5), ("C", 5), ("G", 5), ("D", 5), ("A", 4), ("E", 5), ("B", 4)]
ARM_BEM = [("B", 4), ("E", 5), ("A", 4), ("D", 5), ("G", 4), ("C", 5), ("F", 4)]

def _izq_clave(g, clave):
    """Cuánto ocupa la clave desde el borde del pentagrama (lo que viene después arranca ahí)."""
    if clave == "fa": return max(g * 3.6, 18 + _clef(int(g * 3.3), "𝄢").width + g * 0.7)
    if clave == "do": return max(g * 3.6, 18 + _clef(int(g * 4.0), "𝄡").width + g * 0.5)
    return g * 3.6

def ancho_armadura(g, clave, n):
    """Ancho de clave + armadura (para dibujar pentagramas justos, sin líneas largas vacías)."""
    return _izq_clave(g, clave) + (abs(n) * g * 0.85 + g * 0.8 if n else 0)

def staff(layer, d, box, notes, a, diff, dcol, t_scene, seed=21, melodico=False, clave="sol", fija=False, armadura=0, sonando=None,
          lugares_fijos=False, sig_nuevo=None, azules=(), barras=(), reserva_sig=0):
    """Pentagrama en clave de sol con el acorde en redondas. notes: lista de Note (letra, alteración, midi).
    melodico=True: las notas van una al lado de la otra (intervalos), no apiladas, para que no se tapen."""
    x0, y0, x1, y1 = box; g = min(42, (y1 - y0) / 8.2)
    bottom = y0 + (y1 - y0) / 2 + 2 * g  # línea de Mi4
    draw_p = ease(t_scene / 0.6)
    for i in range(5):
        y = bottom - i * g
        line(d, (x0, y), (x1, y), TIZA, 5, seed + i, ease((t_scene - 0.05 * i) / 0.5))
    if draw_p > 0.4:
        alfa = lambda im: (lambda c: (c.putalpha(im.getchannel("A").point(lambda p: int(p * ease((draw_p - 0.4) / 0.4)))), c)[1])(im.copy())
        if clave == "fa":    # los dos puntos rodean la 4ª línea (Fa3)
            clef = _clef(int(g * 3.3), "𝄢"); layer.alpha_composite(alfa(clef), (int(x0 + 18), int(bottom - 4 * g - g * 0.1)))
        elif clave == "do":  # el centro de la clave sobre la 3ª línea (Do4)
            clef = _clef(int(g * 4.0), "𝄡"); layer.alpha_composite(alfa(clef), (int(x0 + 18), int(bottom - 4 * g)))
        else:
            clef = _clef(int(g * 7.4)); layer.alpha_composite(alfa(clef), (int(x0 + 10), int(bottom + 1.7 * g - clef.height)))
    ref = BASE_CLAVE.get(clave, BASE_CLAVE["sol"])
    # armadura: las alteraciones fijas después de la clave (valen para toda la canción)
    sig = (ARM_SOST if armadura > 0 else ARM_BEM)[:abs(armadura)]
    sig_acc = {L: (1 if armadura > 0 else -1) for L, _ in sig}
    baja = {"fa": 2, "do": 1}.get(clave, 0)  # en clave de fa la armadura va dos octavas más abajo (mismo dibujo)
    izq = x0 + _izq_clave(g, clave)  # donde empieza el lugar para las notas (después de la clave)
    for i, (L, o) in enumerate(sig):
        ys = bottom - (LETTERS.index(L) + 7 * (o - baja) - ref) * g / 2
        # sig_nuevo = (índice, alfa): la alteración que se acaba de nombrar entra en celeste (acompaña el relato)
        nuevo = sig_nuevo is not None and i == sig_nuevo[0]
        al_s = ease((draw_p - 0.5) / 0.4) * (sig_nuevo[1] if nuevo else 1)
        write_acc(layer, ACC_SYM[sig_acc[L]], g * 2.0, CELESTE if nuevo else TIZA, izq + i * g * 0.85, ys, alpha=int(255 * al_s))
    # reserva_sig: lugar para una armadura más larga que la actual (la que se va armando de a una), así las notas
    # quedan siempre en la misma vertical aunque la armadura crezca
    n_sig = max(len(sig), reserva_sig)
    if n_sig: izq += n_sig * g * 0.85 + g * 0.8
    def lleva_signo(n): return n.acc != sig_acc.get(n.letter, 0)  # ♯/♭ que la armadura no dice, o ♮ que la anula
    if notes is None: return izq, bottom, g, sig_acc  # solo pentagrama, clave y armadura (para staff_compas)
    cx = ((x0 + x1) / 2 + 40) if not sig else (izq + x1) / 2; prev_step = None; shift = False  # sin armadura: igual que siempre
    # elegir la octava de escritura con menos líneas adicionales (el sonido no cambia, solo cómo se escribe)
    def rel_of(n, k): return LETTERS.index(n.letter) + 7 * ((n.midi - n.acc) // 12 - 1 + k) - ref
    def cost(k): return sum(max(0, -2 - rel_of(n, k)) + max(0, rel_of(n, k) - 10) for n in notes) + (0 if k == 0 else 0.5)
    # cada nota va en su lugar real: nunca se corre de octava para que entre mejor (congruencia con piano y guitarra)
    oct_shift = 0
    # melodía: en el orden en que se nombran (los ♯ de la armadura: Fa Do Sol…); acorde: de grave a agudo
    visibles = [n for n in (notes if melodico else sorted(notes, key=lambda n: n.midi)) if a.get(n.midi, 0) >= 0.02]
    # alteraciones en un acorde: todas en la misma columna vertical mientras haya lugar; solo se corre a la
    # izquierda la que chocaría de verdad con otra (se mide la tinta real de cada símbolo)
    def _step(n): return LETTERS.index(n.letter) + 7 * ((n.midi - n.acc) // 12 - 1 + oct_shift)
    col_acc = {}
    if not melodico:
        columnas = []
        for n in sorted([n for n in visibles if lleva_signo(n)], key=_step, reverse=True):
            yn = bottom - (_step(n) - ref) * g / 2
            arriba, abajo = acc_extent(ACC_SYM[n.acc] or "♮", g * 2.0)
            rango = (yn - arriba, yn + abajo)
            c = 0
            while c < len(columnas) and any(not (rango[1] - 2 < r0 or rango[0] + 2 > r1) for r0, r1 in columnas[c]): c += 1
            if c == len(columnas): columnas.append([])
            columnas[c].append(rango); col_acc[n.midi] = c
    for n in sorted(notes, key=lambda n: n.midi):
        al = a.get(n.midi, 0)
        if al < 0.02: continue
        octave = (n.midi - n.acc) // 12 - 1 + oct_shift
        step = LETTERS.index(n.letter) + 7 * octave
        rel = step - ref  # 0 = la primera línea (Mi4 en clave de sol)
        y = bottom - rel * g / 2
        if melodico and len(notes if lugares_fijos else visibles) > 1:  # una al lado de la otra; la que lleva alteración tiene lugar extra delante
            # lugares_fijos: cada nota ya tiene su lugar desde el principio (las que se van sumando no corren a las otras)
            fila = notes if lugares_fijos else visibles
            extra = [g * 1.0 if lleva_signo(v) else 0 for v in fila]
            esp = min(g * 4.6, (x1 - izq - g * 2.0 - sum(extra)) / (len(fila) - 1)); pos = fila.index(n); esp_l = esp
            ancho = esp * (len(fila) - 1) + sum(extra[1:])
            centro = max(cx, izq + g * 1.0 + ancho / 2) if not sig else cx  # nunca encima de la clave
            x = centro - ancho / 2 + esp * pos + sum(extra[1:pos + 1])
            ant = fila[pos - 1] if pos > 0 else None
            if n.midi in barras or (ant is not None and ant.letter == n.letter and ant.acc != 0 and n.acc == 0
                                    and not sig_acc.get(n.letter)):
                # barra de compás solo si hace falta: una nota alterada seguida de la misma nota natural (Re♭ → Re);
                # sin la barra, el ♭ valdría también para la segunda. (Do → Do♯ no la necesita: el ♯ es solo de la segunda)
                bx = x - esp * 0.5
                line(d, (bx, bottom), (bx, bottom - 4 * g), TIZA, 5, seed + 90 + pos, al)
        else:
            esp_l = None
            shift = (prev_step is not None and step - prev_step == 1 and not shift)
            x = cx + (g * 1.5 if shift else 0)
        prev_step = step
        # sonando: todas las notas quedan escritas en tiza y la que suena se pinta de color
        col = (dcol if n.midi in sonando else TIZA) if sonando is not None else (dcol if n.midi in diff else AMARILLA)
        if n.midi in azules: col = CELESTE
        # líneas adicionales: un pedacito por nota; con notas juntas se acortan para que no se unan en una línea seguida
        lw = max(g * 0.9, min(g * 1.1, esp_l * 0.42)) if esp_l else g * 1.1
        for ls in range(-2, rel - 1, -2) if rel <= -2 else []:  # abajo
            yy = bottom - ls * g / 2; line(d, (x - lw, yy), (x + lw, yy), TIZA, 5, seed + 50 + ls, al)
        for ls in range(10, rel + 1, 2) if rel >= 10 else []:  # arriba
            yy = bottom - ls * g / 2; line(d, (x - lw, yy), (x + lw, yy), TIZA, 5, seed + 60 + ls, al)
        circle(d, x, y, g * 0.72, g * 0.5, col, 8, n.midi, ease(al))
        if lleva_signo(n):  # lo que ya dice la armadura no se repite; si la nota la contradice, va su signo (♮ incluido)
            ax = x - (g * 1.35 if melodico else g * 1.9) - col_acc.get(n.midi, 0) * g * 1.5  # pegado a su nota
            write_acc(layer, ACC_SYM[n.acc] or "♮", g * 2.0, col, ax, y, alpha=int(255 * al))
        if n.midi in diff:
            write(layer, "←", SYMF, g * 1.3, col, x + g * 2.8, y, alpha=int(255 * al))

FIG_ANCHO = {"negra": 3.2, "blanca": 4.0, "redonda": 5.2}  # lugar de cada figura, en espacios del pentagrama

def staff_compas(layer, d, box, items, li, k, t_scene, clave="sol", armadura=0, compas="4/4", seed=121):
    """Un fragmento escrito como en una partitura: clave, armadura, cifra de compás, figuras con plica, barras de
    compás y doble barra final. Todos los compases miden lo mismo. Cada alteración vale hasta la barra y solo en su
    octava; la armadura, siempre. items: casillas con "note", "figura" (negra/blanca/redonda) y "barra" (empieza un
    compás nuevo). Todas las notas en tiza desde el principio; la que se nombra, en amarillo (o celeste si es "azul").
    Mientras se nombra la primera nota de un compás nuevo (o las que siguen en él), la barra que lo abre va en celeste."""
    from .theory import Note
    x0, y0, x1, y1 = box; g = min(42, (y1 - y0) / 8.2)
    num, den = compas.split("/")
    sig_acc = {L: (1 if armadura > 0 else -1) for L, _ in (ARM_SOST if armadura > 0 else ARM_BEM)[:abs(armadura)]}
    compases = [[]]
    for i, it in enumerate(items):
        if it.get("barra") and i > 0: compases.append([])
        compases[-1].append(i)
    xc = x0 + ancho_armadura(g, clave, armadura) + g * 0.2   # cifra de compás, pegada a la armadura
    ini = xc + g * 1.6; fin = x1 - g * 0.2; M = (fin - ini) / len(compases)
    pos = {}; barras_x = []
    for c, idxs in enumerate(compases):
        mx = ini + c * M; estado = {}
        if c > 0: barras_x.append((mx, idxs))
        paso = (M - g * 1.2) / len(idxs)
        for j, i in enumerate(idxs):
            n = Note(*parse_note(items[i]["note"]))
            key = (n.letter, (n.midi - n.acc) // 12)
            signo = n.acc != estado.get(key, sig_acc.get(n.letter, 0)); estado[key] = n.acc
            pos[i] = (mx + g * ((1.9 if signo else 1.3) + (0.6 if c > 0 else 0)) + j * paso, n, signo)  # aire después de la barra
    izq, bottom, g, _ = staff(layer, d, (x0, y0, fin, y1), None, {}, [], CELESTE, t_scene, seed=seed, clave=clave, armadura=armadura)
    al0 = ease((t_scene - 0.5) / 0.4)
    write(layer, num, TITLE, g * 2.3, TIZA, xc, bottom - 3 * g, alpha=int(255 * al0))
    write(layer, den, TITLE, g * 2.3, TIZA, xc, bottom - 1 * g, alpha=int(255 * al0))
    for j, (bx, idxs) in enumerate(barras_x):
        azul = li in idxs
        line(d, (bx, bottom), (bx, bottom - 4 * g), CELESTE if azul else TIZA, 8 if azul else 4, seed + 40 + j, al0)
    line(d, (fin - g * 0.55, bottom), (fin - g * 0.55, bottom - 4 * g), TIZA, 4, seed + 60, al0)   # doble barra final:
    d.rectangle((fin - g * 0.3, bottom - 4 * g, fin, bottom), fill=TIZA + (int(235 * al0),))       # fina + gruesa
    ref = BASE_CLAVE.get(clave, BASE_CLAVE["sol"])
    for i, it in enumerate(items):
        x, n, signo = pos[i]
        al = ease((t_scene - 0.6 - 0.08 * i) / 0.4)
        if al < 0.02: continue
        rel = LETTERS.index(n.letter) + 7 * ((n.midi - n.acc) // 12 - 1) - ref; y = bottom - rel * g / 2
        on = i == li
        col = (CELESTE if it.get("azul") else AMARILLA) if on else TIZA
        for ls in range(-2, rel - 1, -2) if rel <= -2 else []:
            yy = bottom - ls * g / 2; line(d, (x - g * 1.1, yy), (x + g * 1.1, yy), TIZA, 5, seed + 70 + ls, al)
        for ls in range(10, rel + 1, 2) if rel >= 10 else []:
            yy = bottom - ls * g / 2; line(d, (x - g * 1.1, yy), (x + g * 1.1, yy), TIZA, 5, seed + 80 + ls, al)
        fig = it.get("figura", "negra"); rx, ry = g * 0.66, g * 0.48
        if fig == "negra":
            d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=col + (int(240 * al),))
        else:
            circle(d, x, y, rx, ry, col, 8, seed + 90 + i, al)
        if fig in ("negra", "blanca"):
            # plica de 3½ espacios; si su punta cae justo sobre una línea del pentagrama, medio espacio menos
            # (una plica que termina en una línea se confunde con una barra de compás)
            arriba = rel < 4; fin_rel = rel + 7 if arriba else rel - 7
            largo = 3.5 * g - (0.5 * g if (fin_rel % 2 == 0 and 0 <= fin_rel <= 8) else 0)
            if arriba: line(d, (x + rx - 3, y), (x + rx - 3, y - largo), col, 5, seed + 100 + i, al)
            else: line(d, (x - rx + 3, y), (x - rx + 3, y + largo), col, 5, seed + 100 + i, al)
        if signo:
            write_acc(layer, ACC_SYM[n.acc] or "♮", g * 2.0, col, x - g * 1.45, y, alpha=int(255 * al))

# afinaciones: en theory.py (AFINACIONES), junto con la regla de escritura

def fretboard(layer, d, box, chord_midis, root_pc, a, diff, dcol, t_scene, seed=31, frets=12, instrumento="guitarra",
              cuerda=None, leyenda=True, forma=None, exacto=True, sonando=None, nombres=None):
    STRINGS = AFINACIONES[instrumento]; ns = len(STRINGS) - 1
    x0, y0, x1, y1 = box; fw = (x1 - x0) / (frets + 0.6); sg = (y1 - y0 - 40) / 5 * (1.25 if ns < 5 else 1)
    nut = x0 + fw * 0.6; draw_p = ease(t_scene / 0.6)
    for i, _ in enumerate(STRINGS):
        y = y0 + i * sg; line(d, (x0 + 10, y), (x1, y), TIZA, 3 + (i * 6 // len(STRINGS)) // 2, seed + i, draw_p)
    line(d, (nut, y0 - 6), (nut, y0 + ns * sg + 6), TIZA, 8, seed + 20, draw_p)
    for f in range(1, frets + 1):
        x = nut + f * fw; line(d, (x, y0), (x, y0 + ns * sg), GRIS, 4, seed + 30 + f, ease((t_scene - 0.02 * f) / 0.5))
    for f in [f_ for f_ in (3, 5, 7, 9, 12, 15) if f_ <= frets]:
        write(layer, str(f), HAND, 30, GRIS, nut + (f - 0.5) * fw, y0 + ns * sg + 40, alpha=int(255 * draw_p))
    pcs = {m % 12: m for m in chord_midis}
    for si, open_ in enumerate(STRINGS):
        if cuerda is not None and si != cuerda - 1: continue  # una sola cuerda (numerada como en castellano: 1 = la más aguda)
        if forma and not (forma["cuerda"] - 3 <= si <= forma["cuerda"] - 1): continue  # una forma: 3 cuerdas desde la raíz
        for f in range(0, frets + 1):
            if forma and not (forma["traste"] <= f <= forma["traste"] + 2): continue
            pc = (open_ + f) % 12
            if pc not in pcs: continue
            if exacto and open_ + f not in chord_midis: continue  # cada nota en su traste real (no todas las octavas)
            al = a.get(pcs[pc], 0) if not exacto else a.get(open_ + f, 0)
            if al < 0.02: continue
            x = nut - fw * 0.3 if f == 0 else nut + (f - 0.5) * fw; y = y0 + si * sg
            if sonando is not None:  # en tiza mientras se explica; en amarillo cuando suena
                col = dcol if pcs[pc] in diff else (AMARILLA if (open_ + f if exacto else pcs[pc]) in sonando else TIZA)
            else:
                col = dcol if pcs[pc] in diff else (AMARILLA if pc == root_pc else TIZA)
            r = min(22, sg * 0.46)
            d.ellipse((x - r, y - r, x + r, y + r), fill=col + (int(235 * al),))
            mid_ = open_ + f if exacto else pcs[pc]
            if nombres and mid_ in nombres:  # el nombre de la nota debajo del punto, como en el teclado
                write(layer, nombres[mid_], HAND, 30, col, x, y + r + 24, alpha=int(255 * al))
    leg_y = y0 + ns * sg + 88
    if not leyenda: return
    write(layer, "● raíz", HAND, 30, AMARILLA, x0 + 80, leg_y, alpha=int(255 * draw_p))
    write(layer, "● notas del acorde", HAND, 30, TIZA, x0 + 330, leg_y, alpha=int(255 * draw_p))


# ---------------- fotograma ----------------
def draw_frame(spec, sc, segs_t, T, scene_start, scene_end, total):
    img = board().copy(); layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    scene_t = T - scene_start
    gi = 0
    for i, (st, _) in enumerate(segs_t):
        if T >= st: gi = i
    segs = sc["segs"]; g = segs[gi]; pg = segs[gi - 1] if gi > 0 else {}
    seg_t = T - segs_t[gi][0]; k = ease(seg_t / 0.3)
    ci = gi
    while ci > 0 and not segs[ci].get("cap"): ci -= 1
    cap, cap_t = segs[ci].get("cap", ""), T - segs_t[ci][0]

    # cabecera: etiqueta + barra de progreso en tiza
    # cabecera: marca del canal + sección
    # En el gancho (que también es la portada) la marca baja: arriba la tapa la cabecera de Instagram
    # (cuenta + "AI content") y la grilla del perfil recorta el vídeo a 3:4 (se pierden ~244 px arriba y abajo).
    if sc["type"] == "hook":
        write(layer, MARCA, TITLE, 46, AMARILLA, W / 2, HOOK_Y0)
        write(layer, spec.get("label", "Música").upper(), HAND, 32, GRIS, W / 2, HOOK_Y0 + 50)
    else:
        write(layer, MARCA, TITLE, 46, AMARILLA, W / 2, 78)
        write(layer, spec.get("label", "Música").upper(), HAND, 32, GRIS, W / 2, 128)
    underline(d, 70, 70 + (W - 140) * T / total, 160, AMARILLA, 5, 1)

    keys, pkeys, diff = g.get("keys", []), pg.get("keys", []), g.get("diff", [])
    if g.get("items"):  # casillas que se iluminan una tras otra durante la frase
        paso_i = g.get("espaciar") or (segs_t[gi][1] - (0 if sc.get("repartir") else g.get("pausa", 0))) / len(g["items"]); j_i = min(len(g["items"]) - 1, int(seg_t / paso_i))
        t0_i = j_i * paso_i
        if g.get("momentos"):  # «@» en la frase: cada casilla se ilumina cuando se la nombra
            hab = segs_t[gi][1] - 0.28 - g.get("pausa", 0)
            j_i = max([q for q, m_ in enumerate(g["momentos"]) if seg_t >= 0.08 + m_ * hab] or [0]); t0_i = 0.08 + g["momentos"][j_i] * hab
        g = dict(g, item=g["items"][j_i]); keys = g["keys_seq"][j_i]
        if j_i > 0: pkeys = g["keys_seq"][j_i - 1]; pg = dict(pg, item=g["items"][j_i - 1])
        k = ease((seg_t - t0_i) / 0.3)
    a = {}
    for m in set(keys) | set(pkeys):
        # el acorde anterior se borra del todo antes de que aparezca el nuevo: nunca se ven dos a la vez
        a[m] = 1 if (m in keys and m in pkeys) else (max(0.0, 2 * k - 1) if m in keys else max(0.0, 1 - 2 * k))
    dcol = DIFF_COLORS.get(sc.get("diff_color"), CELESTE)
    t = sc["type"]

    if t == "hook" and sc.get("claves"):  # las claves dibujadas (la fuente de los títulos no tiene esos símbolos)
        GL = {"sol": ("𝄞", 1.0), "fa": ("𝄢", 0.5), "do": ("𝄡", 0.56)}
        cl = sc["claves"]; n = len(cl); pos = []
        for i, c in enumerate(cl):
            glifo, esc = GL[c]; im = _clef(int(300 * esc), glifo)
            x = W / 2 + (i - (n - 1) / 2) * 300; y = HOOK_Y0 + 330
            al_ = ease((scene_t - 0.3 * i) / 0.5)
            if al_ > 0:
                im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v, a_=al_: int(v * a_)))
                layer.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))
            pos.append((x, y, im.width))
        hs = fit(sc["headline"], TITLE, 120, 960); hy = HOOK_Y0 + 640
        write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, hy, ease((scene_t - 0.9) / 0.6))
        hw = tlen(sc["headline"], F(TITLE, hs))
        underline(d, W / 2 - hw / 2, W / 2 + hw / 2, hy + 80, AMARILLA, 7, 3, ease((scene_t - 1.4) / 0.5))
        for i, (x, y, w_) in enumerate(pos):
            write(layer, "?", HAND, 100, ROJA, min(W - 50, x + w_ / 2 + 30), y - 110, ease((scene_t - 1.6 - 0.2 * i) / 0.3), alpha=220)
    elif t == "hook" and sc.get("cifras"):  # portada: pentagramas cortos con cifras de compás (4/4, 6/8, 3/4)
        cif = sc["cifras"][:3]; gh = 62; yc = HOOK_Y0 + 290; anc = 200; sep = 80   # solo los números, en blanco, sin pentagrama
        total = len(cif) * anc + sep * (len(cif) - 1); x = W / 2 - total / 2
        for i, cf in enumerate(cif):
            nu, de = cf.split("/"); p_ = ease((scene_t - 0.3 * i) / 0.5)
            write(layer, nu, TITLE, gh * 2.6, TIZA, x + anc / 2, yc - gh * 1.05, p_)
            write(layer, de, TITLE, gh * 2.6, TIZA, x + anc / 2, yc + gh * 1.05, p_)
            x += anc + sep
        hs = fit(sc["headline"], TITLE, 120, 960); hy = HOOK_Y0 + 640
        write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, hy, ease((scene_t - 0.9) / 0.6))
        hw = tlen(sc["headline"], F(TITLE, hs))
        underline(d, W / 2 - hw / 2, W / 2 + hw / 2, hy + 80, AMARILLA, 7, 3, ease((scene_t - 1.4) / 0.5))
    elif t == "hook" and sc.get("armaduras"):  # portada: clave + armadura, una al lado de la otra, sin líneas vacías
        arms = sc["armaduras"][:2]; gh = 40; alto = gh * 8.2; yc = HOOK_Y0 + 290
        anchos = [ancho_armadura(gh, ar.get("clave", "sol"), ar["armadura"]) + gh * 0.6 for ar in arms]
        preg = [90 if ar.get("texto") else 0 for ar in arms]; sep = 90
        total = sum(anchos) + sum(preg) + sep * (len(arms) - 1); x = W / 2 - total / 2
        for i, ar in enumerate(arms):
            staff(layer, d, (x, yc - alto / 2, x + anchos[i], yc + alto / 2), [], {}, [], CELESTE, scene_t - 0.3 * i, seed=301 + 9 * i,
                  clave=ar.get("clave", "sol"), armadura=ar["armadura"])
            if ar.get("texto"):
                es_preg = ar["texto"] == "?"
                write(layer, ar["texto"], HAND, 100 if es_preg else 56, ROJA if es_preg else CELESTE, x + anchos[i] + 50, yc - 20,
                      ease((scene_t - 1.6 - 0.2 * i) / 0.3), alpha=230)
            x += anchos[i] + preg[i] + sep
        hs = fit(sc["headline"], TITLE, 120, 960); hy = HOOK_Y0 + 640
        write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, hy, ease((scene_t - 0.9) / 0.6))
        hw = tlen(sc["headline"], F(TITLE, hs))
        underline(d, W / 2 - hw / 2, W / 2 + hw / 2, hy + 80, AMARILLA, 7, 3, ease((scene_t - 1.4) / 0.5))
    elif t == "hook" and sc.get("dibujo") == "bateria":  # portada de la serie de batería: una batería dibujada con tiza
        from . import bateria
        bateria.dibujar_kit(d, 230, 850, HOOK_Y0 + 330, 40, alpha=235, col=TIZA, prog=ease(scene_t / 1.2))
        write(layer, "?", HAND, 110, ROJA, 920, HOOK_Y0 + 120, ease((scene_t - 1.4) / 0.3), alpha=220)
        hs = fit(sc["headline"], TITLE, 120, 960); hy = HOOK_Y0 + 640
        write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, hy, ease((scene_t - 0.9) / 0.6))
        hw = tlen(sc["headline"], F(TITLE, hs))
        underline(d, W / 2 - hw / 2, W / 2 + hw / 2, hy + 80, AMARILLA, 7, 3, ease((scene_t - 1.4) / 0.5))
    elif t == "hook":
        if sc.get("dibujo") in ("pentagrama", "lineas_adicionales"):  # portada: un pentagrama vacío (y sus líneas adicionales)
            gp = 34; yc = HOOK_Y0 + 300
            for i in range(-2, 3):  # las cinco líneas
                underline(d, 230, 850, yc + i * gp, TIZA, 4, 3 + i, ease((scene_t - 0.1 * (i + 2)) / 0.5), alpha=230)
            for j in (range(1, 4) if sc["dibujo"] == "lineas_adicionales" else []):  # tres adicionales arriba y tres abajo
                for sg in (-1, 1):
                    yy = yc + sg * (2 + j) * gp
                    underline(d, 470, 610, yy, AMARILLA, 4, 11 + j * sg, ease((scene_t - 0.5 - 0.15 * j) / 0.35), alpha=240)
        syms = sc.get("symbols", [])[:3]; n = len(syms)
        longest = max(syms, key=len) if syms else ""
        stacked = n > 1
        size = fit(longest, TITLE, 150 if stacked else (130 if n > 1 else 220), 900 if stacked else (W - 120) / max(1, n) - 40)
        pos = []
        for i, s in enumerate(syms):
            x, y = (W / 2 + (i - (n - 1) / 2) * 60, HOOK_Y0 + 260 + i * (size * 1.05)) if stacked else (60 + (W - 120) * (i + 0.5) / n, HOOK_Y0 + 300)
            pos.append((x, y, tlen(s, F(TITLE, size))))
            write(layer, s, TITLE, size, TIZA, x, y, ease((scene_t - 0.3 * i) / 0.5))
        if sc.get("headline"):
            hs = fit(sc["headline"], TITLE, 120, 960); hp = ease((scene_t - 0.9) / 0.6)
            hy = max(HOOK_Y0 + 640, (pos[-1][1] + size * 1.2) if pos else HOOK_Y0 + 640)
            write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, hy, hp)
            hw = tlen(sc["headline"], F(TITLE, hs))
            underline(d, W / 2 - hw / 2, W / 2 + hw / 2, hy + 80, AMARILLA, 7, 3, ease((scene_t - 1.4) / 0.5))
        for i, (x, y, w_) in enumerate(pos):  # signos de pregunta en rojo
            write(layer, "?", HAND, 100, ROJA, min(W - 50, x + w_ / 2 + 40), y - 50, ease((scene_t - 1.6 - 0.2 * i) / 0.3), alpha=220)
    elif t == "chord":
        sym = sc["symbol"]; ss = fit(sym, TITLE, 250, 960)
        write(layer, sym, TITLE, ss, TIZA, W / 2, 330, ease(scene_t / 0.6))
        nm = sc.get("name", "")
        write(layer, nm, HAND, fit(nm, HAND, 64, 960), AMARILLA, W / 2, 520, ease((scene_t - 0.4) / 0.5))
        names = {}
        notes_by_midi = {}
        for ch in [sc["chord"]] + ([Chord(sc["compare_to"])] if sc.get("compare_to") else []):
            for nn in ch.all_notes:
                names.setdefault(nn.midi, nn.es); notes_by_midi.setdefault(nn.midi, nn)
        visual = sc.get("visual") or ["pentagrama", "teclado"]  # base: pentagrama + teclado
        if isinstance(visual, str): visual = [visual]
        regions = _regions(len(visual), guitarra=any(v in AFINACIONES for v in visual))
        for v, box in zip(visual, regions):
            if v == "teclado":
                keyboard(layer, d, sc["range"], box, a, diff, dcol, names, scene_t)
            elif v == "pentagrama":
                inst_ = instrumento_de(sc); k_ = ESCRITURA.get(inst_ or "", 0)
                staff(layer, d, box, [escrito(notes_by_midi[m], inst_) for m in set(keys) | set(pkeys) if m in notes_by_midi],
                      {m + k_: v for m, v in a.items()}, [m + k_ for m in diff], dcol, scene_t)
            elif v in AFINACIONES:
                fretboard(layer, d, box, list(set(keys) | set(pkeys)), sc["chord"].root.midi % 12, a, diff, dcol, scene_t, instrumento=v,
                          forma=sc.get("forma"))
        if diff:
            lbl = sc.get("diff_label", "nota que cambia")
            write(layer, "○ " + lbl, HAND, 40, dcol, W / 2, regions[-1][3] + (125 if visual[-1] in ("teclado", "guitarra", "bajo") else 80), ease(seg_t / 0.4) if not pg.get("diff") else 1)
    elif t == "grid":
        items = sc["items"]; li = g.get("item", -1); n = len(items); cw = min(320, 960 / n); x0 = W / 2 - cw * n / 2
        cur_mel = items[li] if 0 <= li < len(items) and items[li].get("melodia") else None
        if g.get("melodia"):  # lo que suena ahora se pinta de celeste en el teclado, mientras dura
            t_on, suenan = (0.8 if g.get("intervalo") else 0.0), set()
            for m_, d_ in g["melodia"]:
                if m_ is not None and t_on <= seg_t < t_on + d_: suenan.add(m_)
                t_on += d_
            g = dict(g, azules=sorted(suenan))
        ts = fit(max((it["top"] for it in items), key=len), TITLE, 96, cw - 10)
        bs = min(fit(it.get("bottom", "") or "x", HAND, 46 if cw > 120 else 36, cw - 16) for it in items)
        if sc.get("lista"):  # desafío: las opciones una debajo de la otra, centradas en la pizarra
            fila = 250; y0_ = 960 - fila * (n - 1) / 2
            for i, it in enumerate(items):
                y_ = y0_ + fila * i; vis = ease((scene_t - 0.12 * i) / 0.4); on = i == li
                write(layer, it["top"], TITLE, 120, AMARILLA if on else TIZA, 330, y_, vis)
                arrow(d, (410, y_ + 5), (520, y_ + 5), GRIS, 4, 40 + i, vis)
                abajo = it.get("respuesta") if g.get("marcar") is not None and it.get("respuesta") else it.get("bottom", "")
                col_ = VERDE if g.get("marcar") == i else (AMARILLA if on else TIZA)
                write(layer, abajo, HAND, 64, col_, 540, y_ + 5, ease((scene_t - 0.12 * i - 0.3) / 0.4), anchor="l")
                if on: circle(d, 330, y_ + 5, 90, 90, AMARILLA, 5, 70 + i, k)
                if g.get("marcar") is not None:
                    if i == g["marcar"]:
                        circle(d, 330, y_ + 5, 95, 95, VERDE, 7, 90 + i, ease(seg_t / 0.5))
                    else:
                        pr = ease((seg_t - 0.15) / 0.45)
                        line(d, (270, y_ - 60), (390, y_ + 70), ROJA, 8, 95 + i, min(1, pr * 2))
                        line(d, (390, y_ - 60), (270, y_ + 70), ROJA, 8, 97 + i, max(0, pr * 2 - 1))
        else:
            for i, it in enumerate(items):
                cx = x0 + cw * (i + 0.5); vis = ease((scene_t - 0.12 * i) / 0.4); on = i == li
                col_on = CELESTE if it.get("azul") else AMARILLA  # "azul": lo que el relato destaca (la tonalidad, el becuadro…)
                write(layer, it["top"], TITLE, ts, col_on if on else TIZA, cx, 330, vis)
                arrow(d, (cx, 400), (cx, 470), GRIS, 4, 40 + i, vis)
                abajo = it.get("respuesta") if g.get("marcar") is not None and it.get("respuesta") else it.get("bottom", "")
                write(layer, abajo, HAND, bs, (VERDE if i == g.get("marcar") else TIZA) if abajo is not it.get("bottom", "") else (col_on if on else TIZA),
                      cx, 520, ease((scene_t - 0.12 * i - 0.3) / 0.4))
                if on: circle(d, cx, 420, min(cw * 0.48, 150), 150, col_on, 5, 70 + i, k)
                if g.get("marcar") is not None:  # desafío resuelto: círculo en la correcta, cruz en las otras
                    if i == g["marcar"]:
                        circle(d, cx, 420, min(cw * 0.42, 130), 130, VERDE, 7, 90 + i, ease(seg_t / 0.5))
                    else:
                        pr = ease((seg_t - 0.15) / 0.45); r_ = min(cw * 0.3, 80)
                        line(d, (cx - r_, 340), (cx + r_, 500), ROJA, 8, 95 + i, min(1, pr * 2))
                        line(d, (cx + r_, 340), (cx - r_, 500), ROJA, 8, 97 + i, max(0, pr * 2 - 1))
        # base: pentagrama + teclado también aquí
        from .theory import Note
        notes = []
        orden = ([items[li]] if 0 <= li < len(items) else []) + items  # la casilla actual decide cómo se escribe (Do♯ o Re♭)
        k_pref = None
        for j_, it in enumerate(orden):
            if j_ == 1 or (j_ == 0 and not (0 <= li < len(items))): k_pref = len(notes) if k_pref is None else k_pref
            prev = None
            for nn in it.get("notes", []):  # cada nota de la casilla sube por encima de la anterior (la 8ª queda arriba)
                L, acc, base = parse_note(nn)
                if not has_octave(nn):
                    while prev is not None and base <= prev: base += 12
                notes.append(Note(L, acc, base)); prev = base
            if it.get("note"):
                notes.append(Note(*parse_note(it["note"])))
            elif it.get("chord"):
                notes += Chord(it["chord"], it.get("octava", 4)).all_notes
        visual = sc.get("visual") or ["pentagrama", "teclado"]
        if isinstance(visual, str): visual = [visual]
        for v, box in zip(visual, _regions(len(visual), guitarra=any(v in AFINACIONES for v in visual))):
            if v == "pentagrama" and cur_mel is not None:  # el comienzo de una canción, con sus figuras
                from . import lectura as lec_
                sc_m = dict(compas=cur_mel.get("compas", "4/4"), tempo=cur_mel.get("tempo", 100), melodia=cur_mel["melodia"])
                tb_ = None
                if g.get("melodia") and not g.get("intervalo"): tb_ = seg_t / g.get("beat", 0.6)
                lec_.dibujar(layer, d, sc_m, None, seg_t, scene_t, caja=(box[0], box[1] + 10, box[2], box[3] - 10),
                             col_base=AMARILLA, col_on=CELESTE, tb_directo=tb_, linea=False,
                             marcar=g.get("marcar_notas", ()) if g.get("intervalo") else ())
            elif v == "pentagrama" and sc.get("compas"):  # un fragmento con figuras, cifra de compás y barras
                staff_compas(layer, d, box, items, li, k, scene_t, clave=sc.get("clave", "sol"),
                             armadura=sc.get("armadura", 0), compas=sc["compas"])
            elif v == "pentagrama":
                vistas = {}
                completo = bool(sc.get("pentagrama_completo"))  # todas las notas escritas desde el principio
                fijos = bool(sc.get("acumular")) and bool(sc.get("melodico"))
                for n in notes:  # una sola vez cada nota
                    if n.midi in a or completo or fijos: vistas.setdefault(n.midi, n)
                if completo: vistas = dict(sorted(vistas.items()))
                else:  # en el orden de las casillas (sin la actual adelante)
                    orden_m = []
                    # «orden»: las notas se escriben como suenan (un intervalo bajando, la nota alta primero)
                    primero = notes[:k_pref] if sc.get("melodico") == "orden" and 0 <= li < len(items) else []
                    for n in primero + notes[k_pref or 0:]:
                        if n.midi not in orden_m: orden_m.append(n.midi)
                    vistas = {m: vistas[m] for m in orden_m if m in vistas} | {m: v_ for m, v_ in vistas.items() if m not in orden_m}
                # armadura que se arma de a una: solo la nota de la casilla actual, siempre en la misma vertical
                if any("armadura" in it for it in items) and 0 <= li < len(items) and items[li].get("note"):
                    m_act = Note(*parse_note(items[li]["note"])).midi
                    vistas = {m: v_ for m, v_ in vistas.items() if m == m_act}
                # guitarra o bajo en la escena: el pentagrama muestra la nota ESCRITA (una octava arriba de lo que suena)
                inst_ = instrumento_de(sc); k_ = ESCRITURA.get(inst_ or "", 0)
                a_st = {m + k_: v_ for m, v_ in a.items()}
                vistas = {m + k_: escrito(n, inst_) for m, n in vistas.items()}
                # notas que suenan una tras otra ("melodico"): una al lado de la otra. Notas que suenan juntas (acorde): apiladas
                # armadura que crece casilla por casilla ("armadura" en la casilla): la última entra en celeste
                cur = items[li] if 0 <= li < len(items) else {}
                arm = cur.get("armadura", sc.get("armadura", 0))
                sig_nuevo = (abs(arm) - 1, k) if "armadura" in cur and arm else ((cur["sig"], 1) if "sig" in cur else None)
                azules = {Note(*parse_note(it["note"])).midi + k_ for it in items if it.get("azul") and it.get("note")}
                azules |= {m + k_ for m in g.get("azules", [])}  # la melodía de referencia, en celeste
                barras = {Note(*parse_note(it["note"])).midi + k_ for it in items if it.get("barra") and it.get("note")}
                staff(layer, d, box, list(vistas.values()),
                      {m: ease((scene_t - 0.6) / 0.5) for m in vistas} if completo else a_st, [], AMARILLA if completo else CELESTE, scene_t, melodico=bool(sc.get("melodico")),
                      clave=sc.get("clave", "sol"), fija=bool(sc.get("octava_fija")) or sc.get("clave", "sol") != "sol"
                           or any(has_octave(it.get("note", "")) for it in sc.get("items", [])),
                      armadura=arm, sonando=[m for m, v_ in a_st.items() if v_ > 0.5] if completo else None,
                      lugares_fijos=fijos or completo, sig_nuevo=sig_nuevo, azules=azules, barras=barras,
                      reserva_sig=max([abs(it.get("armadura", 0)) for it in items] + [0]))
            elif v == "teclado":
                nombres = {}
                for n in notes: nombres.setdefault(n.midi, n.es)  # la tecla se llama como en la casilla (Re♭, no Do♯)
                keyboard(layer, d, sc["range"], box, a, g.get("diff", []), CELESTE, nombres, scene_t,
                         azules={Note(*parse_note(it["note"])).midi for it in items if it.get("azul") and it.get("note")}
                                | set(g.get("azules", [])))
                if sc.get("teclado_completo"):
                    teclado_completo(layer, d, (70, box[3] + 98, 1010, box[3] + 142), a, sc["range"], scene_t)
            elif v in AFINACIONES:
                fretboard(layer, d, box, list(a), (min(a) % 12) if a else 0, a, g.get("diff", []), CELESTE, scene_t,
                          instrumento=v, cuerda=sc.get("cuerda"), leyenda=False, frets=sc.get("trastes", 12),
                          exacto=bool(sc.get("trastes_exactos")),
                          sonando=g.get("sonando", []) if sc.get("amarillo_al_sonar") else None,
                          nombres={n.midi: n.es for n in notes} if sc.get("amarillo_al_sonar") else None)
    elif t == "ritmo":
        from . import ritmo
        comp = sc.get("compas", "4/4"); tempo = sc.get("tempo", 80)
        if sc.get("titulo"):
            ts = fit(sc["titulo"], TITLE, 120, 960)
            write(layer, sc["titulo"], TITLE, ts, TIZA, W / 2, 300, ease(scene_t / 0.5))
        actual = pulso = None
        if g.get("ritmo"):
            tb = (seg_t - 0.1) * tempo / 60.0  # posición en negras
            num, den, largo = ritmo.compas(comp)
            for e in ritmo.parse(sc["figuras"], comp):
                if e["inicio"] <= tb < e["inicio"] + e["dur"]: actual = e["idx"]
            if 0 <= tb < ritmo.duracion(sc["figuras"], comp, tempo) * tempo / 60.0:
                paso = 4 / den
                pulso = (int(tb // largo), int((tb % largo) // paso))
        ritmo.dibujar(layer, d, (50, 520, 1030, 1250), sc["figuras"], comp, scene_t, actual=actual, pulso=pulso,
                      resaltar=g.get("resaltar", []), nombres=sc.get("nombres", False), escala=sc.get("escala", 1.0),
                      grupos=sc.get("grupos"), niveles=sc.get("niveles"),
                      ver_niveles=sc.get("ver_niveles", True))
    elif t == "lectura":  # leer una melodía a tempo (reels/lectura.py)
        from . import lectura
        if sc.get("titulo"):
            write(layer, sc["titulo"], TITLE, fit(sc["titulo"], TITLE, 100, 960), TIZA, W / 2, 300, ease(scene_t / 0.5))
        lectura.dibujar(layer, d, sc, g.get("lectura"), seg_t, scene_t)
    elif t == "bateria":  # la batería en el pentagrama (reels/bateria.py)
        from . import bateria
        from .ritmo import compas as _compas
        if sc.get("titulo"):
            ts = fit(sc["titulo"], TITLE, 110, 960)
            write(layer, sc["titulo"], TITLE, ts, TIZA, W / 2, 300, ease(scene_t / 0.5))
        if sc.get("modo") == "patron":
            tb = None
            if g.get("bateria"):
                tempo = sc.get("tempo", 90); n_, dd_, largo = _compas(sc.get("compas", "4/4"))
                tot = max(1 + v.count("|") for v in (sc.get("manos"), sc.get("pies")) if v) * largo
                x = (seg_t - 0.1) * tempo / 60.0
                if 0 <= x < tot * g.get("vueltas", 1): tb = x % tot
            bateria.dibujar_patron(layer, d, (40, 560, 1040, 1200), sc.get("manos"), sc.get("pies"),
                                   sc.get("compas", "4/4"), scene_t, tb=tb, resaltar=g.get("resaltar"),
                                   contar=sc.get("contar", True))
        else:
            vis = [i for gg in sc["segs"][:gi + 1] for i in gg.get("mostrar", [])]
            act = list(g.get("mostrar", []))
            if g.get("bateria") and g.get("tocar"):  # amarilla la parte que suena
                k = int((seg_t - 0.1) // 0.75)
                act = [g["tocar"][k]] if 0 <= k < len(g["tocar"]) else []
            bateria.dibujar_partes(layer, d, (80, 600, 1000, 1150), sc["partes"], vis, act, scene_t, seg_t)
    elif t == "arbol":  # el árbol de las figuras: cada fila tiene el doble de figuras que la de arriba
        filas = sc.get("filas", ["r", "b", "n", "c", "s", "f", "x"])
        NOMS = {"r": "Redonda", "b": "Blancas", "n": "Negras", "c": "Corcheas", "s": "Semicorcheas", "f": "Fusas", "x": "Semifusas"}
        BAND = {"c": 1, "s": 2, "f": 3, "x": 4}
        prev = [i for gg in sc["segs"][:gi] for i in gg.get("filas", [])]
        cur = None
        if g.get("filas"):
            paso = segs_t[gi][1] / len(g["filas"]); j = min(len(g["filas"]) - 1, int(seg_t / paso))
            cur = g["filas"][j]; k = ease((seg_t - j * paso) / 0.3); prev += g["filas"][:j + 1]
        hasta = max(prev) if prev else -1
        if sc.get("titulo"):
            write(layer, sc["titulo"], TITLE, fit(sc["titulo"], TITLE, 100, 960), TIZA, W / 2, 290, ease(scene_t / 0.5))
        y0, rh = 430, min(130, 880 / len(filas)); xa, xb = 370, 1040  # aire entre el número y las figuras
        for i, fg in enumerate(filas):
            if i > hasta: continue
            n = 2 ** i; esp = (xb - xa) / n; yc = y0 + i * rh
            vis = 1.0 if i != cur else ease((seg_t - (g["filas"].index(i) * segs_t[gi][1] / len(g["filas"]))) / 0.4)
            col = AMARILLA if i == cur else TIZA
            nm_ = NOMS[fg] if n > 1 else "Redonda"
            write(layer, nm_, HAND, min(fit(NOMS[q], HAND, 46, 225) for q in filas), col, 40, yc + rh * 0.1, vis, anchor="l")
            write(layer, str(n), TITLE, 44, col, 318, yc + rh * 0.1, vis)
            rx = min(26, esp * 0.38); ry = rx * 0.72; st = min(rx * 3.4, rh * 0.55)
            lleno = fg in "ncsfx"; xs = []
            for j_ in range(n):
                x = xa + esp * (j_ + 0.5); xs.append(x); y = yc + rh * 0.2
                if lleno: d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=col + (int(240 * vis),))
                else: circle(d, x, y, rx * (1.25 if fg == "r" else 1), ry * 1.1, col, 4, 500 + i * 7 + j_ % 5, vis)
                if fg != "r": d.line((x + rx - 1, y, x + rx - 1, y - st), fill=col + (int(240 * vis),), width=3 if rx > 6 else 2)
            if fg in BAND:  # barras: se agrupan de a una negra (2 corcheas, 4 semicorcheas, 8 fusas, 16 semifusas)
                grupo = n // 4; gap = max(2.5, st * 0.13)
                for gi_ in range(4):
                    a_ = xs[gi_ * grupo] + rx - 1; b_ = xs[gi_ * grupo + grupo - 1] + rx - 1
                    for kk in range(BAND[fg]):
                        yy = yc + rh * 0.2 - st + kk * gap * 1.6
                        d.line((a_, yy, b_, yy), fill=col + (int(240 * vis),), width=max(2, int(gap)))
    elif t == "cifra":  # la cifra de compás explicada: arriba / abajo, sin barra entre los dos
        prev = [i for gg in sc["segs"][:gi] for i in gg.get("filas", [])] + list(g.get("filas", []))
        cur = g.get("filas", [None])[-1] if g.get("filas") else None
        if sc.get("titulo"):
            write(layer, sc["titulo"], TITLE, fit(sc["titulo"], TITLE, 100, 960), TIZA, W / 2, 290, ease(scene_t / 0.5))
        partes = sc.get("partes", [["Arriba", "cuántos tiempos"], ["Abajo", "qué figura vale un tiempo"]])
        for i, (gr, ch) in enumerate(partes):
            if i not in prev: continue
            v = 1.0 if i != cur else ease(seg_t / 0.4); col = AMARILLA if i == cur else TIZA; y = 620 + i * 300
            write(layer, gr, TITLE, 130, col, W / 2, y, v)
            write(layer, ch, HAND, fit(ch, HAND, 64, 900), col, W / 2, y + 120, v)
    elif t == "pares":  # lista doble: cada figura al lado de su silencio, sin pentagrama
        from . import ritmo
        filas = sc.get("filas", ["r", "b", "n", "c", "s", "f", "x"])
        NOM1 = {"r": "Redonda", "b": "Blanca", "n": "Negra", "c": "Corchea", "s": "Semicorchea", "f": "Fusa", "x": "Semifusa"}
        prev = [i for gg in sc["segs"][:gi] for i in gg.get("filas", [])]
        cur = None
        if g.get("filas"):
            paso = segs_t[gi][1] / len(g["filas"]); j = min(len(g["filas"]) - 1, int(seg_t / paso))
            cur = g["filas"][j]; prev += g["filas"][:j + 1]
        hasta = max(prev) if prev else -1
        if sc.get("titulo"):
            write(layer, sc["titulo"], TITLE, fit(sc["titulo"], TITLE, 100, 960), TIZA, W / 2, 290, ease(scene_t / 0.5))
        numeros = sc.get("numeros")  # en lugar del silencio, el número que la representa abajo en la cifra
        NUM1 = {"r": "1", "b": "2", "n": "4", "c": "8", "s": "16", "f": "32", "x": "64"}
        xf, xs_ = 640, 900; y0 = 380; rh = min(140, 980 / len(filas)); gg_ = 27
        hv = ease((scene_t - 0.3) / 0.4)
        write(layer, "Figura", HAND, 48, GRIS, xf, y0, hv); write(layer, sc.get("columna", "Número" if numeros else "Silencio"), HAND, 48, GRIS, xs_, y0, hv)
        tam = min(fit(NOM1[q], HAND, 60, 400) for q in filas)
        for i, fg in enumerate(filas):
            if i > hasta: continue
            yc = y0 + (i + 0.8) * rh
            vis = 1.0 if i != cur else ease((seg_t - (g["filas"].index(i) * segs_t[gi][1] / len(g["filas"]))) / 0.4)
            col = AMARILLA if i == cur else TIZA
            yh = yc + rh * 0.18   # altura de la cabeza: las plicas no llegan a la línea de la fila de arriba
            write(layer, NOM1[fg], HAND, tam, col, 60, yh - gg_ * 0.2, vis, anchor="l")
            ritmo.figura_sola(layer, d, xf, yh, gg_, fg, False, col, vis, seed=700 + i * 5)
            if numeros: write(layer, NUM1[fg], TITLE, 74, col, xs_, yh - gg_ * 0.6, vis)
            else: ritmo.figura_sola(layer, d, xs_, yh - gg_ * 0.5, gg_, fg, True, col, vis, seed=760 + i * 5)
            if i < len(filas) - 1: line(d, (60, yc + rh * 0.45), (W - 60, yc + rh * 0.45), GRIS, 2, 820 + i, vis, 110)
    elif t == "summary":
        rows = sc["rows"]; r = g.get("row", -1); rh = min(190, 1000 / len(rows)); y0 = 230
        if g.get("rows"):  # la fila iluminada avanza a lo largo de la frase
            paso = segs_t[gi][1] / len(g["rows"]); j = min(len(g["rows"]) - 1, int(seg_t / paso))
            r = g["rows"][j]; k = ease((seg_t - j * paso) / 0.3)
        write(layer, sc.get("titulo", "Resumen"), TITLE, 80, AMARILLA, W / 2, y0, ease(scene_t / 0.5))
        for i, row in enumerate(rows):
            y = y0 + 110 + i * rh; vis = ease((scene_t - 0.25 * i) / 0.5); on = i == r
            ss = fit(row["symbol"], TITLE, rh * 0.46, 400)
            write(layer, row["symbol"], TITLE, ss, AMARILLA if on else TIZA, 110, y + rh * 0.4, vis, anchor="l")
            ts = fit(row["text"], HAND, rh * 0.3, 480)
            write(layer, row["text"], HAND, ts, AMARILLA if on else TIZA, W - 110 - tlen(row["text"], F(HAND, ts)) - 10, y + rh * 0.42, vis, anchor="l")
            line(d, (90, y + rh * 0.86), (W - 90, y + rh * 0.86), GRIS, 2, 80 + i, vis, 150)
            if on: arrow(d, (30, y + rh * 0.4), (95, y + rh * 0.4), AMARILLA, 5, 90 + i, k)
    elif t == "cta":
        if sc.get("sub"): write(layer, sc["sub"], HAND, 64, GRIS, W / 2, 460, ease(scene_t / 0.5))
        if sc.get("headline"):
            hs = fit(sc["headline"], TITLE, 130, 960)
            write(layer, sc["headline"], TITLE, hs, AMARILLA, W / 2, 600, ease((scene_t - 0.3) / 0.6))
            hw = tlen(sc["headline"], F(TITLE, hs))
            circle(d, W / 2, 610, hw / 2 + 60, 110, TIZA, 5, 5, ease((scene_t - 0.9) / 0.7))
        write(layer, USUARIO, HAND, 72, TIZA, W / 2, 900, ease((scene_t - 1.0) / 0.6))
        underline(d, W / 2 - 260, W / 2 + 260, 950, AMARILLA, 6, 9, ease((scene_t - 1.6) / 0.4))
        write(layer, "♪", SYMF, 110, AMARILLA, 150, 1060, ease((scene_t - 1.2) / 0.3), alpha=220)
        write(layer, "♪", SYMF, 80, TIZA, 930, 1100, ease((scene_t - 1.4) / 0.3), alpha=200)

    # subtítulo manuscrito
    if cap:
        f = F(HAND, 60); lines_ = wrap(cap, f, 920); lh = 78
        y = (HOOK_CAP_Y if sc["type"] == "hook" else 1490) - (len(lines_) - 1) * lh / 2; cp = ease(cap_t / 0.35) if ci == gi else 1
        for ln in lines_:
            write(layer, ln, HAND, 60, TIZA, W / 2, y, cp); y += lh

    # tiza con grano + borrado al final de la escena
    out_a = 1 - ease((T - (scene_end - 0.22)) / 0.22) if T > scene_end - 0.22 else 1
    glow = layer.filter(ImageFilter.GaussianBlur(3)); glow.putalpha(glow.getchannel("A").point(lambda p: int(p * 0.35)))
    al = layer.getchannel("A")
    al = ImageChops.multiply(al, grain())
    if out_a < 1: al = al.point(lambda p: int(p * out_a))
    layer.putalpha(al)
    if out_a < 1: glow.putalpha(glow.getchannel("A").point(lambda p: int(p * out_a)))
    img.alpha_composite(glow); img.alpha_composite(layer)
    fa = min(1, T / 0.4, (total - T) / 0.5)
    img = img.convert("RGB")
    if fa < 1: img = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), img, max(0, fa))
    return img

def _regions(n, guitarra=False):
    if n <= 1: return [(70, 760, 1010, 1150)]
    # con guitarra el pentagrama lleva la nota escrita (una octava arriba de lo que suena) y suele bajar con líneas
    # adicionales: el diapasón va más abajo para que no se pisen
    return [(110, 640, 970, 980), (70, 1090, 1010, 1330) if guitarra else (70, 1010, 1010, 1250)][:n]

@lru_cache(maxsize=8)
def _clef(h, glifo="𝄞"):
    f = F(MUS, 200); bb = f.getbbox(glifo)
    im = Image.new("RGBA", (bb[2] + 10, bb[3] + 10), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((0, 0), glifo, font=f, fill=TIZA + (255,))
    im = im.crop(im.getbbox())
    return im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS)

def _doodle_keys(d, scene_t):
    """Mini teclado dibujado de adorno."""
    x0, y0, wk = 330, 960, 60
    p = ease((scene_t - 0.6) / 0.8)
    line(d, (x0, y0), (x0 + 7 * wk, y0), GRIS, 3, 201, p, 170); line(d, (x0, y0 + 200), (x0 + 7 * wk, y0 + 200), GRIS, 3, 202, p, 170)
    for i in range(8): line(d, (x0 + i * wk, y0), (x0 + i * wk, y0 + 200), GRIS, 3, 210 + i, p, 170)
