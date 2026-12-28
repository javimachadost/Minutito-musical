"""Serie Batería: la batería en el pentagrama (clave de percusión, dónde va cada parte, plicas y ritmos).

Cada instrumento tiene su lugar fijo en el pentagrama (escritura estándar):
  bombo: 1er espacio · tom de piso: 2º espacio · redoblante: 3er espacio · tom 2: 4ª línea · tom 1: 4º espacio
  ride: 5ª línea (con ×) · hi-hat: espacio de arriba (con ×) · crash: 1ª línea adicional de arriba (con ×)
  hi-hat con el pie: espacio de abajo (con ×)
Las manos van con la plica para arriba; los pies, para abajo.

Los sonidos se sintetizan acá mismo (sin muestras ajenas).
"""
import re
import numpy as np
from . import sonido
from .ritmo import FIG, compas, BANDERAS

# clave: (nombre, paso en el pentagrama desde la 1ª línea —0— contando líneas y espacios, cabeza)
INST = {
    "bd": ("bombo", 1, "o"), "ft": ("tom de piso", 3, "o"), "sn": ("redoblante", 5, "o"),
    "t2": ("tom 2", 6, "o"), "t1": ("tom 1", 7, "o"), "rd": ("ride", 8, "x"),
    "hh": ("hi-hat", 9, "x"), "cr": ("crash", 10, "x"), "hp": ("hi-hat (pie)", -1, "x"),
}
PIES = {"bd", "hp"}
TOKEN = re.compile(r"^(-)?(?:([a-z0-9+]+):)?([rbncs])(\.)?$")


def parse(tokens, comp="4/4"):
    """['hh+sn:c', '-n', 'bd:n', '|', …] → eventos con instrumentos, figura, inicio y duración (en negras)."""
    num, den, largo = compas(comp)
    ev, t, c, idx = [], 0.0, 0, 0
    for tok in tokens:
        if tok == "|": c += 1; t = c * largo; continue
        m = TOKEN.match(tok)
        if not m: raise ValueError(f"figura de batería desconocida: {tok}")
        rest, ins, f, dot = m.groups()
        d = FIG[f] * (1.5 if dot else 1)
        ins = [] if rest else ins.split("+")
        for i in ins:
            if i not in INST: raise ValueError(f"instrumento desconocido: {i}")
        ev.append(dict(idx=idx, insts=ins, fig=f, dur=d, inicio=t, compas=c, silencio=bool(rest), puntillo=bool(dot)))
        t += d; idx += 1
    return ev


def validar(tokens, comp):
    num, den, largo = compas(comp)
    errs, c, t = [], 0, 0.0
    for e in parse(tokens, comp):
        if e["compas"] != c:
            if abs(t - largo) > 1e-6: errs.append(f"compás {c + 1}: suma {t} y debería sumar {largo}")
            c, t = e["compas"], 0.0
        t += e["dur"]
    if abs(t - largo) > 1e-6: errs.append(f"compás {c + 1}: suma {t} y debería sumar {largo}")
    return errs


def duracion_voces(voces, comp, tempo):
    num, den, largo = compas(comp)
    n = max((1 + v.count("|")) for v in voces if v)
    return n * largo * 60.0 / tempo


# ---------- sonido ----------
SR = sonido.SR


