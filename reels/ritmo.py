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

FIG = {"r": 4.0, "b": 2.0, "n": 1.0, "c": 0.5, "s": 0.25, "f": 0.125, "x": 0.0625}
NOMBRE = {"r": "redonda", "b": "blanca", "n": "negra", "c": "corchea", "s": "semicorchea", "f": "fusa", "x": "semifusa"}
SILENCIO_GLIFO = {"r": "𝄻", "b": "𝄼", "n": "𝄽", "c": "𝄾", "s": "𝄿", "f": "𝅀", "x": "𝅁"}
BANDERAS = {"c": 1, "s": 2, "f": 3, "x": 4}   # corchetes (o barras) de cada figura
# ">" acento (suena más fuerte y lleva el signo) · "~" al final: ligada a la siguiente (se toca la primera y se sostiene la suma)
TOKEN = re.compile(r"^(-)?(t3)?([rbncsfx])(\.)?(>)?(~)?$")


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
        rest, tres, f, dot, acc, lig = m.groups()
        dur = FIG[f] * (1.5 if dot else 1) * (2 / 3 if tres else 1)
        ev.append(dict(fig=f, silencio=bool(rest), puntillo=bool(dot), tresillo=bool(tres), ligada=bool(lig), acento=bool(acc),
                       inicio=t, dur=dur, compas=c, idx=idx))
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

def pulsos(comp, grupos=None):
    """Inicios (en negras, dentro del compás) de cada pulso del metrónomo.
    grupos: duraciones de cada grupo en negras (amalgama: 7/8 = 2+2+3 corcheas → [1, 1, 1.5])."""
    num, den, largo = compas(comp)
    if grupos:
        out, t = [], 0.0
        for g_ in grupos: out.append(t); t += g_
        return out
    paso = 1.5 if (den == 8 and num % 3 == 0) else 4 / den
    return [k * paso for k in range(int(round(largo / paso)))]


VEL_NIVEL = {2: 0.60, 1: 0.42, 0: 0.27, -1: 0.22}  # fuerte · semifuerte · débil · entre tiempos


def nivel_de(e, comp, niveles):
    """Nivel de acentuación natural de una figura según dónde empieza (2 fuerte, 1 semifuerte, 0 débil, -1 entre tiempos)."""
    num, den, largo = compas(comp); u = largo / len(niveles)
    pos = (e["inicio"] + 1e-9) % largo; k = pos / u
    return niveles[int(round(k))] if abs(k - round(k)) < 1e-4 and int(round(k)) < len(niveles) else -1


def audio(figuras, comp, tempo, sr=44100, nota=67, fuertes=None, grupos=None, niveles=None):
    """Metrónomo + la nota tocando el ritmo. El clic más fuerte va en los pulsos de «fuertes» (1 = el primero;
    por defecto solo el 1). Las figuras con acento («>») suenan claramente más fuertes que las demás."""
    from . import sonido
    num, den, largo = compas(comp)
    beat = 60.0 / tempo
    total = duracion(figuras, comp, tempo)
    out = np.zeros(int((total + 1.2) * sr), np.float32)
    # pulso: en compases compuestos (6/8, 9/8, 12/8) el clic va en cada negra con puntillo
    ps = pulsos(comp, grupos); fuertes = set(fuertes or [1])
    n_comp = 1 + figuras.count("|")
    for c in range(n_comp):
        if niveles:  # acentuación natural: un clic por tiempo, fuerte / semifuerte / débil
            u = largo / len(niveles)
            for k, nv in enumerate(niveles):
                sonido._add(out, click(nv, sr), (c * largo + k * u) * beat)
            continue
        for k, p_ in enumerate(ps):
            sonido._add(out, click((k + 1) in fuertes, sr), (c * largo + p_) * beat)
    ev = parse(figuras, comp)
    hay_acentos = any(e["acento"] for e in ev)
    for i, e in enumerate(ev):
        if e["silencio"] or (i > 0 and ev[i - 1]["ligada"]): continue  # la nota ligada no se vuelve a tocar
        largo_ = e["dur"]; j = i
        while ev[j]["ligada"] and j + 1 < len(ev): j += 1; largo_ += ev[j]["dur"]  # se sostiene la suma
        d = max(0.05, largo_ * beat * 0.92)
        # el Rhodes necesita al menos ~0.3 s para armarse: se genera largo y se corta a la duración real
        if hay_acentos: vel = 0.66 if e["acento"] else 0.22
        elif niveles: vel = VEL_NIVEL[nivel_de(e, comp, niveles)]
        else: vel = 0.32
        c = sonido.rhodes_chord([nota], max(0.35, d), vel=vel, strum=0)
        n_ = min(len(c), int((d + 0.03) * sr)); c = c[:n_].copy(); f_ = min(n_ // 3, int(0.025 * sr))
        if f_ > 0: c[-f_:] *= np.linspace(1, 0, f_)
        sonido._add(out, c, e["inicio"] * beat)
    return out


def click(acento=False, sr=44100):
    """Clic de madera suave. acento: True/2 = fuerte (más agudo y fuerte), 1 = semifuerte, False/0 = débil."""
    nv = 2 if acento is True else int(acento)
    n = int(0.05 * sr); t = np.arange(n) / sr
    f = {2: 1900, 1: 1600, 0: 1300}[nv]
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 90) + 0.3 * np.random.default_rng(1).standard_normal(n) * np.exp(-t * 300)
    return (y * {2: 0.24, 1: 0.17, 0: 0.10}[nv]).astype(np.float32)


