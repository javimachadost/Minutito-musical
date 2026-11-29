"""Serie «Ritmo»: figuras, silencios y compases en la pizarra, con conteo animado y metrónomo.

Una escena "ritmo" lleva:
  "compas": "4/4"                       (3/4, 2/4, 6/8…)
  "figuras": ["n", "n", "c", "c", "b"]  r redonda · b blanca · n negra · c corchea · s semicorchea
                                         "-n" silencio de negra · "n." negra con puntillo · "|" barra de compás
                                         "t3c" tresillo de corcheas (tres corcheas en un tiempo)
  "tempo": 80                           (negras por minuto)
  "nombres": true                       escribe el nombre de cada figura debajo
y segs con "say" (se ve el ritmo quieto, "resaltar": [índices] en amarillo) o "tocar": true
(suena con metrónomo y se iluminan la figura y el tiempo que suenan).
"""
import re
import numpy as np

FIG = {"r": 4.0, "b": 2.0, "n": 1.0, "c": 0.5, "s": 0.25}
NOMBRE = {"r": "redonda", "b": "blanca", "n": "negra", "c": "corchea", "s": "semicorchea"}
SILENCIO_GLIFO = {"r": "𝄻", "b": "𝄼", "n": "𝄽", "c": "𝄾", "s": "𝄿"}
TOKEN = re.compile(r"^(-)?(t3)?([rbncs])(\.)?$")


def compas(s):
    num, den = (int(x) for x in s.split("/"))
    return num, den, num * 4 / den  # tiempos de negra por compás


def parse(figuras, comp="4/4"):
    """→ lista de eventos {fig, silencio, puntillo, inicio, dur, compas, idx} (inicio y dur en negras)."""
    ev, t, c, idx = [], 0.0, 0, 0
    largo = compas(comp)[2]
    for tok in figuras:
        if tok == "|":
            c += 1; t = c * largo; continue
        m = TOKEN.match(tok)
        if not m: raise ValueError(f"Figura desconocida: {tok!r}")
        rest, tres, f, dot = m.groups()
        dur = FIG[f] * (1.5 if dot else 1) * (2 / 3 if tres else 1)
        ev.append(dict(fig=f, silencio=bool(rest), puntillo=bool(dot), tresillo=bool(tres), inicio=t, dur=dur, compas=c, idx=idx))
        t += dur; idx += 1
    return ev


def validar(figuras, comp):
    """Errores de una escena de ritmo: cada compás tiene que sumar lo que dice la cifra."""
    errs = []
    try:
        num, den, largo = compas(comp)
    except Exception:
        return [f"compás inválido: {comp!r}"]
    try:
        ev = parse(figuras, comp)
    except ValueError as e:
        return [str(e)]
    n_comp = 1 + figuras.count("|")
    for c in range(n_comp):
        suma = sum(e["dur"] for e in ev if e["compas"] == c)
        if abs(suma - largo) > 1e-6:
            errs.append(f"el compás {c + 1} suma {suma:g} negras y {comp} pide {largo:g}")
    return errs


def duracion(figuras, comp, tempo):
    n_comp = 1 + figuras.count("|")
    return n_comp * compas(comp)[2] * 60.0 / tempo


# ---------------------------------------------------------------- sonido

def audio(figuras, comp, tempo, sr=44100, nota=67):
    """Metrónomo (acento en el 1) + la nota tocando el ritmo."""
    from . import sonido
    num, den, largo = compas(comp)
    beat = 60.0 / tempo
    total = duracion(figuras, comp, tempo)
    out = np.zeros(int((total + 1.2) * sr), np.float32)
    # pulso: en compases compuestos (6/8, 9/8, 12/8) el clic va en cada negra con puntillo
    paso = 1.5 if (den == 8 and num % 3 == 0) else 4 / den
    k = 0; t = 0.0
    while t < total / beat - 1e-6:
        acento = abs((t % largo)) < 1e-6
        sonido._add(out, click(acento, sr), t * beat); t += paso; k += 1
    for e in parse(figuras, comp):
        if e["silencio"]: continue
        d = max(0.12, e["dur"] * beat * 0.92)
        sonido._add(out, sonido.rhodes_chord([nota], d, vel=0.32, strum=0), e["inicio"] * beat)
    return out


def click(acento=False, sr=44100):
    """Clic de madera suave (más agudo y fuerte en el primer tiempo)."""
    n = int(0.05 * sr); t = np.arange(n) / sr
    f = 1900 if acento else 1300
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 90) + 0.3 * np.random.default_rng(1).standard_normal(n) * np.exp(-t * 300)
    return (y * (0.22 if acento else 0.14)).astype(np.float32)