def golpe(inst, vel=1.0):
    """Un golpe sintetizado de cada parte de la batería."""
    rng = np.random.default_rng(sum(map(ord, inst)))
    if inst == "bd":
        n = int(0.45 * SR); t = np.arange(n) / SR
        f = 48 + 70 * np.exp(-t * 28); ph = 2 * np.pi * np.cumsum(f) / SR
        y = np.sin(ph) * np.exp(-t * 7) + 0.25 * rng.normal(0, 1, n) * np.exp(-t * 120)
        y *= 0.95
    elif inst == "sn":
        n = int(0.32 * SR); t = np.arange(n) / SR
        tono = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
        ruido = sonido._bandnoise(0.32, 1500, 9000, 3)[:n] * np.exp(-t * 14)
        y = 0.45 * tono + 0.7 * ruido
    elif inst in ("t1", "t2", "ft"):
        f0 = {"t1": 200, "t2": 160, "ft": 105}[inst]
        n = int(0.6 * SR); t = np.arange(n) / SR
        f = f0 * (1 + 0.35 * np.exp(-t * 18)); ph = 2 * np.pi * np.cumsum(f) / SR
        y = np.sin(ph) * np.exp(-t * 6) + 0.15 * rng.normal(0, 1, n) * np.exp(-t * 60)
        y *= 0.8
    elif inst in ("hh", "hp"):
        dd = 0.09 if inst == "hh" else 0.06
        n = int(0.12 * SR); t = np.arange(n) / SR
        y = sonido._bandnoise(0.12, 7000, 16000, 5)[:n] * np.exp(-t / dd * 3) * (0.55 if inst == "hh" else 0.35)
    elif inst == "rd":
        n = int(1.2 * SR); t = np.arange(n) / SR
        metal = sum(np.sin(2 * np.pi * fr * t) for fr in (3150, 4270, 5340, 6810)) / 4
        y = (0.35 * metal + 0.35 * sonido._bandnoise(1.2, 4000, 12000, 7)[:n]) * np.exp(-t * 3.5)
        y += 0.3 * np.sin(2 * np.pi * 820 * t) * np.exp(-t * 30)
    elif inst == "cr":
        n = int(2.2 * SR); t = np.arange(n) / SR
        y = sonido._bandnoise(2.2, 2500, 15000, 9)[:n] * np.exp(-t * 1.6) * np.minimum(1, t / 0.004)
        y *= 0.75
    else:
        raise ValueError(inst)
    return (y * vel).astype(np.float32)


def audio(voces, comp, tempo, vueltas=1):
    """Toca las voces (manos y pies) juntas; vueltas: cuántas veces se repite el patrón."""
    num, den, largo = compas(comp)
    beat = 60.0 / tempo
    largo_total = max(1 + v.count("|") for v in voces if v) * largo
    out = np.zeros(int((largo_total * vueltas * beat + 2.5) * SR), np.float32)
    for k in range(vueltas):
        base = k * largo_total
        for v in voces:
            if not v: continue
            for e in parse(v, comp):
                if e["silencio"]: continue
                pos = (e["inicio"] % largo)
                acento = 1.0 if abs(pos) < 1e-6 else (0.85 if abs(pos - round(pos)) < 1e-6 else 0.7)
                for ins in e["insts"]:
                    vel = acento if ins in ("hh", "rd") else 1.0
                    sonido._add(out, golpe(ins, vel), (base + e["inicio"]) * beat)
    return out


def golpes_seguidos(insts, paso=0.75):
    """Para presentar las partes: cada instrumento suena una vez, uno tras otro."""
    out = np.zeros(int((paso * len(insts) + 2.5) * SR), np.float32)
    for i, ins in enumerate(insts):
        sonido._add(out, golpe(ins), i * paso)
    return out


# ---------- dibujo ----------
def _clave(d, x, bottom, g, col, vis, seed):
    """Clave de percusión: dos barras gruesas en el medio del pentagrama."""
    from .pizarra import line
    for k in (0, 1):
        xx = x + k * g * 0.75
        line(d, (xx, bottom - g * 1.0), (xx, bottom - g * 3.0), col, 11, seed + k, vis)


def _x(d, x, y, g, col, vis, seed):
    from .pizarra import line
    r = g * 0.55
    line(d, (x - r, y - r), (x + r, y + r), col, 6, seed, vis)
    line(d, (x - r, y + r), (x + r, y - r), col, 6, seed + 1, vis)


def _cabeza_inst(d, inst, x, bottom, g, col, vis, seed, llena=True):
    from .ritmo import _cabeza
    from .pizarra import line
    paso = INST[inst][1]; y = bottom - paso * g / 2
    for ls in (range(10, paso + 1, 2) if paso >= 10 else []):  # línea adicional arriba (crash)
        line(d, (x - g * 0.95, bottom - ls * g / 2), (x + g * 0.95, bottom - ls * g / 2), col, 5, seed + 40 + ls, vis)
    if INST[inst][2] == "x": _x(d, x, y, g, col, vis, seed)
    else: _cabeza(d, x, y, g * 0.62, g * 0.45, col, llena, vis)
    return y