# ---------------------------------------------------------------- dibujo

def dibujar(layer, d, box, figuras, comp, t_scene, actual=None, pulso=None, resaltar=(), nombres=False, seed=40, escala=1.0,
            grupos=None, niveles=None, ver_niveles=True):
    """Pentagrama con la cifra de compás y las figuras (todas en la línea de Si).
    actual: índice de la figura que suena (amarilla) · pulso: tiempo del compás que se cuenta (0, 1, 2…)."""
    from .pizarra import line, circle, write, TIZA, AMARILLA, GRIS, TITLE, HAND, MUS, ease
    x0, y0, x1, y1 = box
    g = min(50, (y1 - y0) / 9) * escala  # escala < 1: muchas figuras por compás (fusas, semifusas)
    # con el espaciado exacto, las figuras cortas quedan juntas: si no entran, se achica todo para que no se pisen
    _n, _d, _l = compas(comp); _nc = 1 + figuras.count("|")
    _util = (x1 - 20 - x0 - 120) / _nc * (1 - 0.07 - 0.17)
    _min = min(e["dur"] for e in parse(figuras, comp))
    g = max(g * 0.6, min(g, _min / _l * _util / 2.0))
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
    ax0 = x0 + 120; total_w = x1 - 20 - ax0
    # Espaciado proporcional exacto: todos los compases miden lo mismo, todos los tiempos miden lo mismo, y cada
    # figura empieza justo donde empieza su tiempo y ocupa según lo que dura. El número de cada tiempo queda
    # debajo de la figura que empieza ahí (1 donde empieza el tiempo 1).
    PAD_I, PAD_F = 0.07, 0.17   # aire al principio y al final de cada compás (fracción del compás)
    ancho = total_w / n_comp
    mstart = [ax0 + c * ancho for c in range(n_comp + 1)]
    util = ancho * (1 - PAD_I - PAD_F); off = g * 0.9
    def xt(c, t_in): return mstart[c] + ancho * PAD_I + t_in / largo * util + off
    pos = {e["idx"]: xt(e["compas"], e["inicio"] - e["compas"] * largo) for e in ev}
    def xpos(e): return pos[e["idx"]]
    def x_tiempo(c, b_inicio, paso=1.0): return xt(c, b_inicio)
    for c in range(1, n_comp + 1):  # barras de compás (la última, doble)
        bx = mstart[c] - 8
        line(d, (bx, bottom), (bx, bottom - 4 * g), TIZA, 4, seed + 20 + c, draw_p)
        if c == n_comp: line(d, (bx + 10, bottom), (bx + 10, bottom - 4 * g), TIZA, 9, seed + 30, draw_p)
    # corcheas (y más chicas) del mismo tiempo van unidas con barras; en 6/8 el tiempo es la negra con puntillo
    unidad = 1.5 if (den == 8 and num % 3 == 0) else 1.0
    if grupos:  # amalgama: las barras siguen los grupos (7/8 = 2+2+3)
        ini = pulsos(comp, grupos)
        tiempo_de = lambda e: (e["compas"], sum(1 for p_ in ini if p_ <= (e["inicio"] - e["compas"] * largo) + 1e-6))
    else:
        tiempo_de = lambda e: int((e["inicio"] + 1e-6) / unidad)
    grupos, cur = [], []
    for e in ev:
        unible = e["fig"] in "csfx" and not e["silencio"] and not e["puntillo"]
        if unible and cur and tiempo_de(cur[-1]) == tiempo_de(e) and cur[-1]["compas"] == e["compas"]:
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
        x = xpos(e)
        if e["silencio"]:
            _silencio(layer, e["fig"], g, col, x, mid, int(255 * vis), d=d)
        else:
            lleno = e["fig"] in "ncsfx"
            if e["fig"] == "r": w_ = rx * 1.15
            elif lleno: w_ = rx * 0.8       # cabeza llena: más chica y compacta, como en la partitura
            else: w_ = rx * 0.9
            _cabeza(d, x, mid, w_, ry * (0.82 if lleno else 0.92), col, lleno, vis, recta=e["fig"] == "r")
            if e["fig"] != "r":
                sx = x + w_ - 3
                line(d, (sx, mid), (sx, mid - stem), col, 5, seed + 70 + e["idx"], vis)
                if e["fig"] in BANDERAS and e["idx"] not in en_grupo:  # corchetes
                    for k in range(BANDERAS[e["fig"]]):
                        yy = mid - stem + k * g * 0.9
                        line(d, (sx, yy), (sx + g * 1.1, yy + g * 1.3), col, 5, seed + 80 + e["idx"] + k, vis)
        if e["puntillo"]:
            circle(d, x + rx * 1.9, mid - g * 0.5, 4, 4, col, 6, seed + 90 + e["idx"], vis)
        if e["acento"]:  # «>» del lado de la cabeza (abajo, porque las plicas van para arriba), fuera del pentagrama
            ay = bottom + g * 1.0; aw, ah = g * 0.75, g * 0.38
            line(d, (x - aw, ay - ah), (x + aw, ay), AMARILLA if col == AMARILLA else TIZA, 5, seed + 95 + e["idx"], vis)
            line(d, (x + aw, ay), (x - aw, ay + ah), AMARILLA if col == AMARILLA else TIZA, 5, seed + 96 + e["idx"], vis)
        if e["tresillo"] and (e["idx"] == 0 or not ev[e["idx"] - 1]["tresillo"] or
                              int(ev[e["idx"] - 1]["inicio"] + 1e-6) != int(e["inicio"] + 1e-6)):
            write(layer, "3", HAND, g * 1.4, col, x + g * 1.6, mid - stem - g * 1.4, alpha=int(255 * vis))
        if nombres and len(ev) <= 4 * n_comp:  # con muchas figuras, los nombres no entran
            # el silencio se nombra solo «silencio» (el título ya dice de qué figura): el nombre largo se pisaba
            nm = "silencio" if e["silencio"] else NOMBRE[e["fig"]] + (" con puntillo" if e["puntillo"] else "")
            write(layer, nm, HAND, g * 1.05, col, x, bottom + g * 2.0, alpha=int(255 * vis))
    for gr in grupos:  # barras que unen
        vis = ease((t_scene - 0.35 - 0.12 * gr[-1]["idx"]) / 0.4)
        col = AMARILLA if any(e["idx"] == actual or e["idx"] in resaltar for e in gr) else TIZA
        xa, xb = xpos(gr[0]) + rx * 0.8 - 3, xpos(gr[-1]) + rx * 0.8 - 3  # justo en las plicas
        n_barras = min(BANDERAS[e["fig"]] for e in gr)
        for k in range(n_barras):
            yy = mid - stem + k * g * 0.7
            for o in (-3, 0, 3):
                line(d, (xa, yy + o), (xb, yy + o), col, 4, seed + 100 + gr[0]["idx"] + k, vis)
    # ligaduras: un arco debajo de las cabezas, de una nota a la siguiente
    for i, e in enumerate(ev):
        if not e["ligada"] or i + 1 >= len(ev): continue
        vis = ease((t_scene - 0.35 - 0.12 * ev[i + 1]["idx"]) / 0.4)
        if vis <= 0: continue
        col = AMARILLA if any(k in resaltar or k == actual for k in (e["idx"], ev[i + 1]["idx"])) else TIZA
        xa = xpos(e) + rx * 0.6; xb = xpos(ev[i + 1]) - rx * 0.6
        ya = mid + ry + g * 0.35
        pts = [(xa + (xb - xa) * k / 30, ya + g * 0.7 * np.sin(np.pi * k / 30)) for k in range(31)]
        d.line(pts, fill=col + (int(255 * vis),), width=6, joint="curve")
    # conteo debajo: 1 2 3 4 (en 6/8: 1 2 3 4 5 6)
    if pulso is not None or t_scene > 0.8:
        cy = bottom + g * (4.2 if nombres else (3.2 if any(e["acento"] for e in ev) else 2.6))
        pasos = num if den in (4, 8) else int(largo)
        fz = min(1.0, 9 / (pasos * n_comp))  # muchos tiempos en poco lugar: números más chicos para que no se peguen
        for c in range(n_comp):
            for b in range(pasos):
                bx = x_tiempo(c, b * largo / pasos, largo / pasos)
                on = pulso is not None and pulso == (c, b)
                write(layer, str(b + 1), TITLE, g * (2.2 if on else 1.6) * fz, AMARILLA if on else GRIS, bx, cy,
                      ease((t_scene - 0.8) / 0.4))
                if niveles and ver_niveles and len(niveles) == pasos:  # acentuación natural debajo de cada tiempo
                    nv = niveles[b]; et = {2: "F", 1: "sf", 0: "d"}[nv]
                    write(layer, et, HAND, g * (1.5 if nv == 2 else 1.25) * fz, (AMARILLA if on else (TIZA if nv else GRIS)), bx,
                          cy + g * 2.0, ease((t_scene - 1.0) / 0.4))