# ---------------------------------------------------------------- dibujo

def dibujar(layer, d, box, figuras, comp, t_scene, actual=None, pulso=None, resaltar=(), nombres=False, seed=40):
    """Pentagrama con la cifra de compás y las figuras (todas en la línea de Si).
    actual: índice de la figura que suena (amarilla) · pulso: tiempo del compás que se cuenta (0, 1, 2…)."""
    from .pizarra import line, circle, write, TIZA, AMARILLA, GRIS, TITLE, HAND, MUS, ease
    x0, y0, x1, y1 = box
    g = min(50, (y1 - y0) / 9)
    mid = y0 + (y1 - y0) * 0.42; bottom = mid + 2 * g
    draw_p = ease(t_scene / 0.6)
    for i in range(5):
        y = bottom - i * g
        line(d, (x0, y), (x1, y), TIZA, 4, seed + i, ease((t_scene - 0.05 * i) / 0.5))
    num, den, largo = compas(comp)
    # cifra de compás
    tx = x0 + 45
    write(layer, str(num), TITLE, g * 2.6, TIZA, tx, mid - g, draw_p)
    write(layer, str(den), TITLE, g * 2.6, TIZA, tx, mid + g, draw_p)
    ev = parse(figuras, comp)
    n_comp = 1 + figuras.count("|")
    ax0 = x0 + 120; ancho = (x1 - 20 - ax0) / n_comp
    # espaciado: cada figura ocupa un lugar según su duración, con un mínimo para que las cortas no se pisen
    peso = lambda e: 0.9 + 0.55 * e["dur"]
    pos = {}
    for c in range(n_comp):
        del_c = [e for e in ev if e["compas"] == c]
        tot = sum(peso(e) for e in del_c) or 1; acc = 0.0
        for e in del_c:
            pos[e["idx"]] = ax0 + c * ancho + 40 + acc / tot * (ancho - 70); acc += peso(e)
        if len(del_c) == 1 and del_c[0]["silencio"]:  # silencio de compás entero: centrado
            pos[del_c[0]["idx"]] = ax0 + c * ancho + ancho / 2 - 10
    def xpos(e): return pos[e["idx"]]
    def x_tiempo(c, b_inicio):  # dónde cae un tiempo del compás (para el conteo)
        del_c = [e for e in ev if e["compas"] == c]
        tb = c * largo + b_inicio
        for e in del_c:
            if e["inicio"] - 1e-6 <= tb < e["inicio"] + e["dur"] - 1e-6:
                sig = next((pos[f["idx"]] for f in del_c if f["idx"] == e["idx"] + 1), ax0 + (c + 1) * ancho - 30)
                return pos[e["idx"]] + (tb - e["inicio"]) / e["dur"] * (sig - pos[e["idx"]])
        return ax0 + c * ancho + 40 + b_inicio / largo * (ancho - 70)
    for c in range(1, n_comp + 1):  # barras de compás (la última, doble)
        bx = ax0 + c * ancho - 8
        line(d, (bx, bottom), (bx, bottom - 4 * g), TIZA, 4, seed + 20 + c, draw_p)
        if c == n_comp: line(d, (bx + 10, bottom), (bx + 10, bottom - 4 * g), TIZA, 9, seed + 30, draw_p)
    # corcheas/semicorcheas del mismo tiempo van unidas con una barra
    grupos, cur = [], []
    for e in ev:
        unible = e["fig"] in "cs" and not e["silencio"] and not e["puntillo"]
        if unible and cur and int(cur[-1]["inicio"] + 1e-6) == int(e["inicio"] + 1e-6) and cur[-1]["compas"] == e["compas"]:
            cur.append(e)
        else:
            if len(cur) > 1: grupos.append(cur)
            cur = [e] if unible else []
    if len(cur) > 1: grupos.append(cur)
    en_grupo = {e["idx"] for gr in grupos for e in gr}
    stem = 3.4 * g; rx, ry = g * 0.78, g * 0.56
    for e in ev:
        vis = ease((t_scene - 0.35 - 0.12 * e["idx"]) / 0.4)
        if vis <= 0: continue
        col = AMARILLA if (e["idx"] == actual or e["idx"] in resaltar) else TIZA
        x = xpos(e) + (rx if e["fig"] == "r" else 0)
        if e["silencio"]:
            _silencio(layer, e["fig"], g, col, x, mid, int(255 * vis))
        else:
            lleno = e["fig"] in "ncs"
            if e["fig"] == "r": w_ = rx * 1.15
            elif lleno: w_ = rx * 0.8       # cabeza llena: más chica y compacta, como en la partitura
            else: w_ = rx * 0.9
            _cabeza(d, x, mid, w_, ry * (0.82 if lleno else 0.92), col, lleno, vis, recta=e["fig"] == "r")
            if e["fig"] != "r":
                sx = x + w_ - 3
                line(d, (sx, mid), (sx, mid - stem), col, 5, seed + 70 + e["idx"], vis)
                if e["fig"] in "cs" and e["idx"] not in en_grupo:  # corchete
                    for k in range(1 if e["fig"] == "c" else 2):
                        yy = mid - stem + k * g * 0.9
                        line(d, (sx, yy), (sx + g * 1.1, yy + g * 1.3), col, 5, seed + 80 + e["idx"] + k, vis)
        if e["puntillo"]:
            circle(d, x + rx * 1.9, mid - g * 0.5, 4, 4, col, 6, seed + 90 + e["idx"], vis)
        if e["tresillo"] and (e["idx"] == 0 or not ev[e["idx"] - 1]["tresillo"] or
                              int(ev[e["idx"] - 1]["inicio"] + 1e-6) != int(e["inicio"] + 1e-6)):
            write(layer, "3", HAND, g * 1.4, col, x + g * 1.6, mid - stem - g * 1.4, alpha=int(255 * vis))
        if nombres and len(ev) <= 4 * n_comp:  # con muchas figuras, los nombres no entran
            nm = ("silencio de " if e["silencio"] else "") + NOMBRE[e["fig"]] + (" con puntillo" if e["puntillo"] else "")
            write(layer, nm, HAND, g * 1.05, col, x, bottom + g * 2.0, alpha=int(255 * vis))
    for gr in grupos:  # barras que unen
        vis = ease((t_scene - 0.35 - 0.12 * gr[-1]["idx"]) / 0.4)
        col = AMARILLA if any(e["idx"] == actual or e["idx"] in resaltar for e in gr) else TIZA
        xa, xb = xpos(gr[0]) + rx - 3, xpos(gr[-1]) + rx - 3
        n_barras = 2 if all(e["fig"] == "s" for e in gr) else 1
        for k in range(n_barras):
            yy = mid - stem + k * g * 0.7
            for o in (-3, 0, 3):
                line(d, (xa, yy + o), (xb, yy + o), col, 4, seed + 100 + gr[0]["idx"] + k, vis)
    # conteo debajo: 1 2 3 4 (en 6/8: 1 2 3 4 5 6)
    if pulso is not None or t_scene > 0.8:
        cy = bottom + g * (4.2 if nombres else 2.6)
        pasos = num if den in (4, 8) else int(largo)
        for c in range(n_comp):
            for b in range(pasos):
                bx = x_tiempo(c, b * largo / pasos)
                on = pulso is not None and pulso == (c, b)
                write(layer, str(b + 1), TITLE, g * (2.2 if on else 1.6), AMARILLA if on else GRIS, bx, cy,
                      ease((t_scene - 0.8) / 0.4))