def pentagrama(layer, d, box, t_scene, seed=70):
    """Pentagrama con clave de percusión; devuelve (x0, x1, bottom, g)."""
    from .pizarra import line, TIZA, ease
    x0, y0, x1, y1 = box
    g = min(48, (y1 - y0) / 9); mid = y0 + (y1 - y0) * 0.45; bottom = mid + 2 * g
    for i in range(5):
        line(d, (x0, bottom - i * g), (x1, bottom - i * g), TIZA, 4, seed + i, ease((t_scene - 0.05 * i) / 0.5))
    _clave(d, x0 + 40, bottom, g, TIZA, ease((t_scene - 0.3) / 0.4), seed + 10)
    return x0, x1, bottom, g


def dibujar_partes(layer, d, box, partes, visibles, actuales, t_scene, seg_t, seed=90):
    """Cada parte en su columna, con su nombre abajo. visibles: las que ya se mostraron; actuales: amarillas."""
    from .pizarra import write, line, TIZA, AMARILLA, GRIS, HAND, ease, fit
    x0, x1, bottom, g = pentagrama(layer, d, box, t_scene, seed)
    n = len(partes); xa = x0 + 140; paso = (x1 - 80 - xa) / max(1, n - 1) if n > 1 else 0
    for i, ins in enumerate(partes):
        if ins not in visibles: continue
        x = xa + i * paso if n > 1 else (x0 + x1) / 2
        nuevo = ins in actuales
        vis = ease(seg_t / 0.4) if nuevo else 1.0
        col = AMARILLA if nuevo else TIZA
        _cabeza_inst(d, ins, x, bottom, g, col, vis, seed + 20 + i * 3)
        nom = INST[ins][0]
        yl = bottom + g * (2.2 + 1.1 * (i % 2))  # nombres alternados para que no se pisen
        write(layer, nom, HAND, fit(nom, HAND, 44, paso * 1.9 if n > 1 else 400), col if nuevo else GRIS, x, yl, vis)
        line(d, (x, bottom + g * 0.6), (x, yl - g * 0.55), GRIS, 2, seed + 60 + i, vis * 0.6)


