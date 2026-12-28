"""Teoría musical determinista: de un cifrado (Cmaj7, F#m7b5, Bb/D...) a notas MIDI y nombres bien deletreados.

La IA solo escribe símbolos; las notas siempre las calcula este módulo, así nunca se cuela un error de teoría.
"""
import re

LETTERS = "CDEFGAB"
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse_note(s):
    """"E" -> ("E", 0, 64); "Bb3" -> ("B", -1, 58); "C#5" -> ("C", 1, 73). Sin número de octava = octava 4."""
    m = re.match(r"^([A-G])([#b]?)(-?\d)?$", s.strip())
    if not m: raise ValueError(f"Nota no reconocida: {s}")
    acc = {"#": 1, "b": -1}.get(m.group(2), 0); octv = int(m.group(3)) if m.group(3) else 4
    return m.group(1), acc, 12 * (octv + 1) + NATURAL[m.group(1)] + acc


def has_octave(s): return bool(re.search(r"\d$", s.strip()))
ES = {"C": "Do", "D": "Re", "E": "Mi", "F": "Fa", "G": "Sol", "A": "La", "B": "Si"}
ACC_SYM = {-2: "𝄫", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}
ACC_WORD = {-2: " doble bemol", -1: " bemol", 0: "", 1: " sostenido", 2: " doble sostenido"}
ACC_WORD_EN = {-2: " double flat", -1: " flat", 0: "", 1: " sharp", 2: " double sharp"}

# grado (1..13) -> (pasos de letra, semitonos)
DEG = {"1": (0, 0), "b2": (1, 1), "2": (1, 2), "b3": (2, 3), "3": (2, 4), "4": (3, 5), "#4": (3, 6),
       "b5": (4, 6), "5": (4, 7), "#5": (4, 8), "b6": (5, 8), "6": (5, 9), "bb7": (6, 9), "b7": (6, 10), "7": (6, 11),
       "b9": (1, 13), "9": (1, 14), "#9": (1, 15), "11": (3, 17), "#11": (3, 18), "b13": (5, 20), "13": (5, 21)}

# calidad -> grados. Orden: las claves más largas se prueban primero.
QUALITIES = {
    "": ["1", "3", "5"], "m": ["1", "b3", "5"], "dim": ["1", "b3", "b5"], "aug": ["1", "3", "#5"], "+": ["1", "3", "#5"],
    "sus2": ["1", "2", "5"], "sus4": ["1", "4", "5"], "sus": ["1", "4", "5"], "5": ["1", "5"],
    "6": ["1", "3", "5", "6"], "m6": ["1", "b3", "5", "6"],
    "7": ["1", "3", "5", "b7"], "maj7": ["1", "3", "5", "7"], "m7": ["1", "b3", "5", "b7"], "mmaj7": ["1", "b3", "5", "7"],
    "dim7": ["1", "b3", "b5", "bb7"], "m7b5": ["1", "b3", "b5", "b7"], "ø": ["1", "b3", "b5", "b7"], "7sus4": ["1", "4", "5", "b7"],
    "aug7": ["1", "3", "#5", "b7"], "7#5": ["1", "3", "#5", "b7"], "7b5": ["1", "3", "b5", "b7"],
    "add9": ["1", "3", "5", "9"], "madd9": ["1", "b3", "5", "9"],
    "9": ["1", "3", "5", "b7", "9"], "maj9": ["1", "3", "5", "7", "9"], "m9": ["1", "b3", "5", "b7", "9"],
    "7b9": ["1", "3", "5", "b7", "b9"], "7#9": ["1", "3", "5", "b7", "#9"], "11": ["1", "5", "b7", "9", "11"],
    "m11": ["1", "b3", "5", "b7", "9", "11"], "13": ["1", "3", "5", "b7", "9", "13"], "maj13": ["1", "3", "5", "7", "9", "13"],
    "6/9": ["1", "3", "5", "6", "9"],
}
ALIASES = {"min": "m", "-": "m", "M7": "maj7", "Δ": "maj7", "Δ7": "maj7", "°": "dim", "°7": "dim7", "o": "dim", "o7": "dim7",
           "min7": "m7", "-7": "m7", "ø7": "ø", "m(maj7)": "mmaj7", "mM7": "mmaj7", "mMaj7": "mmaj7", "m(Maj7)": "mmaj7"}

SYM_RE = re.compile(r"^([A-G])([#b♯♭]?)(.*?)(?:\(([^)]*)\))?(?:/([A-G])([#b♯♭]?))?$")


class Note:
    def __init__(self, letter, acc, midi):
        self.letter, self.acc, self.midi = letter, acc, midi

    @property
    def es(self):  # "Mi♭"
        return ES[self.letter] + ACC_SYM[self.acc]

    @property
    def es_say(self):  # "[Mi] bemol" (los corchetes fuerzan la pronunciación de la nota)
        return f"[{ES[self.letter]}]" + ACC_WORD[self.acc]

    @property
    def en(self):
        return self.letter + ACC_SYM[self.acc]

    @property
    def en_say(self):
        return f"[{self.letter}]" + ACC_WORD_EN[self.acc]

    def __repr__(self):
        return f"{self.es}({self.midi})"


