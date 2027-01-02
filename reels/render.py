"""Convierte un guion (JSON) en un Reel vertical 1080x1920 con voz, acordes sonando y subtítulos.

Formato del guion: ver reels/schema.md.
"""
import os, subprocess, json, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import soundfile as sf

from .theory import Chord, diff_notes, NATURAL, ES, expand_say, parse_note, has_octave, \
    AFINACIONES, instrumento_de, verificar_congruencia, nombre_midi
from . import voice

W, H, FPS, SR = 1080, 1920, 30, 44100

def _ffmpeg():
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe: return exe
    import imageio_ffmpeg  # pip install imageio-ffmpeg (trae ffmpeg incluido)
    return imageio_ffmpeg.get_ffmpeg_exe()
FFMPEG = _ffmpeg()
ROOT = os.path.join(os.path.dirname(__file__), "..")
FD = os.path.join(ROOT, "assets", "fonts")

BG = (14, 16, 22); FG = (240, 238, 232); MUTED = (140, 146, 160)
ACC = (245, 197, 66); DIFF = (64, 200, 190); WHITEK = (236, 234, 228); BLACKK = (28, 30, 36)

_fc = {}
def F(name, size):
    k = (name, size)
    if k not in _fc: _fc[k] = ImageFont.truetype(os.path.join(FD, name), size)
    return _fc[k]
BLACK, SEMI, BOLD, DJ = "InterDisplay-Black.otf", "Inter-SemiBold.otf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf"

PC_NAME = {0: "Do", 1: "Do♯", 2: "Re", 3: "Mi♭", 4: "Mi", 5: "Fa", 6: "Fa♯", 7: "Sol", 8: "La♭", 9: "La", 10: "Si♭", 11: "Si"}

# ---------------- texto con símbolos (♭ ♯ 𝄫 no existen en Inter) ----------------
SPECIAL = set("♭♯𝄫𝄪")
def parts(s, font):
    out, buf = [], ""
    for ch in s:
        if ch in SPECIAL:
            if buf: out.append((buf, font)); buf = ""
            out.append((ch, F(DJ, int(font.size * 0.95))))
        else: buf += ch
    if buf: out.append((buf, font))
    return out
def tlen(d, s, font): return sum(d.textlength(t, font=f) for t, f in parts(s, font))
def rtext(d, xy, s, font, fill):
    x, y = xy
    for t, f in parts(s, font):
        d.text((x, y), t, font=f, fill=fill); x += d.textlength(t, font=f)
def ctext(d, y, s, font, fill, x=W / 2):
    rtext(d, (x - tlen(d, s, font) / 2, y), s, font, fill)
def fit_font(d, s, name, size, maxw):
    while size > 40 and tlen(d, s, F(name, size)) > maxw: size -= 6
    return F(name, size)
def mix(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3

def wrap(d, s, font, maxw):
    out = []
    for para in s.split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if tlen(d, t, font) <= maxw: line = t
            else: out.append(line); line = w
        out.append(line)
    return out

# ---------------- síntesis de piano ----------------
def note_audio(m, dur, vel):
    f = 440 * 2 ** ((m - 69) / 12); t = np.arange(int(dur * SR)) / SR
    env = np.minimum(t / 0.006, 1) * np.exp(-t * 1.6)
    s = sum(a * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (h - 1) * 1.2)
            for h, a in [(1, 1), (2, .45), (3, .22), (4, .12), (5, .06)])
    rel = np.ones_like(t); r = int(0.25 * SR); rel[-r:] = np.linspace(1, 0, r)
    return (s * env * rel * vel).astype(np.float32)
def chord_audio(ms, dur, vel=0.32, strum=0.018):
    """Los acordes de ejemplo suenan con el mismo Rhodes de la intro (TECLADO=piano para el sonido anterior)."""
    if os.environ.get("TECLADO", "rhodes") == "rhodes":
        from . import sonido
        return sonido.rhodes_chord(list(ms), dur + 0.4, vel=vel * 0.9 / max(1, len(ms) / 4), strum=strum)
    out = np.zeros(int((dur + strum * len(ms)) * SR), np.float32)
    for i, m in enumerate(ms):
        n = note_audio(m, dur, vel / max(1, len(ms) / 4)); o = int(i * strum * SR); out[o:o + len(n)] += n
    return out

def sonar(ms, dur, melodico=False, vel=0.32):
    """Acorde (notas juntas) o, en escenas de distancias ("melodico": true), una nota y después la otra."""
    if not melodico or len(ms) < 2: return chord_audio(ms, dur, vel=vel)
    out = np.zeros(int((dur + 0.6) * SR), np.float32)
    ambos = melodico == "ambos"  # primero una tras otra y después juntas
    tramo = dur * 0.55 if ambos else dur
    paso = min(0.55, tramo / (len(ms) + 0.6))
    # en el orden escrito: así un intervalo bajando (Sol → Do) suena bajando
    for i, m in enumerate(ms if melodico == "orden" else sorted(ms)):
        c = chord_audio([m], paso * 1.8, vel=vel * 1.6); o = int(i * paso * SR)
        n = min(len(c), len(out) - o); out[o:o + n] += c[:n]
    if ambos:
        t0 = len(ms) * paso + 0.2
        c = chord_audio(ms, max(0.8, dur - t0), vel=vel); o = int(t0 * SR)
        n = min(len(c), len(out) - o)
        if n > 0: out[o:o + n] += c[:n]
    return out