def _silencio(layer, fig, g, col, x, mid, alpha):
    """Silencio en su lugar: el de redonda cuelga de la 4ª línea, el de blanca se apoya en la 3ª, el resto centrado."""
    from .pizarra import _text_img, MUS
    size = g * (3.0 if fig in "rb" else 3.6)
    im = _text_img(SILENCIO_GLIFO[fig], MUS, int(size), col)
    bb = im.getchannel("A").getbbox()
    if not bb: return
    l, tp, r, bt = bb
    if fig == "r": ancla, y = tp, mid - g          # arriba de la tinta pegado a la 4ª línea
    elif fig == "b": ancla, y = bt, mid            # abajo de la tinta sobre la 3ª línea
    else: ancla, y = (tp + bt) / 2, mid
    if alpha < 255:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda p: int(p * alpha / 255)))
    layer.alpha_composite(im, (int(x - (l + r) / 2), int(y - ancla)))


def _cabeza(d, x, y, rx, ry, col, llena, vis, recta=False):
    """Cabeza de nota inclinada (como en la partitura): llena para negras y corcheas, hueca para blancas y redondas."""
    if vis <= 0: return
    ang = 0 if recta else -0.35
    pts = []
    for k in range(40):
        a = 2 * np.pi * k / 40
        px, py = rx * np.cos(a), ry * np.sin(a)
        pts.append((x + px * np.cos(ang) - py * np.sin(ang), y + px * np.sin(ang) + py * np.cos(ang)))
    c = col + (int(255 * vis),)
    if llena:
        d.polygon(pts, fill=c)
    else:
        d.line(pts + [pts[0]], fill=c, width=7, joint="curve")
        # el hueco de la redonda y la blanca es más fino arriba y abajo, como la tinta real
