"""Serie Lectura: leer una melodía escrita (notas y figuras dentro de su compás) a tempo.

Cada ejercicio es una melodía corta de 4 compases en dos renglones de 2 compases. Se toca dos veces:
  1) "leelo vos": solo el metrónomo y una línea que avanza a tempo (el que mira lee, canta o toca);
  2) "escuchalo": suena la melodía y aparece el nombre de cada nota, para comprobar.
Antes de cada pasada, un compás de cuenta (clics).

Figuras: r (redonda), b (blanca), n (negra), c (corchea); "." = puntillo; "-" adelante = silencio.
Notas: "C4:n", "E4:b.", "-n" (silencio de negra), "|" = barra de compás.
Todos los compases miden lo mismo y cada figura ocupa un lugar proporcional a lo que dura (regla de los vídeos rítmicos).
"""
import re
import numpy as np
from .theory import Note, parse_note, LETTERS
from .ritmo import FIG, compas, click

TOKEN = re.compile(r"^(-)?(?:([A-G][#b]?\d):)?([rbnc])(\.)?$")
POR_RENGLON = 2   # compases por renglón (en 2/4, que son la mitad de largos, van 4)


def por_renglon(comp):
    return 4 if compas(comp)[2] <= 2 else POR_RENGLON


def parse(tokens, comp):
    num, den, largo = compas(comp)
    ev, t, c = [], 0.0, 0
    for tok in tokens:
        if tok == "|": c += 1; t = c * largo; continue
        m = TOKEN.match(tok)
        if not m: raise ValueError(f"figura de lectura desconocida: {tok}")
        rest, nota, f, dot = m.groups()
        if not rest and not nota: raise ValueError(f"falta la nota: {tok}")
        d = FIG[f] * (1.5 if dot else 1)
        ev.append(dict(idx=len(ev), nota=nota, fig=f, dur=d, inicio=t, compas=c, silencio=bool(rest), puntillo=bool(dot)))
        t += d
    return ev


def validar(tokens, comp):
    num, den, largo = compas(comp)
    tot = {}
    for e in parse(tokens, comp): tot[e["compas"]] = tot.get(e["compas"], 0) + e["dur"]
    return [f"compás {c + 1}: suma {v} y debería sumar {largo}" for c, v in sorted(tot.items()) if abs(v - largo) > 1e-6]


def n_compases(tokens):
    return 1 + tokens.count("|")


def tiempos(sc):
    """(segundos por tiempo, compases, duración de la cuenta, duración de una pasada sin cuenta)."""
    num, den, largo = compas(sc["compas"])
    beat = 60.0 / sc["tempo"] * (4 / den if den != 8 else 0.5)  # el tempo va en la figura del denominador
    nc = n_compases(sc["melodia"])
    return beat, nc, largo * beat, nc * largo * beat


def audio(sc, escuchar):
    """Una pasada: compás de cuenta + (metrónomo solo | melodía con metrónomo suave)."""
    from . import sonido
    SR = sonido.SR
    num, den, largo = compas(sc["compas"])
    beat, nc, cuenta, pasada = tiempos(sc)
    paso = 60.0 / sc["tempo"] * (4 / den)  # duración de la figura del denominador
    n_clics = int(round(largo * (1 if den != 8 else 2) / (1 if den != 8 else 1)))
    out = np.zeros(int((cuenta + pasada + 2.0) * SR), np.float32)
    total_clics = int(round((cuenta + pasada) / paso))
    por_compas = int(round(cuenta / paso))
    for k in range(total_clics):
        fuerte = k % por_compas == 0
        g_ = 1.5 if k < por_compas else (1.1 if escuchar else 1.4)  # que el metrónomo se oiga bien, también con la melodía
        sonido._add(out, click(fuerte) * g_, k * paso)
    if escuchar:
        for e in parse(sc["melodia"], sc["compas"]):
            if e["silencio"]: continue
            dur = e["dur"] * beat
            y = sonido.rhodes(Note(*parse_note(e["nota"])).midi, d=max(0.35, dur * 0.95) + 0.4, vel=0.55)
            sonido._add(out, y, cuenta + e["inicio"] * beat)
    return out