def dibujar_patron(layer, d, box, manos, pies, comp, t_scene, tb=None, resaltar=None, seed=120, contar=True):
    """Ritmo de batería a dos voces: manos con plica arriba (barras por tiempo) y pies con plica abajo.
    tb: posición del sonido en negras (para pintar lo que suena) · resaltar: 'manos', 'pies' o un instrumento."""
    from .pizarra import write, line, circle, TIZA, AMARILLA, GRIS, CELESTE, TITLE, HAND, ease
    from .ritmo import _silencio
    x0, y0, x1, y1 = box
    num, den, largo = compas(comp)
    xs0, xs1, bottom, g = pentagrama(layer, d, box, t_scene, seed)
    vis0 = ease((t_scene - 0.4) / 0.5)
    write(layer, str(num), TITLE, g * 2.6, TIZA, x0 + 165, bottom - g * 3, vis0)
    write(layer, str(den), TITLE, g * 2.6, TIZA, x0 + 165, bottom - g * 1, vis0)
    n_comp = max(1 + v.count("|") for v in (manos, pies) if v)
    ax0 = x0 + 220; total = x1 - 20 - ax0; ancho = total / n_comp
    PAD_I, PAD_F = 0.07, 0.15; util = ancho * (1 - PAD_I - PAD_F); off = g * 0.7
    def xt(c, t_in): return ax0 + c * ancho + ancho * PAD_I + t_in / largo * util + off
    for c in range(1, n_comp + 1):
        bx = ax0 + c * ancho - 8
        line(d, (bx, bottom), (bx, bottom - 4 * g), TIZA, 4, seed + 30 + c, vis0)
        if c == n_comp: line(d, (bx + 10, bottom), (bx + 10, bottom - 4 * g), TIZA, 9, seed + 40, vis0)

    def suena(e):
        return tb is not None and e["inicio"] <= tb < e["inicio"] + e["dur"]

    def color(e, voz):
        if suena(e): return AMARILLA
        if resaltar == voz or (resaltar and resaltar in e["insts"]): return CELESTE
        return TIZA

    for voz, toks in (("manos", manos), ("pies", pies)):
        if not toks: continue
        ev = parse(toks, comp); arriba = voz == "manos"
        grupos = {}
        for e in ev:
            x = xt(e["compas"], e["inicio"] - e["compas"] * largo); e["x"] = x
            col = color(e, voz); vis = vis0
            if e["silencio"]:
                mid = bottom - g * (3.2 if arriba else 0.3)  # el silencio de los pies, abajo: no pisa las notas de las manos
                _silencio(layer, e["fig"], g * 0.85, col, x, mid, int(255 * vis), d=d)
                continue
            ys = [_cabeza_inst(d, ins, x, bottom, g, col, vis, seed + 60 + e["idx"] * 7 + k, llena=e["fig"] in "ncs")
                  for k, ins in enumerate(e["insts"])]
            if e["puntillo"]:
                circle(d, x + g * 1.0, min(ys) - g * 0.3, 4, 4, col, 6, seed + 200 + e["idx"], vis)
            if e["fig"] == "r": continue
            rx = g * 0.55
            # la plica de una cruz la atraviesa entera: arranca en la punta de abajo (manos) o de arriba (pies)
            pares = sorted(zip(ys, e["insts"]))
            if arriba:
                y_lo, ins_lo = pares[-1]; y0s = y_lo + (rx if INST[ins_lo][2] == "x" else 0)
                sx = x + rx - 1; top = min(ys) - g * 3.0; line(d, (sx, y0s), (sx, top), col, 5, seed + 300 + e["idx"], vis)
                e["stem"] = (sx, top)
            else:
                y_hi, ins_hi = pares[0]; y0s = y_hi - (rx if INST[ins_hi][2] == "x" else 0)
                sx = x - rx + 1; bot = max(ys) + g * 3.0; line(d, (sx, y0s), (sx, bot), col, 5, seed + 300 + e["idx"], vis)
                e["stem"] = (sx, bot)
            if e["fig"] in BANDERAS:
                grupos.setdefault((e["compas"], int((e["inicio"] + 1e-6) // 1)), []).append(e)
        # corcheas del mismo tiempo, unidas; sueltas, con banderita
        for es in grupos.values():
            nb = BANDERAS[es[0]["fig"]]
            if len(es) == 1:
                sx, sy = es[0]["stem"]; s = 1 if arriba else -1
                for k in range(nb):
                    yy = sy + s * k * g * 0.8
                    line(d, (sx, yy), (sx + g * 1.0, yy + s * g * 1.2), color(es[0], voz), 5, seed + 400 + es[0]["idx"] + k, vis0)
                continue
            ya = min(e["stem"][1] for e in es) if arriba else max(e["stem"][1] for e in es)
            for e in es:  # alargo las plicas hasta la barra
                sx, sy = e["stem"]; line(d, (sx, sy), (sx, ya), color(e, voz), 5, seed + 500 + e["idx"], vis0)
            for k in range(nb):
                yy = ya + (k * g * 0.75 if arriba else -k * g * 0.75)
                line(d, (es[0]["stem"][0], yy), (es[-1]["stem"][0], yy), TIZA, 9, seed + 600 + es[0]["idx"] + k, vis0)
    if contar:  # 1 y 2 y …, debajo de cada tiempo y cada mitad
        cy = bottom + g * 4.4
        for c in range(n_comp):
            for k in range(int(largo * 2)):
                t_in = k * 0.5; x = xt(c, t_in)
                on = tb is not None and c * largo + t_in <= tb < c * largo + t_in + 0.5
                txt = str(k // 2 + 1) if k % 2 == 0 else "y"
                write(layer, txt, TITLE if k % 2 == 0 else HAND, g * (1.6 if k % 2 == 0 else 1.1) * (1.25 if on else 1),
                      AMARILLA if on else GRIS, x, cy, ease((t_scene - 0.8) / 0.4))