def _silencio(layer, fig, g, col, x, mid, alpha, d=None, linea=False):
    """Silencio en su lugar. El de redonda y el de blanca son un rectángulo lleno (no un dibujo con sombrero):
    el de redonda cuelga por debajo de la 4ª línea y el de blanca se apoya por encima de la 3ª. La línea es la del
    pentagrama; fuera del pentagrama (linea=True) se dibuja un pedacito de línea. El resto, con su signo."""
    from .pizarra import _text_img, MUS
    if fig in "rb" and d is not None:
        w, h = g * 0.75, g * 0.5
        ly = mid if linea else (mid - g if fig == "r" else mid)   # la línea que toca: 4ª (redonda) o 3ª (blanca); suelto, la propia
        y_a, y_b = (ly, ly + h) if fig == "r" else (ly - h, ly)
        d.rectangle((x - w, y_a, x + w, y_b), fill=col + (alpha,))
        if linea:
            d.line((x - w * 1.7, ly, x + w * 1.7, ly), fill=col + (alpha,), width=4)
        return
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


def figura_sola(layer, d, x, mid, g, fig, silencio, col, vis, seed=600):
    """Una figura o un silencio suelto, sin pentagrama (para listas): mid es la altura de la cabeza."""
    from .pizarra import line
    if vis <= 0: return
    if silencio:
        _silencio(layer, fig, g, col, x, mid, int(255 * vis), d=d, linea=True); return
    rx, ry = g * 0.78, g * 0.56; lleno = fig in "ncsfx"
    w_ = rx * 1.15 if fig == "r" else rx * (0.8 if lleno else 0.9)
    _cabeza(d, x, mid, w_, ry * (0.82 if lleno else 0.92), col, lleno, vis, recta=fig == "r")
    if fig != "r":
        sx = x + w_ - 3; stem = 3.0 * g
        line(d, (sx, mid), (sx, mid - stem), col, 5, seed, vis)
        for k in range(BANDERAS.get(fig, 0)):
            yy = mid - stem + k * g * 0.9
            line(d, (sx, yy), (sx + g * 1.1, yy + g * 1.3), col, 5, seed + 1 + k, vis)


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