def _acc(s):
    return {"": 0, "#": 1, "♯": 1, "b": -1, "♭": -1}[s]


def note_at(root_letter, root_midi, root_acc, degree):
    steps, semis = DEG[degree]
    li = LETTERS.index(root_letter)
    letter = LETTERS[(li + steps) % 7]
    midi = root_midi + semis
    acc = ((NATURAL[root_letter] + root_acc + semis - NATURAL[letter]) + 6) % 12 - 6
    return Note(letter, acc, midi)


class Chord:
    def __init__(self, symbol, octave=4):
        m = SYM_RE.match(symbol.strip())
        if not m:
            raise ValueError(f"Cifrado no reconocido: {symbol}")
        letter, acc, qual, tens, bass_l, bass_a = m.groups()
        qual = ALIASES.get(qual, qual)
        if qual not in QUALITIES:
            raise ValueError(f"Calidad de acorde no soportada: '{qual}' en {symbol}")
        self.symbol, self.quality = symbol, qual
        ra = _acc(acc)
        root_midi = 12 * (octave + 1) + NATURAL[letter] + ra
        self.degrees = list(QUALITIES[qual])
        self.tensions = []
        for t in (tens or "").replace(" ", "").split(","):
            if not t: continue
            t = t.replace("♯", "#").replace("♭", "b")
            if t not in DEG: raise ValueError(f"Tensión no soportada: '{t}' en {symbol}")
            self.tensions.append(t)
            if t in ("b5", "#5") and "5" in self.degrees:  # la quinta alterada reemplaza a la justa: m7(b5), maj7(#5)
                self.degrees[self.degrees.index("5")] = t; continue
            if t in self.degrees: continue
            self.degrees.append(t)
        self.notes = [note_at(letter, root_midi, ra, d) for d in self.degrees]
        self.root = self.notes[0]
        self.bass = None
        if bass_l:
            ba = _acc(bass_a)
            pc = (NATURAL[bass_l] + ba) % 12
            bm = root_midi - 12 + ((pc - root_midi) % 12)  # bajo por debajo de la raíz
            if any(n.midi % 12 == pc for n in self.notes): bm += 12  # inversión: desde el bajo hacia arriba, en la octava del acorde (entra en la clave de sol)
            self.bass = Note(bass_l, ba, bm)
            # inversión (el bajo es una nota del acorde): voicing básico desde el bajo hacia arriba, sin repetirlo
            # (C/E = Mi Sol Do, C/G = Sol Do Mi). Repetir el bajo arriba es opcional («repetir_bajo» en la escena).
            if any(n.midi % 12 == pc for n in self.notes):
                arriba = []
                for n in self.notes:
                    if n.midi % 12 == pc: continue
                    m_ = n.midi
                    while m_ > bm + 12: m_ -= 12
                    while m_ <= bm: m_ += 12
                    arriba.append(Note(n.letter, n.acc, m_))
                self.notes = sorted(arriba, key=lambda n: n.midi)

    @property
    def all_notes(self):
        return ([self.bass] if self.bass else []) + self.notes

    def octavas(self, k):
        """Mueve todo el acorde k octavas (para que suene donde se toca de verdad)."""
        if not k: return self
        self.notes = [Note(n.letter, n.acc, n.midi + 12 * k) for n in self.notes]
        if self.bass: self.bass = Note(self.bass.letter, self.bass.acc, self.bass.midi + 12 * k)
        self.root = self.notes[0]
        return self

    def con_octava(self):
        """Suma la fundamental una octava arriba (power chords en la guitarra: Do, Sol y Do)."""
        r = self.root; self.notes = self.notes + [Note(r.letter, r.acc, r.midi + 12)]
        return self

    @property
    def midi(self):
        return [n.midi for n in self.all_notes]

    def say_notes(self, lang="es"):
        names = [n.es_say if lang == "es" else n.en_say for n in self.all_notes]
        y = " y " if lang == "es" else " and "
        return (", ".join(names[:-1]) + y + names[-1] + ".") if len(names) > 1 else names[0] + "."

    def cap_notes(self, lang="es"):
        return " · ".join(n.es if lang == "es" else n.en for n in self.all_notes)


def diff_notes(chord, other):
    """Notas de `chord` cuya clase de altura no está en `other` (para resaltarlas)."""
    pcs = {m % 12 for m in other.midi}
    return [m for m in chord.midi if m % 12 not in pcs]


def note_name_es(letter, acc=0):
    return ES[letter] + ACC_SYM[acc]