# ---------------- compilar el guion ----------------
def compile_spec(spec):
    """Resuelve acordes, notas a decir, teclas y sonidos. Devuelve escenas listas para dibujar."""
    spec = json.loads(json.dumps(spec))
    for sc in spec["scenes"]:  # {Cmaj7} -> "[Do] séptima mayor"
        for g in sc["segs"]:
            if "say" in g and g["say"]: g["say"] = expand_say(g["say"])
    scenes = []
    for sc in spec["scenes"]:
        t = sc["type"]; out = dict(sc); segs = []
        if t == "chord":
            ch = Chord(sc["symbol"]); cmp_ = Chord(sc["compare_to"]) if sc.get("compare_to") else None
            if sc.get("octava"): ch.con_octava()  # la fundamental repetida arriba, como se toca en la guitarra
            inst = instrumento_de(sc)
            if inst and sc.get("forma"):  # el acorde suena a la altura de la forma: la raíz en esa cuerda y traste
                raiz = AFINACIONES[inst][sc["forma"]["cuerda"] - 1] + sc["forma"]["traste"]
                if (raiz - ch.root.midi) % 12:
                    raise ValueError(f"{sc['symbol']}: en la cuerda {sc['forma']['cuerda']}, traste {sc['forma']['traste']} "
                                     f"está {nombre_midi(raiz)}, no la raíz del acorde.")
                ch.octavas((raiz - ch.root.midi) // 12)
            out["chord"] = ch
            for g in sc["segs"]:
                r = {}
                if g.get("notes"):
                    r.update(say=ch.say_notes(), cap=ch.cap_notes(), keys=ch.midi,
                             diff=diff_notes(ch, cmp_) if cmp_ else [])
                else:
                    show = g.get("show", "none")
                    if show == "chord": r.update(keys=ch.midi, diff=diff_notes(ch, cmp_) if cmp_ else [])
                    elif show == "compare" and cmp_: r.update(keys=cmp_.midi)
                    if g.get("play"):
                        p = Chord(g["play"]) if isinstance(g["play"], str) else ch
                        r.update(sound=p.midi)
                        if g.get("dur"): r["dur"] = g["dur"]  # cuánto suena (p. ej. el power chord más largo)
                        if sc.get("timbre"): r["timbre"] = sc["timbre"]  # p. ej. "guitarra_distorsion"
                        if "keys" not in r: r.update(keys=p.midi, diff=diff_notes(p, cmp_) if cmp_ and p is ch else [])
                    if g.get("repetir_bajo") and ch.bass:  # inversión con el bajo repetido arriba (opcional): Mi Sol Do Mi
                        b = ch.bass.midi
                        while b <= max(ch.midi): b += 12
                        ms = ch.midi + [b]
                        r.update(keys=ms, diff=[])
                        if g.get("play") or g.get("tocar"): r["sound"] = ms
                    if g.get("sin_repetir") and ch.bass:  # la nota del bajo no se repite arriba (C/E sin el Mi de arriba)
                        ms = [ch.bass.midi] + [n.midi for n in ch.notes if n.midi % 12 != ch.bass.midi % 12]
                        r.update(keys=ms, diff=[])
                        if g.get("play") or g.get("tocar"): r["sound"] = ms
                    if "say" in g: r.update(say=g["say"], cap=g.get("cap", ""))
                segs.append(r)
            allk = ch.midi + (cmp_.midi if cmp_ else [])
            out["range"] = kb_range(allk)
        elif t == "grid":
            if sc.get("octava") is not None:  # acordes que suben: el primero en esa octava y cada uno arriba del anterior
                o, prev = sc["octava"], None
                for it in sc["items"]:
                    if not it.get("chord"): continue
                    rm = Chord(it["chord"], o).root.midi
                    if prev is not None and rm <= prev: o += 1; rm += 12
                    it["octava"] = o; prev = rm
            # "play_items": [0, 1, 2, 3] -> cada acorde suena en secuencia mientras se ilumina
            expanded = []
            for g in sc["segs"]:
                if g.get("play_items") is not None:
                    for k, it in enumerate(g["play_items"]):
                        cap_ = g["caps"][k] if g.get("caps") else (g.get("cap", "") if k == 0 else "")
                        e_ = dict(item=it, play=True, dur=g.get("dur", 1.1), cap=cap_)
                        fondo_ = g.get("fondo", sc.get("fondo"))  # acorde sostenido debajo de la escala (el color del modo)
                        if fondo_ and k == 0: e_["fondo"] = fondo_; e_["fondo_dur"] = len(g["play_items"]) * g.get("dur", 1.1)
                        expanded.append(e_)
                else:
                    expanded.append(g)
            acc_escena = []  # con «acumular», lo escrito en frases anteriores de la misma escena queda en la pizarra
            for g in expanded:
                if g.get("items"):  # una frase que recorre varias casillas: se iluminan una tras otra
                    r = dict(say=g.get("say"), cap=g.get("cap", ""), item=g["items"][0], items=list(g["items"]), pausa=g.get("pausa", 0))
                    if r["say"] and "@" in r["say"]:
                        # «@» marca dónde empieza cada casilla en la frase: el círculo aparece cuando se nombra
                        # (momento estimado por la proporción de texto ya dicho, con los cifrados ya leídos en voz)
                        partes_ = r["say"].split("@"); r["say"] = "".join(partes_)
                        largo_ = len(expand_say(r["say"])) or 1
                        r["momentos"] = [len(expand_say("".join(partes_[:k + 1]))) / largo_ for k in range(len(partes_) - 1)]
                    if g.get("espaciar"): r["espaciar"] = g["espaciar"]
                    r["keys_seq"] = [notes_midi(sc["items"][i]["notes"]) if sc["items"][i].get("notes")
                                     else ([parse_note(sc["items"][i]["note"])[2]]
                                           if sc["items"][i].get("note") else Chord(sc["items"][i]["chord"], sc["items"][i].get("octava", 4)).midi if sc["items"][i].get("chord") else [])
                                     for i in g["items"]]
                    r["keys"] = sorted({m for ks in r["keys_seq"] for m in ks})
                    if r.get("say"): r["unders"] = [ks or None for ks in r["keys_seq"]]  # cada casilla suena al nombrarla
                    if sc.get("acumular"):  # en la pizarra las notas se van sumando; suena solo la nueva
                        acc_ = list(acc_escena)
                        for j, ks in enumerate(r["keys_seq"]):
                            acc_ = acc_ + [m for m in ks if m not in acc_]; r["keys_seq"][j] = list(acc_)
                        acc_escena = acc_
                    segs.append(r); continue
                r = dict(say=g.get("say"), cap=g.get("cap", ""), item=g.get("item", -1))
                if g.get("play"): r["dur"] = g.get("dur", 1.5)
                if g.get("marcar") is not None: r["marcar"] = g["marcar"]  # desafío: círculo en la correcta, cruces en las otras

                if g.get("fondo"): r["fondo"] = Chord(g["fondo"], 3).midi; r["fondo_dur"] = g["fondo_dur"]
                if r["item"] >= 0 and sc["items"][r["item"]].get("notes"):  # casilla con sus notas (intervalos)
                    r["keys"] = notes_midi(sc["items"][r["item"]]["notes"])
                    if g.get("play"):
                        r["sound"] = list(r["keys"])
                        if sc.get("timbre"): r["timbre"] = sc["timbre"]
                    elif r.get("say") and not g.get("mudo"): r["under"] = r["keys"]  # suena suave mientras se nombra
                    medio = sc["items"][r["item"]].get("medio")  # tecla negra entre las dos notas: se marca de otro color
                    if g.get("play"): r["sonando"] = list(r["keys"])  # las notas que suenan se pintan de amarillo
                    if medio and not g.get("play"):  # solo mientras se la menciona
                        mm = parse_note(medio)[2]
                        while mm < min(r["keys"]): mm += 12
                        r["keys"] = sorted(r["keys"] + [mm]); r["diff"] = [mm]
                elif r["item"] >= 0 and sc.get("acumular"):  # las notas se van sumando (1, 1+3, 1+3+5)
                    ks = []
                    for it in sc["items"][:r["item"] + 1]:
                        if it.get("note"): ks.append(parse_note(it["note"])[2])
                    r["keys"] = ks
                elif r["item"] >= 0 and sc["items"][r["item"]].get("notes"):
                    r["keys"] = notes_midi(sc["items"][r["item"]]["notes"])
                    if g.get("play"): r["sound"] = r["keys"]
                elif r["item"] >= 0:
                    it = sc["items"][r["item"]]
                    if it.get("chord"):
                        r["keys"] = Chord(it["chord"], it.get("octava", 4)).midi
                        if g.get("play"): r["sound"] = Chord(it["chord"], it.get("octava", 4)).midi
                    elif it.get("note"):
                        r["keys"] = [parse_note(it["note"])[2]]
                        if g.get("play"):
                            r["sound"] = r["keys"]
                            if sc.get("timbre"): r["timbre"] = sc["timbre"]
                it_ = sc["items"][r["item"]] if 0 <= r["item"] < len(sc["items"]) else {}
                if g.get("play") and it_.get("melodia"):
                    # el comienzo de una canción, escrito con sus figuras (reels/lectura.py): primero suena la melodía
                    # (cada nota se pinta de celeste mientras suena) y después, con un círculo rojo, el intervalo
                    # que hay que recordar, dos veces
                    from . import lectura as lec_
                    ev_ = lec_.parse(it_["melodia"], it_.get("compas", "4/4"))
                    beat_ = 60 / it_.get("tempo", 100) * (4 / lec_.compas(it_.get("compas", "4/4"))[1])
                    from .theory import Note as Note_
                    mel = [(None if e_["silencio"] else Note_(*parse_note(e_["nota"])).midi, e_["dur"] * beat_) for e_ in ev_]
                    notas_ = [m for m, _ in mel if m is not None]
                    r["melodia"] = mel; r["keys"] = sorted(set(notas_)); r["beat"] = beat_
                    r["dur"] = sum(d_ for _, d_ in mel) + 0.6
                    segs.append(r)
                    i_, j_ = it_.get("marcar", [0, 1])
                    a_, b_ = notas_[i_], notas_[j_]
                    r = dict(cap=g.get("cap_intervalo", "El intervalo, dos veces"), item=r["item"], keys=sorted({a_, b_}),
                             sound=[a_, b_], melodia=[(a_, 0.6), (b_, 1.0), (a_, 0.6), (b_, 1.2)], marcar_notas=[i_, j_], intervalo=True)
                    r["dur"] = 4.4
                if r.get("say") is None: r.pop("say", None)
                segs.append(r)
            ks = [k for g in segs for k in g.get("keys", [])]
            out["range"] = kb_range(ks or [60])
        elif t == "ritmo":  # serie Ritmo: figuras y compases (reels/ritmo.py)
            from . import ritmo
            for g in sc["segs"]:
                r = dict(say=g.get("say"), cap=g.get("cap", ""), resaltar=list(g.get("resaltar", [])))
                if g.get("tocar"):
                    r["ritmo"] = True
                    r["dur"] = ritmo.duracion(sc["figuras"], sc.get("compas", "4/4"), sc.get("tempo", 80)) + 0.6
                if r["say"] is None: del r["say"]
                segs.append(r)
        elif t == "lectura":  # serie Lectura (reels/lectura.py): leer una melodía a tempo, después escucharla
            from . import lectura
            for g in sc["segs"]:
                r = {kk: v for kk, v in g.items()}
                if g.get("pasada"):
                    beat, nc, cuenta, pasada = lectura.tiempos(sc)
                    r["lectura"] = dict(modo=g["pasada"]); r["dur"] = cuenta + pasada + 0.8
                    r["bateria"] = True  # segmento con sonido propio (sin voz)
                if r.get("say") is None: r.pop("say", None)
                segs.append(r)
        elif t == "bateria":  # serie Batería (reels/bateria.py)
            from . import bateria
            for g in sc["segs"]:
                r = {k: v for k, v in g.items()}
                if g.get("tocar"):
                    r["bateria"] = True
                    if sc.get("modo") == "patron":
                        r["dur"] = bateria.duracion_voces([sc.get("manos"), sc.get("pies")], sc.get("compas", "4/4"),
                                                          sc.get("tempo", 90)) * g.get("vueltas", 1) + 0.8
                    else:
                        r["dur"] = 0.75 * len(g["tocar"]) + 0.9
                if g.get("golpe") and g.get("mostrar"):  # al terminar la frase suena la parte que se acaba de mostrar
                    r["_golpe"] = 0.4 * len(g["mostrar"]) + 0.5; r["pausa"] = r.get("pausa", 0) + r["_golpe"]
                if r.get("say") is None: r.pop("say", None)
                segs.append(r)
        elif t in ("arbol", "pares", "cifra"):
            for g in sc["segs"]:
                segs.append(dict(say=g["say"], cap=g.get("cap", ""), filas=list(g.get("filas", []))))
        elif t == "summary":
            for g in sc["segs"]:
                r = dict(say=g["say"], cap=g.get("cap", ""), row=g.get("row", -1))
                if g.get("rows"):  # una frase que recorre varias filas: cada acorde suena cuando se ilumina su fila
                    r["rows"] = list(g["rows"]); r["row"] = r["rows"][0]
                    r["unders"] = [sonido_fila(sc["rows"][i]) for i in r["rows"]]
                elif r["row"] >= 0: r["under"] = sonido_fila(sc["rows"][r["row"]])
                if g.get("notes"): r["under"] = notes_midi(g["notes"])  # p. ej. el Do que cierra la escala
                segs.append(r)
        else:  # hook, cta
            for g in sc["segs"]:
                segs.append(dict(say=g["say"], cap=g.get("cap", "")))
            out["range"] = (60, 76)
        for r in segs:
            r.setdefault("keys", []); r.setdefault("diff", [])
        out["segs"] = segs
        scenes.append(out)
    errs = []
    for k, out in enumerate(scenes):
        inst = instrumento_de(out)
        if not inst: continue
        midis = set()
        for g in out["segs"]:
            for key in ("keys", "sound"): midis |= set(g.get(key) or [])
            for ks in g.get("keys_seq") or []: midis |= set(ks)
            midis -= set(g.get("diff") or []) if out["type"] == "grid" else set()
        errs += verificar_congruencia(midis, inst, out.get("trastes", 15), out.get("cuerda") if out["type"] == "grid" else None,
                                      out.get("forma"), donde=f"escena {k + 1}")
    # el pentagrama no se corre de octava: cada nota escrita tiene que entrar con pocas líneas adicionales
    RANGO = {"sol": (55, 91), "fa": (36, 71), "do": (45, 81)}  # Sol3–Sol6, Do2–Si4, La2–La5 (hasta ~3 líneas adicionales)
    for k, out in enumerate(scenes):
        vis = out.get("visual") or ["pentagrama", "teclado"]
        if isinstance(vis, str): vis = [vis]
        if "pentagrama" not in vis or out["type"] not in ("chord", "grid"): continue
        inst = instrumento_de(out); kk = 12 if inst else 0
        lo, hi = RANGO.get(out.get("clave", "sol"), RANGO["sol"])
        ms = set()
        for g in out["segs"]:
            ms |= set(g.get("keys") or []) - set(g.get("diff") or [] if out["type"] == "grid" else [])
            for ks in g.get("keys_seq") or []: ms |= set(ks)
        if out["type"] == "grid": ms -= {m for g in out["segs"] for m in (g.get("diff") or [])}
        for m in sorted(ms):
            if not lo <= m + kk <= hi:
                errs.append(f"escena {k + 1}: {nombre_midi(m + kk)} queda muy lejos del pentagrama en clave de {out.get('clave', 'sol')} "
                            f"(se pisaría con el teclado): subí o bajá la octava, o usá otra clave.")
    if errs: raise ValueError("Notas que no coinciden entre guitarra y pentagrama/piano:\n" + "\n".join(errs))
    return scenes

def sonido_fila(row):
    """Lo que suena al iluminarse una fila del resumen: sus notas ("notes") o su acorde; nada si es solo texto."""
    if row.get("notes"): return notes_midi(row["notes"])
    try: return Chord(row["symbol"]).midi
    except Exception: return None


def notes_midi(names):
    """["C", "E"] -> [60, 64]; cada nota sube por encima de la anterior (intervalos ascendentes)."""
    out = []
    for nn in names:
        m = parse_note(nn)[2]
        if not has_octave(nn):  # sin octava: cada nota sube por encima de la anterior
            while out and m <= out[-1]: m += 12  # (["C", "C"] = octava: 60, 72)
        out.append(m)
    return out


def primera_palabra(clip, sr, hueco=0.07, maximo=0.55):
    """Para un nombre suelto («Re.»): se queda con la primera palabra que suena y corta lo que sigue
    (la voz B a veces lo repite: «Re… re»). Nunca más de «maximo» segundos, con un final suave."""
    import numpy as np
    hop = int(0.01 * sr); m = len(clip) // hop
    if m < 3: return clip
    rms = np.sqrt((clip[:m * hop].reshape(m, hop) ** 2).mean(axis=1)); voz = rms > rms.max() * 0.08
    idx = np.where(voz)[0]
    if len(idx) == 0: return clip
    i = idx[0]; j = i; g = int(hueco / 0.01)
    while j < m and (voz[j] or voz[j:j + g].any()): j += 1
    a_, b_ = max(0, (i - 2) * hop), min(len(clip), (j + 3) * hop, (i - 2) * hop + int(maximo * sr))
    out = clip[a_:b_].copy(); f = min(len(out) // 4, int(0.04 * sr))
    if f > 0: out[-f:] *= np.linspace(1, 0, f)
    return out

def kb_range(ms):
    lo = min(ms) - (min(ms) % 12)
    if min(ms) % 12 >= 5:  # raíz alta (Fa, Sol, La, Si): empezar un poco antes en vez de en el Do
        lo = min(ms) - 2
        while not is_white(lo): lo -= 1
    hi = max(max(ms) + 2, lo + 16)
    while hi % 12 not in (0, 2, 4, 5, 7, 9, 11): hi += 1
    # que el teclado empiece y termine con grupos de negras completos (Do o Fa al principio, Mi o Si al final)
    while lo % 12 not in (0, 5): lo -= 1
    while hi % 12 not in (4, 11): hi += 1
    return lo, hi

# ---------------- dibujo ----------------
KB_X0, KB_Y0, KB_W, KB_H = 60, 880, 960, 400
def is_white(m): return m % 12 in (0, 2, 4, 5, 7, 9, 11)

def draw_keyboard(d, rng, a, diff, dcol=DIFF):
    lo, hi = rng
    whites = [m for m in range(lo, hi + 1) if is_white(m)]; wk = KB_W / len(whites)
    fk = F(BOLD, max(20, min(32, int(wk * 0.36)))); fkb = F(BOLD, max(16, min(24, int(wk * 0.27))))
    def rect(m):
        if is_white(m):
            i = whites.index(m); return (KB_X0 + i * wk, KB_Y0, KB_X0 + (i + 1) * wk, KB_Y0 + KB_H)
        i = whites.index(m - 1); cx = KB_X0 + (i + 1) * wk; bw = wk * 0.6
        return (cx - bw / 2, KB_Y0, cx + bw / 2, KB_Y0 + KB_H * 0.62)
    for black in (False, True):
        for m in range(lo, hi + 1):
            if is_white(m) == black: continue
            if black and m - 1 < lo: continue
            x0, y0, x1, y1 = rect(m)
            base = WHITEK if not black else BLACKK
            al = a.get(m, 0); col = mix(base, dcol if m in diff else ACC, al)
            d.rounded_rectangle((x0 + 3, y0, x1 - 3, y1), radius=8 if black else 10, fill=col)
            if al > 0.05:
                lab = a.get(("name", m)) or PC_NAME[m % 12]; f = fkb if black else fk
                rtext(d, ((x0 + x1) / 2 - tlen(d, lab, f) / 2, y1 - (46 if black else 56)), lab, f, mix(base, BG, al))

def draw_caption(d, s, a):
    if not s: return
    f = F(BOLD, 54); lines = wrap(d, s, f, 900); lh = 72
    y = 1430 - (len(lines) - 1) * lh / 2
    for ln in lines:
        tw = tlen(d, ln, f)
        d.rounded_rectangle((W / 2 - tw / 2 - 26, y - 10, W / 2 + tw / 2 + 26, y + lh - 6), radius=16, fill=mix(BG, (34, 37, 46), a))
        rtext(d, (W / 2 - tw / 2, y), ln, f, mix(BG, FG, a)); y += lh + 6

_symc = {}
def sym_image(sym, size, maxw=980):
    k = (sym, size, maxw)
    if k in _symc: return _symc[k]
    dd = ImageDraw.Draw(Image.new("L", (1, 1)))
    while True:
        f = F(BLACK, size); w = tlen(dd, sym, f)
        if w <= maxw or size < 60: break
        size -= 10
    im = Image.new("RGBA", (int(w) + 40, int(size * 1.4)), (0, 0, 0, 0))
    rtext(ImageDraw.Draw(im), (20, 0), sym, f, FG + (255,))
    im = im.crop(im.getbbox()); _symc[k] = im
    return im

def paste_sym(img, sym, size, cx, cy, a, color=None, maxw=980):
    im = sym_image(sym, size, maxw)
    s_ = 0.86 + 0.14 * a; im2 = im.resize((max(1, int(im.width * s_)), max(1, int(im.height * s_))))
    if color:
        solid = Image.new("RGBA", im2.size, color + (255,)); solid.putalpha(im2.getchannel("A")); im2 = solid
    im2.putalpha(im2.getchannel("A").point(lambda p: int(p * a)))
    img.paste(im2, (int(cx - im2.width / 2), int(cy - im2.height / 2)), im2)

def draw_frame(spec, sc, segs_t, T, scene_start, total):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 8), fill=(30, 33, 42)); d.rectangle((0, 0, int(W * T / total), 8), fill=ACC)
    ctext(d, 110, spec.get("label", "TEORÍA MUSICAL").upper(), F(BOLD, 34), MUTED)
    scene_t = T - scene_start; sa = ease(scene_t / 0.3)
    gi = 0
    for i, (st, _) in enumerate(segs_t):
        if T >= st: gi = i
    segs = sc["segs"]; g = segs[gi]; pg = segs[gi - 1] if gi > 0 else {}
    seg_t = T - segs_t[gi][0]; k = ease(seg_t / 0.25)
    ci = gi
    while ci > 0 and not segs[ci].get("cap"): ci -= 1
    cap, cap_t = segs[ci].get("cap", ""), T - segs_t[ci][0]

    keys, pkeys, diff = g.get("keys", []), pg.get("keys", []), g.get("diff", [])
    a = {}
    for m in set(keys) | set(pkeys):
        a[m] = 1 if (m in keys and m in pkeys) else (k if m in keys else 1 - k)

    t = sc["type"]
    dcol = {"rojo": (235, 87, 87), "verde": (90, 205, 120)}.get(sc.get("diff_color"), DIFF)
    if t == "hook":
        syms = sc.get("symbols", [])[:3]; n = len(syms)
        size = 150 if n > 1 else 260; maxw = W / (n + 0.6) - 40
        while size > 60 and any(tlen(d, s, F(BLACK, size)) > maxw for s in syms): size -= 6
        for i, s in enumerate(syms):
            ai = ease((scene_t - i * 0.25) / 0.35)
            x = W * (i + 1) / (n + 1)
            paste_sym(img, s, size, x, 430, ai)
        if sc.get("headline"):
            f = fit_font(d, sc["headline"], BLACK, 110, 980)
            ctext(d, 640, sc["headline"], f, mix(BG, ACC, ease((scene_t - 0.9) / 0.4)))
        draw_keyboard(d, sc["range"], {}, [])
    elif t == "chord":
        paste_sym(img, sc["symbol"], 300, W / 2, 470, sa)
        ctext(d, 680, sc.get("name", ""), fit_font(d, sc.get("name", ""), SEMI, 64, 980), mix(BG, ACC, ease((scene_t - 0.2) / 0.3)))
        names = {("name", n.midi): n.es for n in sc["chord"].all_notes}
        if sc.get("compare_to"):
            names.update({("name", n.midi): n.es for n in Chord(sc["compare_to"]).all_notes if ("name", n.midi) not in names})
        a.update(names)
        draw_keyboard(d, sc["range"], a, diff, dcol)
        if diff:
            pd = pg.get("diff", [])
            ctext(d, 1305, "■ " + sc.get("diff_label", "nota que cambia"), F(SEMI, 34), mix(BG, dcol, 1 if pd else ease(seg_t / 0.3)))
    elif t == "grid":
        items = sc["items"]; li = g.get("item", -1); pli = pg.get("item", -9)
        n = len(items); cw = min(150, 980 / n); x0 = W / 2 - cw * n / 2
        ft = fit_font(d, max((it["top"] for it in items), key=len), BLACK, 92, cw - 12); fb = F(SEMI, 40 if cw > 120 else 32)
        for i, it in enumerate(items):
            cx = x0 + cw * (i + 0.5); al = k if i == li else (1 - k if i == pli else 0)
            vis = ease((scene_t - 0.05 * i) / 0.3)
            if al > 0: d.rounded_rectangle((cx - cw / 2 + 8, 330, cx + cw / 2 - 8, 640), radius=22, fill=mix(BG, (40, 36, 22), al))
            ctext(d, 360, it["top"], ft, mix(BG, mix(FG, ACC, al), vis), cx)
            ctext(d, 520, "↓", F(SEMI, 40), mix(BG, MUTED, vis), cx)
            ctext(d, 575, it.get("bottom", ""), fb, mix(BG, mix(MUTED, FG, max(al, 0.4)), vis), cx)
        draw_keyboard(d, sc["range"], a, [])
    elif t == "summary":
        rows = sc["rows"]; r = g.get("row", -1); pr = pg.get("row", -9)
        rh = min(200, 1000 / len(rows)); y0 = 260
        for i, row in enumerate(rows):
            y = y0 + i * rh; vis = ease((scene_t - 0.08 * i) / 0.3)
            al = k if i == r else (1 - k if i == pr else 0)
            d.rounded_rectangle((90, y, W - 90, y + rh - 26), radius=24, fill=mix(BG, mix((26, 29, 37), (52, 44, 20), al), vis))
            fs = F(BLACK, int(rh * 0.42)); rtext(d, (140, y + rh * 0.16), row["symbol"], fs, mix(BG, mix(FG, ACC, al), vis))
            sx = 140 + tlen(d, row["symbol"], fs) + 40
            ft = fit_font(d, row["text"], SEMI, int(rh * 0.23), W - 140 - sx)
            tw = tlen(d, row["text"], ft)
            rtext(d, (W - 140 - tw, y + rh * 0.29), row["text"], ft, mix(BG, mix(MUTED, FG, al), vis))
    elif t == "cta":
        if sc.get("sub"): ctext(d, 520, sc["sub"], F(SEMI, 64), mix(BG, MUTED, sa))
        if sc.get("headline"):
            ctext(d, 620, sc["headline"], fit_font(d, sc["headline"], BLACK, 140, 980), mix(BG, ACC, ease((scene_t - 0.2) / 0.4)))
        draw_keyboard(d, sc["range"], {}, [])
    draw_caption(d, cap, ease(cap_t / 0.2) if ci == gi else 1)
    fa = min(1, T / 0.4, (total - T) / 0.5)
    if fa < 1: img = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), img, max(0, fa))
    return img