def dibujar(layer, d, sc, seg, seg_t, t_scene):
    """seg: None (solo la partitura) o dict(modo='leer'|'escuchar')."""
    from .pizarra import staff, write, line, circle, TIZA, AMARILLA, GRIS, TITLE, HAND, ease, BASE_CLAVE, W
    from .ritmo import _silencio, BANDERAS
    num, den, largo = compas(sc["compas"])
    beat, nc, cuenta, pasada = tiempos(sc)
    ev = parse(sc["melodia"], sc["compas"])
    ref = BASE_CLAVE.get(sc.get("clave", "sol"))
    tb = None  # posición del sonido en tiempos (desde el principio de la melodía)
    if seg and seg_t >= cuenta: tb = (seg_t - cuenta) / beat
    contando = seg and seg_t < cuenta
    PR = por_renglon(sc["compas"])
    renglones = (nc + PR - 1) // PR
    alto = 250  # pentagrama un poco más chico que el de las explicaciones, para leer de corrido
    # espaciado como en una partitura: cada figura ocupa más lugar cuanto más dura, pero no en proporción exacta
    # (las corcheas necesitan aire para no pisarse); todos los compases miden lo mismo
    pos_rel = {}
    for c in range(nc):
        es = [e for e in ev if e["compas"] == c]
        ws = [max(0.5, e["dur"]) ** 0.6 for e in es]; tot = sum(ws); acc = 0
        for e, w_ in zip(es, ws): pos_rel[e["idx"]] = (acc / tot, (acc + w_) / tot); acc += w_
    global ULTIMO
    ULTIMO = dict(g=None, notas=[], barras=[])
    for rg in range(renglones):
        y0 = 600 + rg * (alto + 70)
        izq, bottom, g, _ = staff(layer, d, (50, y0, 1030, y0 + alto), None, {}, [], AMARILLA, t_scene - 0.15 * rg,
                                  seed=21 + rg * 9, clave=sc.get("clave", "sol"))
        al0 = ease((t_scene - 0.5 - 0.15 * rg) / 0.4)
        x_ini = izq + g * 0.3
        if rg == 0:  # cifra de compás solo en el primer renglón
            write(layer, str(num), TITLE, g * 2.3, TIZA, x_ini + g * 0.6, bottom - 3 * g, alpha=int(255 * al0))
            write(layer, str(den), TITLE, g * 2.3, TIZA, x_ini + g * 0.6, bottom - 1 * g, alpha=int(255 * al0))
            x_ini += g * 1.8
        fin = 1030 - g * 0.2
        cs = list(range(rg * PR, min(nc, (rg + 1) * PR)))
        M = (fin - x_ini) / PR
        # aire antes y después de cada barra, en proporción a la figura (cabeza + línea adicional): nada toca la barra
        PAD_I, PAD_F = max(0.10, g * 1.8 / M), max(0.06, g * 1.5 / M)
        def xf(c, f): return x_ini + (c - rg * PR) * M + M * PAD_I + f * M * (1 - PAD_I - PAD_F)
        def xe(e): return xf(e["compas"], pos_rel[e["idx"]][0])
        for j, c in enumerate(cs):  # barras
            bx = x_ini + (j + 1) * M; ULTIMO['barras'].append((rg, bx)); ULTIMO['g'] = g
            if c == nc - 1:  # doble barra final
                line(d, (bx - g * 0.55, bottom), (bx - g * 0.55, bottom - 4 * g), TIZA, 4, 300 + c, al0)
                d.rectangle((bx - g * 0.3, bottom - 4 * g, bx, bottom), fill=TIZA + (int(235 * al0),))
            else:
                line(d, (bx, bottom), (bx, bottom - 4 * g), TIZA, 4, 300 + c, al0)
        # la línea que avanza (amarilla) mientras se lee o se escucha
        # recorrido continuo: pasa por cada figura en el momento en que empieza y sigue de largo por las barras
        # de compás sin saltar; al final del renglón llega justo antes de la barra
        if tb is not None and 0 <= tb < nc * largo and int(tb // largo) in cs:
            es_r = [e for e in ev if e["compas"] in cs]
            ts = [e["inicio"] for e in es_r] + [(cs[-1] + 1) * largo]
            xs = [xe(e) - g * 0.9 for e in es_r] + [x_ini + len(cs) * M - g * 0.7]
            x = float(np.interp(tb, ts, xs))
            line(d, (x, bottom - 5.6 * g), (x, bottom + 1.6 * g), AMARILLA, 5, 7, 0.85)
        grupos = {}
        for e in ev:
            if e["compas"] not in cs: continue
            x = xe(e); e["x"] = x; ULTIMO["notas"].append((rg, x, e))
            on = tb is not None and e["inicio"] <= tb < e["inicio"] + e["dur"]
            col = AMARILLA if on else TIZA
            al = al0
            if e["silencio"]:
                _silencio(layer, e["fig"], g * 0.85, col, x, bottom - 2 * g, int(255 * al), d=d)
                continue
            n = Note(*parse_note(e["nota"]))
            rel = LETTERS.index(n.letter) + 7 * ((n.midi - n.acc) // 12 - 1) - ref; y = bottom - rel * g / 2
            e["y"], e["rel"] = y, rel
            for ls in (range(-2, rel - 1, -2) if rel <= -2 else []):
                yy = bottom - ls * g / 2; line(d, (x - g * 1.0, yy), (x + g * 1.0, yy), TIZA, 5, 50 + e["idx"], 1.0, int(255 * al))
            for ls in (range(10, rel + 1, 2) if rel >= 10 else []):
                yy = bottom - ls * g / 2; line(d, (x - g * 1.0, yy), (x + g * 1.0, yy), TIZA, 5, 60 + e["idx"], 1.0, int(255 * al))
            rx, ry = g * 0.66, g * 0.48
            if e["fig"] in "nc":
                d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=col + (int(240 * al),))
            else:
                circle(d, x, y, rx, ry, col, 8, 90 + e["idx"], 1.0, int(255 * al))
            if e["puntillo"]:
                py = y - (g * 0.25 if rel % 2 == 0 else 0)  # en una línea, el puntillo sube al espacio
                d.ellipse((x + rx + g * 0.6 - 5, py - 5, x + rx + g * 0.6 + 5, py + 5), fill=col + (int(240 * al),))
            if e["fig"] == "c":  # las corcheas se dibujan después: la plica depende de si van solas o de a dos
                grupos.setdefault((e["compas"], int((e["inicio"] - e["compas"] * largo + 1e-6) // 1)), []).append(e)
            elif e["fig"] != "r":
                arriba = rel < 4; e["arriba"] = arriba
                largo_p = 3.5 * g
                if arriba: sx, sy = x + rx - 3, y - largo_p
                else: sx, sy = x - rx + 3, y + largo_p
                line(d, (sx, y), (sx, sy), col, 5, 100 + e["idx"], 1.0, int(255 * al))
                e["stem"] = (sx, sy)
            # el nombre de la nota, cuando se escucha (y queda)
            if seg and seg.get("modo") == "escuchar" and tb is not None and tb >= e["inicio"]:
                write(layer, n.es, HAND, g * 0.95, AMARILLA if on else GRIS, x, bottom + g * 2.6 + (g * 0.9 if rel <= -2 else 0),
                      ease((tb - e["inicio"]) * beat / 0.15))
        for es in grupos.values():  # corcheas: dos del mismo tiempo se unen con una barra; sola, plica con banderita
            rx = g * 0.66
            arriba = sum(e["rel"] for e in es) / len(es) < 4  # todo el grupo hacia el mismo lado
            xs = [(e["x"] + rx - 3) if arriba else (e["x"] - rx + 3) for e in es]
            ys = [e["y"] for e in es]
            yb = (min(ys) - 3.4 * g) if arriba else (max(ys) + 3.4 * g)
            for e, sx in zip(es, xs):
                on = tb is not None and e["inicio"] <= tb < e["inicio"] + e["dur"]
                line(d, (sx, e["y"]), (sx, yb), AMARILLA if on else TIZA, 5, 500 + e["idx"], 1.0, int(255 * al0))
            if len(es) == 1:
                s_ = 1 if arriba else -1
                line(d, (xs[0], yb), (xs[0] + g * 0.9, yb + s_ * g * 1.2), TIZA, 6, 400 + es[0]["idx"], 1.0, int(255 * al0))
            else:
                h = g * 0.42  # la barra: un trazo grueso y parejo
                y0b, y1b = (yb, yb + h) if arriba else (yb - h, yb)
                d.polygon([(xs[0], y0b), (xs[-1], y0b), (xs[-1], y1b), (xs[0], y1b)], fill=TIZA + (int(235 * al0),))
    # la cuenta antes de cada pasada: 1, 2, 3, 4 grandes
    if contando:
        paso = 60.0 / sc["tempo"] * (4 / den)
        k = int(seg_t // paso)
        write(layer, str(k + 1), TITLE, 120, AMARILLA, W / 2, 470, ease((seg_t - k * paso) / 0.1))