# ---------------- nombre hablado en español ----------------
# El guion escribe los acordes entre llaves, {Cmaj7}, y el código los convierte en "[Do] séptima mayor".
QUAL_ES = {
    "": "mayor", "m": "menor", "dim": "disminuido", "aug": "aumentado", "+": "aumentado",
    "sus2": "sus dos", "sus4": "sus cuatro", "sus": "sus cuatro", "5": "cinco",
    "6": "sexta", "m6": "menor sexta", "7": "séptima", "maj7": "séptima mayor", "m7": "menor séptima",
    "mmaj7": "menor con séptima mayor", "dim7": "séptima disminuida", "m7b5": "semidisminuido", "ø": "semidisminuido",
    "7sus4": "séptima sus cuatro", "aug7": "séptima aumentado", "7#5": "séptima con quinta aumentada",
    "7b5": "séptima con quinta disminuida", "add9": "con novena agregada", "madd9": "menor con novena agregada",
    "9": "novena", "maj9": "séptima mayor con novena", "m9": "menor novena", "7b9": "séptima con novena menor",
    "7#9": "séptima con novena aumentada", "11": "oncena", "m11": "menor oncena", "13": "trecena",
    "maj13": "séptima mayor con trecena", "6/9": "seis nueve",
}
TENS_ES = {"b9": "novena menor", "9": "novena", "#9": "novena aumentada", "11": "oncena", "#11": "oncena aumentada",
           "b13": "trecena menor", "13": "trecena", "b5": "quinta disminuida", "#5": "quinta aumentada", "6": "sexta"}


def spoken_name(symbol):
    """'Cmaj7(11)' -> '[Do] séptima mayor con oncena'; 'Bb/D' -> '[Si] bemol mayor con bajo en [Re]'."""
    c = Chord(symbol)
    r = c.root
    out = f"[{ES[r.letter]}]" + ACC_WORD[r.acc] + " " + QUAL_ES[c.quality]
    if c.tensions:
        ts = [TENS_ES.get(t, t) for t in c.tensions]
        out += " con " + (", ".join(ts[:-1]) + " y " + ts[-1] if len(ts) > 1 else ts[0])
    if c.bass:
        out += f" con bajo en [{ES[c.bass.letter]}]" + ACC_WORD[c.bass.acc]
    return out


BRACE_RE = re.compile(r"\{([^{}]+)\}")


def expand_say(text):
    """Sustituye cada {cifrado} del texto hablado por su nombre en español."""
    return BRACE_RE.sub(lambda m: spoken_name(m.group(1).strip()), text)


# ---------------- congruencia piano / guitarra / pentagrama ----------------
# Toda nota es una altura real (MIDI, con octava: C4 = Do central = 60). El piano la muestra tal cual suena.
# La guitarra y el bajo se ESCRIBEN una octava más arriba de lo que suenan (clave de sol / de fa «octavada»):
# el Do de la 5ª cuerda, traste 3, suena C3 y se escribe en el Do central (C4, línea adicional abajo).
# Cuerdas numeradas como se dice en castellano: 1 = la más aguda.
AFINACIONES = {"guitarra": [64, 59, 55, 50, 45, 40], "bajo": [43, 38, 33, 28]}
ESCRITURA = {"guitarra": 12, "bajo": 12}

def instrumento_de(sc):
    """'guitarra' o 'bajo' si la escena los muestra; None si no."""
    vis = sc.get("visual") or []
    if isinstance(vis, str): vis = [vis]
    return next((v for v in vis if v in AFINACIONES), None)

def escrito(n, instrumento):
    """La nota como se escribe en el pentagrama para ese instrumento (guitarra/bajo: una octava arriba)."""
    k = ESCRITURA.get(instrumento or "", 0)
    return n if not k else Note(n.letter, n.acc, n.midi + k)

def posiciones(midi, instrumento, trastes=15, cuerda=None, forma=None):
    """Dónde se toca esa altura exacta: lista de (cuerda, traste), cuerda 1 = la más aguda."""
    out = []
    for i, al_aire in enumerate(AFINACIONES[instrumento]):
        c = i + 1; f = midi - al_aire
        if not 0 <= f <= trastes: continue
        if cuerda is not None and c != cuerda: continue
        if forma and not (forma["cuerda"] - 2 <= c <= forma["cuerda"] and forma["traste"] <= f <= forma["traste"] + 2): continue
        out.append((c, f))
    return out

def nombre_midi(m):
    return ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][m % 12] + str(m // 12 - 1)

def verificar_congruencia(midis, instrumento, trastes=15, cuerda=None, forma=None, donde=""):
    """Cada altura que suena tiene que poder tocarse donde se la dibuja; si no, error (nada de «la misma nota en
    otra octava»). Devuelve la lista de errores."""
    errs = []
    if not instrumento: return errs
    for m in sorted(set(midis)):
        if not posiciones(m, instrumento, trastes, cuerda, forma):
            lugar = (f"en la forma de la cuerda {forma['cuerda']}, traste {forma['traste']}" if forma else
                     f"en la cuerda {cuerda}" if cuerda else f"en los primeros {trastes} trastes")
            errs.append(f"{donde}: {nombre_midi(m)} no se puede tocar en la {instrumento} {lugar}.")
    return errs