# ---------------- timeline + render ----------------
STYLE = os.environ.get("REEL_STYLE", "pizarra")  # "pizarra" (por defecto) o "minimal"

def frame(spec, sc, s, T, total):
    if (spec.get("estilo") or STYLE) == "pizarra":
        from . import pizarra
        return pizarra.draw_frame(spec, sc, s["segs"], T, s["start"], s["end"], total)
    return draw_frame(spec, sc, s["segs"], T, s["start"], total)

def build(spec, out_path, workdir, preview_times=None):
    os.makedirs(workdir, exist_ok=True)
    scenes = compile_spec(spec)
    cache = os.path.join(workdir, "voice_cache")
    from . import sonido
    jazz = os.environ.get("REEL_JAZZ", "1") == "1"
    clips, tl, t = {}, [], (sonido.INTRO if jazz else 0.0)
    for si, sc in enumerate(scenes):
        st, segs_t = (0.0 if si == 0 else t), []
        for gi, g in enumerate(sc["segs"]):
            if g.get("say"):
                if g.get("espaciar") and g.get("items"):
                    # una lista de nombres («[Fa]. [Do]. [Sol]…»): cada uno se dice por separado y suena justo cuando
                    # su casilla se ilumina, uno cada «espaciar» segundos (leída de corrido, la voz los atropella)
                    import re as _re
                    nombres = _re.findall(r"\[([^\]]+)\]", g["say"]); paso_ = int(g["espaciar"] * SR)
                    partes = [primera_palabra(voice.speak(f"[{n_}].", cache), SR) for n_ in nombres]
                    out_ = np.zeros(paso_ * (len(partes) - 1) + len(partes[-1]), np.float32)
                    for k_, w_ in enumerate(partes):
                        o_ = k_ * paso_; out_[o_:o_ + len(w_)] += w_[:len(out_) - o_]
                    clips[(si, gi)] = out_
                else:
                    clips[(si, gi)] = voice.speak(g["say"], cache)
                dur = len(clips[(si, gi)]) / SR + 0.28
            elif g.get("sound") or g.get("ritmo") or g.get("bateria"): dur = g.get("dur", 1.5)
            else: dur = 1.2
            dur += g.get("pausa", 0)  # «pausa»: segundos extra con la pizarra quieta al terminar la frase
            segs_t.append((t, dur)); t += dur
        t += 0.25; tl.append(dict(start=st, end=t, segs=segs_t))
    total = t + (sonido.OUTRO if jazz else 0.6); tl[-1]["end"] = total

    if preview_times:
        paths = []
        for pt in preview_times:
            for si, s in enumerate(tl):
                if s["start"] <= pt < s["end"]:
                    p = os.path.join(workdir, f"preview_{pt:05.1f}.png")
                    frame(spec, scenes[si], s, pt, total).save(p); paths.append(p)
        return dict(total=total, previews=paths)

    aud = np.zeros(int((total + 3) * SR), np.float32)
    for si, sc in enumerate(scenes):
        for gi, g in enumerate(sc["segs"]):
            st, du = tl[si]["segs"][gi]
            if (si, gi) in clips:
                c = clips[(si, gi)]; o = int((st + 0.08) * SR); aud[o:o + len(c)] += c
            if g.get("sound"):
                if g.get("timbre") == "guitarra_distorsion":  # power chords: guitarra eléctrica con distorsión
                    from . import sonido  # suena la altura real de la forma (ya no se baja una octava a mano)
                    c = sonido.guitarra_distorsion(list(g["sound"]), max(1.2, du + 0.3))
                elif g.get("timbre") == "guitarra_clasica":  # guitarra criolla, nota por nota
                    from . import sonido
                    c = sonido.guitarra_clasica(list(g["sound"]), paso=0.42)
                elif g.get("timbre") == "guitarra_notas":  # la misma guitarra, nota por nota (escalas en una cuerda)
                    from . import sonido
                    paso = 0.55; c = np.zeros(int((paso * len(g["sound"]) + 1.2) * SR), np.float32)
                    for i, m in enumerate(g["sound"]):
                        s_ = sonido.guitarra_distorsion([m], 1.0, vel=0.45); o_ = int(i * paso * SR); c[o_:o_ + len(s_)] += s_[:len(c) - o_]
                elif g.get("melodia"):  # nota por nota, con el ritmo de la canción
                    c = np.zeros(int((sum(d_ for _, d_ in g["melodia"]) + 2.5) * SR), np.float32); t_ = 0.8 if g.get("intervalo") else 0.0
                    for m, d_ in g["melodia"]:
                        if m is None: t_ += d_; continue  # silencio
                        s_ = chord_audio([m], max(0.35, d_ * 1.15), vel=0.5); o_ = int(t_ * SR)
                        n_ = min(len(s_), len(c) - o_); c[o_:o_ + n_] += s_[:n_]; t_ += d_
                else:
                    c = sonar(g["sound"], max(1.0, du + 0.3), sc.get("melodico"))
                o = int(st * SR); n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
            if g.get("under"):
                c = sonar(g["under"], du + 0.4, sc.get("melodico"), vel=0.14); o = int(st * SR)
                n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
            if g.get("ritmo"):
                from . import ritmo
                c = ritmo.audio(sc["figuras"], sc.get("compas", "4/4"), sc.get("tempo", 80), SR,
                                fuertes=sc.get("fuertes"), grupos=sc.get("grupos"), niveles=sc.get("niveles"))
                o = int((st + 0.1) * SR); n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
            if g.get("fondo"):  # el acorde queda sonando debajo de la escala
                c = sonido.pad(g["fondo"], d=g["fondo_dur"] + 1.0)
                gp = sonido.rhodes_chord(g["fondo"], d=2.0, vel=0.12); n0 = min(len(gp), len(c)); c[:n0] += gp[:n0]
                o = int(st * SR); n = min(len(c), len(aud) - o)
                if n > 0: aud[o:o + n] += c[:n]
            if g.get("lectura"):
                from . import lectura
                c = lectura.audio(sc, g["lectura"]["modo"] == "escuchar") * sc.get("volumen", 0.7)
                o = int(st * SR); n = min(len(c), len(aud) - o)
                if n > 0: aud[o:o + n] += c[:n]
            elif g.get("bateria"):
                from . import bateria
                if sc.get("modo") == "patron":
                    c = bateria.audio([sc.get("manos"), sc.get("pies")], sc.get("compas", "4/4"), sc.get("tempo", 90),
                                      vueltas=g.get("vueltas", 1))
                else:
                    c = bateria.golpes_seguidos(g["tocar"])
                c = c * sc.get("volumen", 0.55)
                o = int((st + 0.1) * SR); n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
            if g.get("_golpe"):
                from . import bateria
                c = bateria.golpes_seguidos(g["mostrar"], 0.4) * sc.get("volumen", 0.55)
                o = int((st + du - g["_golpe"]) * SR); n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
            for i, m in enumerate(g.get("unders", [])):  # acordes de las filas, uno tras otro durante la frase
                paso = g.get("espaciar") or (du - (0 if sc.get("repartir") else g.get("pausa", 0))) / len(g["unders"])
                if not m: continue
                if g.get("momentos"):  # cada casilla suena cuando se la nombra
                    hab = du - 0.28 - g.get("pausa", 0); ini = g["momentos"][i] * hab
                    fin = g["momentos"][i + 1] * hab if i + 1 < len(g["momentos"]) else hab
                    c = sonar(m, fin - ini + 0.3, sc.get("melodico"), vel=0.14); o = int((st + 0.08 + ini) * SR)
                else:
                    c = sonar(m, paso + 0.3, sc.get("melodico"), vel=0.14); o = int((st + i * paso) * SR)
                n = min(len(c), len(aud) - o); aud[o:o + n] += c[:n]
    if jazz:
        voice_sp, chord_sp, soft_sp = [], [], []
        for si, sc in enumerate(scenes):
            prev_cap = None
            for gi, g in enumerate(sc["segs"]):
                st, du = tl[si]["segs"][gi]
                if (si, gi) in clips: voice_sp.append((st + 0.08, st + 0.08 + len(clips[(si, gi)]) / SR))
                if g.get("sound") or g.get("ritmo") or g.get("bateria"): chord_sp.append((st, st + du + 0.3))
                if g.get("under") or g.get("unders"): soft_sp.append((st, st + du + 0.4))
                if g.get("cap") and g["cap"] != prev_cap:  # se escribe un subtítulo nuevo: tiza
                    sonido._add(aud, sonido.chalk(0.5, 0.05, si * 31 + gi), st); prev_cap = g["cap"]
            sonido._add(aud, sonido.chalk(0.6, 0.06, si * 7), tl[si]["start"] + (0.0 if si else 0.2))  # título
            if si < len(scenes) - 1:
                sonido._add(aud, sonido.eraser(0.35, 0.05, si), tl[si]["end"] - 0.3)
        fondo = os.environ.get("JAZZ_FONDO", "musica")  # "musica" (Rhodes + contrabajo), "ride" (platillo) o "no"
        if fondo in ("musica", "ride", "1"):
            num = sum(map(ord, spec.get("id", "")))  # cada vídeo, su progresión
            base = sonido.bed(total) if fondo in ("ride", "1") else sonido.bed_musical(total, num)
            bedv = base * sonido.ducking(total, voice_sp, chord_sp, soft_sp)
            fin = int(((max(b for a, b in voice_sp) if voice_sp else total - 2) + 0.2) * SR)  # se apaga para el ii–V–I final
            if fin < len(bedv):
                f = min(int(0.6 * SR), fin); bedv[fin - f:fin] *= np.linspace(1, 0, f); bedv[fin:] = 0
            aud[:len(bedv)] += bedv
        sonido._add(aud, sonido.intro_sting(), 0.0, 0.33)
        last_voice = max(b for a, b in voice_sp) if voice_sp else total - 2
        sonido._add(aud, sonido.outro_sting(), last_voice + 0.25, 0.33)
    aud = aud[:int(total * SR)]; aud = aud / max(1, np.max(np.abs(aud)) / 0.95)
    if jazz:  # final suave
        f = int(0.4 * SR); aud[-f:] *= np.linspace(1, 0, f)
    wav = os.path.join(workdir, "audio.wav"); sf.write(wav, aud, SR)

    files, fi = [], 0
    for si, s in enumerate(tl):
        n_end = round(s["end"] * FPS); fn = os.path.join(workdir, f"scene{si:02d}.mp4"); tmp = fn + ".tmp.mp4"
        p = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for j in range(fi, n_end):
            T = j / FPS
            p.stdin.write(frame(spec, scenes[si], s, T, total).tobytes())
        p.stdin.close()
        if p.wait() != 0: raise RuntimeError(f"ffmpeg falló en la escena {si}")
        os.replace(tmp, fn); files.append(fn); fi = n_end
    lst = os.path.join(workdir, "list.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(f)}'\n" for f in files))
    noaud = os.path.join(workdir, "video_noaudio.mp4")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", noaud], check=True)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", noaud, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path], check=True)
    return dict(total=total, path=out_path)
