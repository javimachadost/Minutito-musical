"""Voz en off con Kokoro (modelo neuronal local, sin API).

Las notas entre corchetes ([Mi], [Si]) se pronuncian con fonemas fijos y acentuados,
porque el modelo tiende a leer "mi"/"si" como palabras átonas ("me").
"""
import os, re, hashlib
import numpy as np

MODEL_DIR = os.environ.get("KOKORO_DIR", os.path.join(os.path.dirname(__file__), "..", "models"))
VOICE = os.environ.get("VOICE", "ef_dora")  # voz femenina en español
SPEED = float(os.environ.get("VOICE_SPEED", "1.0"))
SR_OUT = 44100

NOTE_PH = {"Do": "dˈo", "Re": "rˈe", "Mi": "mˈii", "Fa": "fˈa", "Sol": "sˈol", "La": "lˈa", "Si": "sˈi"}
SESEO = os.environ.get("SESEO", "1") == "1"
ACENTO = os.environ.get("ACENTO", "rioplatense")  # "rioplatense" o "neutro"

_k = None
def _kokoro():
    global _k
    if _k is None:
        from kokoro_onnx import Kokoro
        _k = Kokoro(os.path.join(MODEL_DIR, "kokoro.onnx"), os.path.join(MODEL_DIR, "voices.bin"))
    return _k


def to_phonemes(text):
    for a, b in BATERIA_VOZ: text = re.sub(a, b, text)
    k = _kokoro(); out = []
    for i, chunk in enumerate(re.split(r"\[(\w+)\]", text)):
        if i % 2:
            if chunk not in NOTE_PH:
                raise ValueError(f"Nota desconocida entre corchetes: [{chunk}]")
            out.append(NOTE_PH[chunk])
        elif re.search(r"\w", chunk):
            core = chunk.lstrip(" ,.:;"); lead = chunk[:len(chunk) - len(core)]
            trail = core[len(core.rstrip()):]
            out.append(lead + k.tokenizer.phonemize(core.strip(), "es") + trail)
        else:
            out.append(chunk)
    ph = "".join(out)
    if SESEO: ph = ph.replace("θ", "s")
    if ACENTO == "rioplatense":  # yeísmo rehilado: "llamar", "yo" con sh
        ph = ph.replace("ʎ", "ʃ").replace("ʝ", "ʃ")
    return ph


# ---------- Chatterbox Multilingual: clonación de voz local (MIT) ----------
ENGINE = os.environ.get("VOICE_ENGINE", "chatterbox")  # "chatterbox" (voz elegida) o "kokoro" (respaldo rápido)
# Voz base: grabación real de una hablante argentina (voz 4 del dataset OpenSLR 61, CC BY-SA 4.0),
# elegida por oído en "Probar voces reales". Chatterbox la usa como modelo de timbre y acento.
VOICE_REF = os.environ.get("VOICE_REF") or os.path.join(os.path.dirname(__file__), "..", "assets", "voz", "base_voz4.wav")
# Chatterbox lee texto normal: la tilde fuerza el acento en las notas átonas
NOTE_TXT = {"Do": "Dó", "Re": "Ré", "Mi": "Mí", "Fa": "Fá", "Sol": "Sol", "La": "Lá", "Si": "Sí"}  # "Lá": una sola sílaba (sin tilde sonaba "la a")

_cb = None
def _chatterbox():
    global _cb
    if _cb is None:
        import perth
        if perth.PerthImplicitWatermarker is None:
            raise RuntimeError('Falta un componente: instala "setuptools<81" (pip install "setuptools<81")')
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        print("Cargando el modelo de voz (la primera vez lo descarga, ~3 GB)…", flush=True)
        _cb = ChatterboxMultilingualTTS.from_pretrained(device=os.environ.get("VOICE_DEVICE", "cpu"))
    return _cb

# nombres de letras que el modelo lee mal: G se dice "ge" (sonido de jota), no "ye"
LETRAS_FIX = []  # "la letra ge" se lee bien en contexto; "Je" sonaba a "ye"

# palabras que la voz pronuncia mal tal como se escriben: se le pasan escritas de otra forma
# Regla general: toda «rr» se escribe con tres para que la voz la marque bien (barra → barrra, no «barba»)
VOZ_REEMPLAZOS = [(r"(?<![rR])([rR])r(?!r)", r"\1rr"),
                  (r"\bbaja\b", "bája"), (r"\bBaja\b", "Bája"),  # «bája», no «bajá»
                  (r"\bcellos?\b", lambda m: "chelo" + ("s" if m.group(0).endswith("s") else "")),  # se dice «chelo»
                  (r"\bCellos?\b", lambda m: "Chelo" + ("s" if m.group(0).endswith("s") else "")),
                  (r"\b([oO])tr([oa]s?)\b", r"\1trr\2")]  # «otro» sonaba «oto»: la erre de «tr» se marca
# batería: palabras en inglés escritas como suenan en castellano (las usan las dos voces)
BATERIA_VOZ = [(r"\b[hH]i-hat\b", "jai jat"), (r"\b[rR]ide\b", "raid"), (r"\brock\b", "rok"),
               # títulos de canciones en inglés: que se escuchen en inglés
               (r"\bOver the Rainbow\b", "óuver de réinbou"), (r"\bStar Wars\b", "estar guórs"),
               (r"\bOh,? [wW]hen the Saints\b", "ou guén de séints"), (r"\b[wW]hen the Saints\b", "guén de séints"),
               (r"\bGreensleeves\b", "grínslivs"), (r"\bHey Jude\b", "jéi yud"),
               (r"\bpower chords\b", "páuer cords")]
VOZ_REEMPLAZOS += BATERIA_VOZ

def to_text(text):
    t = re.sub(r"\[(\w+)\]", lambda m: NOTE_TXT[m.group(1)], text)
    for a, b in VOZ_REEMPLAZOS: t = re.sub(a, b, t)
    for a, b in LETRAS_FIX: t = re.sub(a, b, t)
    return t

# El eslogan se repite en todos los vídeos: va con más energía y se elige la toma más expresiva
# Frases que van con más energía: el eslogan del arranque y el «¡en otro minutito!» del cierre
SLOGAN_RE = re.compile(r"te lo explico en un minutito|en otro minutito", re.I)
SLOGAN_EXAG = float(os.environ.get("VOICE_SLOGAN_EXAG", "1.4"))

def expresividad(y, sr):
    """Cuánto varía la entonación (desvío del tono en semitonos): más alto = más expresivo."""
    try:
        import librosa
        f0, voiced, _ = librosa.pyin(y.astype(np.float32), fmin=120, fmax=500, sr=sr, frame_length=1024)
        f0 = f0[voiced & ~np.isnan(f0)]
        return float(np.std(12 * np.log2(f0 / np.median(f0)))) if len(f0) > 5 else 0.0
    except Exception:
        return 0.0

# Preguntas: la voz tiende a decirlas como afirmaciones. Se generan varias tomas y se elige la que mejor suena
# a pregunta: en las de sí o no («¿Podés…?»), la que más sube el tono al final; en las que empiezan con
# qué, cómo, por qué… (que en castellano no suben al final), la más expresiva.
PREGUNTA_RE = re.compile(r"¿\s*([^?]+)\?")
INTERROGATIVAS = ("qué", "que", "cómo", "como", "cuál", "cuáles", "cuándo", "dónde", "adónde", "quién", "quiénes",
                  "cuánto", "cuánta", "cuántos", "cuántas", "por qué", "para qué")


def tipo_pregunta(text):
    """None si no hay pregunta; "si_no" o "abierta"."""
    m = PREGUNTA_RE.search(text)
    if not m: return None
    ini = m.group(1).strip().lower()
    return "abierta" if any(ini == w or ini.startswith(w + " ") for w in INTERROGATIVAS) else "si_no"


def subida_final(y, sr):
    """Cuántos semitonos sube el tono en el último tramo de la frase respecto del medio (más = más pregunta)."""
    try:
        import librosa
        f0, voiced, _ = librosa.pyin(y.astype(np.float32), fmin=120, fmax=500, sr=sr, frame_length=1024)
        f = f0[voiced & ~np.isnan(f0)]
        if len(f) < 12: return 0.0
        n = len(f); fin = np.median(f[int(n * 0.8):]); medio = np.median(f[int(n * 0.35):int(n * 0.7)])
        return float(12 * np.log2(fin / medio))
    except Exception:
        return 0.0


def _speak_chatterbox(text, exag=None):
    if not os.path.exists(VOICE_REF):
        raise FileNotFoundError(f"No encuentro el audio de referencia VOICE_REF={VOICE_REF!r}")
    m = _chatterbox()
    print("  🗣️ " + to_text(text), flush=True)
    wav = m.generate(to_text(text), language_id="es", audio_prompt_path=VOICE_REF,
                     exaggeration=exag if exag is not None else float(os.environ.get("VOICE_EXAGGERATION", "0.9")),
                     cfg_weight=0.3 if exag is not None else float(os.environ.get("VOICE_CFG", "0.4")))
    return np.asarray(wav.squeeze().cpu().numpy(), dtype=np.float32), m.sr


def noise_gate(y, sr, thr_db=-32, floor=0.06, attack=0.008, release=0.12):
    """Baja casi a cero los tramos sin voz (murmullos, respiraciones, siseo) entre palabras."""
    hop = int(0.01 * sr); n = len(y) // hop
    if n < 3: return y
    fr = y[:n * hop].reshape(n, hop)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9); db -= db.max()
    abierto = (db > thr_db).astype(np.float32)
    # mantener abierta la puerta un poco alrededor de la voz para no comerse consonantes
    k = np.ones(7, np.float32); abierto = np.minimum(1, np.convolve(abierto, k, mode="same"))
    g = np.where(abierto > 0, 1.0, floor).astype(np.float32)
    # suavizado asimétrico: abre rápido, cierra lento
    out = np.empty_like(g); cur = g[0]
    a_c, r_c = np.exp(-0.01 / attack), np.exp(-0.01 / release)
    for i, t in enumerate(g):
        c = a_c if t > cur else r_c
        cur = t + (cur - t) * c; out[i] = cur
    env = np.repeat(out, hop)
    env = np.concatenate([env, np.full(len(y) - len(env), out[-1], np.float32)])
    return (y * env).astype(np.float32)


def clean_speech(s, sr, thr_db=-32, max_gap=0.45, keep_gap=0.28):
    """Quita murmullos y ruidos fuera de la voz: recorta el principio y el final al primer y último
    tramo con voz real, acorta las pausas internas largas y silencia el ruido de fondo entre palabras."""
    if len(s) == 0: return s
    hop = int(0.02 * sr); n = len(s) // hop
    if n < 3: return s
    fr = s[:n * hop].reshape(n, hop)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    db -= db.max()
    speech = db > thr_db
    # rellenar huecos cortos (consonantes, respiraciones breves) para no cortar palabras
    idx = np.where(speech)[0]
    if len(idx) == 0: return s
    first, last = idx[0], idx[-1]
    out, i = [], max(0, first - 3)
    end = min(n, last + 15)  # 300 ms después de la última voz: no comerse la «r» o la «l» final
    while i < end:
        if not speech[i]:
            j = i
            while j < end and not speech[j]: j += 1
            gap = j - i
            if gap * hop / sr > max_gap and i > first and j < last:
                k = int(keep_gap * sr / hop)
                seg = s[i * hop:(i + k) * hop].copy() * 0.0  # pausa limpia, sin murmullo
                out.append(seg); i = j; continue
            seg = s[i * hop:j * hop].copy()
            seg *= np.interp(np.arange(len(seg)), [0, len(seg) - 1], [1, 1]) * (0.35 if gap > 4 else 1.0)
            out.append(seg); i = j
        else:
            j = i
            while j < end and speech[j]: j += 1
            out.append(s[i * hop:j * hop]); i = j
    y = np.concatenate(out).astype(np.float32)
    y = noise_gate(y, sr)
    f = min(len(y) // 4, int(0.012 * sr))
    if f > 0: y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    return y


def recortar_a_palabras(s, sr, limites, antes=0.10, despues=0.45):
    """Corta todo lo que hay antes de la primera palabra y después de la última que oyó Whisper:
    ahí viven los murmullos y respiraciones que la voz B agrega al principio y al final de cada frase."""
    if not limites: return s
    a = max(0, int((limites[0] - antes) * sr)); b = min(len(s), int((limites[1] + despues) * sr))
    # después de la última palabra: cortar en el primer silencio (60 ms), así no entra una «a» suelta
    # (120 ms de silencio: la «p» o la «t» de «séptima» hacen cortes más breves y no son el final)
    h = int(0.02 * sr); fin = int((limites[1] + 0.08) * sr); ref = np.max(np.abs(s)) + 1e-9; quietos = 0
    for i in range(fin, b - h, h):
        if 20 * np.log10(np.sqrt(np.mean(s[i:i + h] ** 2)) / ref + 1e-9) < -40:
            quietos += 1
            if quietos >= 6: b = i - 5 * h + int(0.06 * sr); break
        else:
            quietos = 0
    if b - a < int(0.3 * sr): return s
    y = s[a:b].copy(); f = min(len(y) // 4, int(0.015 * sr))
    y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    return y


TEMPO = float(os.environ.get("VOICE_TEMPO", "1.0"))  # 1.0 = velocidad natural (se puede acelerar sin cambiar el tono)

def acelerar(y, sr):
    """Acelera la voz sin cambiar el tono (atempo de ffmpeg). Ayuda a que el Reel entre en un minuto."""
    if abs(TEMPO - 1) < 0.01 or len(y) < sr // 4: return y
    import subprocess, tempfile, soundfile as sf
    try:
        from imageio_ffmpeg import get_ffmpeg_exe; ff = get_ffmpeg_exe()
    except Exception:
        ff = "ffmpeg"
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.wav"), os.path.join(d, "b.wav")
        sf.write(a, y, sr)
        r = subprocess.run([ff, "-loglevel", "error", "-y", "-i", a, "-filter:a", f"atempo={TEMPO}", b])
        if r.returncode: return y
        z, _ = sf.read(b, dtype="float32")
    return z.astype(np.float32)


PULIR = os.environ.get("VOICE_PULIR", "1") == "1"

def pulir(y, sr):
    """Saca el siseo de fondo y le da calidez a la voz: quita graves sucios, suma cuerpo en los medios-graves,
    suaviza la zona metálica (3–8 kHz) y comprime un poco para que suene pareja y cercana."""
    if not PULIR or len(y) < sr // 4: return y
    try:
        import noisereduce as nr
        y = nr.reduce_noise(y=y, sr=sr, stationary=True, prop_decrease=0.5).astype(np.float32)
    except Exception:
        pass
    try:
        from scipy.signal import sosfilt, butter
    except Exception:
        return y
    def biquad(kind, f0, gain_db=0.0, q=0.707):
        A = 10 ** (gain_db / 40); w = 2 * np.pi * f0 / sr; c, s_ = np.cos(w), np.sin(w); al = s_ / (2 * q)
        if kind == "peak":
            b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
        else:  # shelves
            sq = 2 * np.sqrt(A) * al
            if kind == "low":
                b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
                a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
            else:
                b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
                a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
        b, a = np.array(b) / a[0], np.array(a) / a[0]
        return np.concatenate([b, a])[None, :]
    sos = np.vstack([butter(2, 75, "highpass", fs=sr, output="sos"),
                     biquad("low", 220, +2.5),        # cuerpo
                     biquad("peak", 3200, -2.5, 1.0),  # menos metálico
                     biquad("high", 9000, -1.0)])      # apenas menos siseo: la «f» y la «s» viven en los agudos
    y = sosfilt(sos, y).astype(np.float32)
    # compresión suave (2.5:1 por encima de -18 dB)
    hop = max(1, int(0.005 * sr)); n = len(y) // hop
    if n > 2:
        env = np.sqrt(np.convolve((y[:n * hop] ** 2).reshape(n, hop).mean(1), np.ones(6) / 6, "same")) + 1e-9
        env /= env.max(); db = 20 * np.log10(env)
        gr = np.where(db > -18, (db + 18) * (1 / 2.5 - 1), 0.0)
        g = np.repeat(10 ** (gr / 20), hop); g = np.concatenate([g, np.full(len(y) - len(g), g[-1])])
        y = (y * g).astype(np.float32)
    return y


# ---------- control por escucha (Whisper) ----------
# Después de generar cada frase con la voz B, un reconocedor de voz la transcribe y se compara con el texto.
# Si no coincide (palabras repetidas, letras mal dichas, murmullos), se regenera. Requiere faster-whisper;
# si no está instalado, se omite el control.
VOICE_CHECK = os.environ.get("VOICE_CHECK", "1") == "1"
_wh = None
NUM = {"1": "uno", "2": "dos", "3": "tres", "4": "cuatro", "5": "cinco", "6": "seis", "7": "siete", "8": "ocho",
       "9": "nueve", "10": "diez", "11": "once", "12": "doce", "13": "trece"}

def _whisper():
    global _wh
    if _wh is None:
        try:
            from faster_whisper import WhisperModel
            _wh = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        except Exception as e:
            print(f"  (control por escucha desactivado: {e})", flush=True); _wh = False
    return _wh

def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", t.lower()); t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9ñ ]+", " ", t)
    LET = {"c": "ce", "d": "de", "f": "efe", "g": "ge", "b": "be", "je": "ge", "si": "si"}
    return [LET.get(w, NUM.get(w, w)) for w in t.split()]

UMBRAL = float(os.environ.get("VOICE_UMBRAL", "0.82"))  # cuánto tiene que coincidir lo que se oye con el texto
CLAVE = {"menor", "mayor", "bemol", "bemoles", "sostenido", "triada", "septima", "tercera", "quinta",
         "cuarta", "segunda", "sexta", "novena", "disminuido", "aumentado", "suspendido", "intervalos", "acordes",
         "disminuidos", "aumentados", "suspendidos", "barra", "bajo", "subimos", "bajamos", "viste", "sus",
         "nota", "notas", "nombres", "tecla", "teclas", "traste", "trastes"}
ULTIMOS_LIMITES = None  # (inicio, fin) en segundos de la última frase reconocida

def puntuar(audio, sr, texto):
    """0..1: cuánto se parece lo que se oye al texto. None si no hay reconocedor."""
    m = _whisper()
    if not m: return None
    a16 = np.interp(np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / sr)), np.arange(len(audio)), audio).astype(np.float32)
    segs, _ = m.transcribe(a16, language="es", beam_size=1, vad_filter=False, condition_on_previous_text=False,
                           word_timestamps=True)
    segs = list(segs)
    global ULTIMOS_LIMITES
    pal = [w for x in segs for w in (getattr(x, "words", None) or [])]
    ULTIMOS_LIMITES = (pal[0].start, pal[-1].end) if pal else None
    oido = _norm(" ".join(x.text for x in segs)); esperado = _norm(texto)
    # cola basura después de la última palabra («disminuida aia», «novena y nove»): si la última palabra del
    # texto aparece entre las 3 últimas oídas, se corta ahí (el recorte usa ese final) y la cola no cuenta
    if pal and esperado:
        pn = [(_norm(w.word) or [""])[-1] for w in pal]
        fin = [i for i in range(max(0, len(pn) - 3), len(pn)) if pn[i] == esperado[-1]]
        if fin and fin[-1] < len(pn) - 1:
            sobra = len(pn) - 1 - fin[-1]
            ULTIMOS_LIMITES = (pal[0].start, pal[fin[-1]].end)
            oido = oido[:len(oido) - sobra] if sobra < len(oido) else oido
        elif pn[-1] != esperado[-1] and esperado[-1] in oido:
            oido = oido + ["<cola>"]  # termina en algo que no es la última palabra: penaliza vía ratio
    import difflib
    ratio = difflib.SequenceMatcher(None, esperado, oido).ratio()
    # palabra repetida seguida («abierto abierto») que no está así en el texto
    pares = lambda ws: {(a, b) for a, b in zip(ws, ws[1:]) if a == b}
    if pares(oido) - pares(esperado): ratio *= 0.6
    # un pedazo de 2 o 3 palabras repetido seguido («y si bemol y si bemol») que el texto no repite
    def repetidos(ws):
        return {tuple(ws[i:i + n]) for n in (2, 3) for i in range(len(ws) - 2 * n + 1) if ws[i:i + n] == ws[i + n:i + 2 * n]}
    if repetidos(oido) - repetidos(esperado): ratio *= 0.6
    if len(oido) > len(esperado) * 1.35 + 1: ratio *= 0.6  # sobran palabras: repitió algo
    if len(esperado) <= 7 and len(oido) > len(esperado): ratio *= 0.6  # frase corta (eslogan): ni una palabra de más
    # palabras clave de música que tienen que oírse completas («meno», «bemo», «tiada» no valen)
    faltan = [w for w in esperado if w in CLAVE and w not in oido]
    if faltan: ratio *= 0.6
    # notas que se oyen de más (p. ej. agrega un «mi» que no está en el texto)
    NOTAS = {"do", "re", "mi", "fa", "sol", "la", "si"}
    for n_ in NOTAS:
        if oido.count(n_) > esperado.count(n_) and n_ not in ("la", "si"): ratio *= 0.6
    return ratio


# Frases que se repiten en todos los vídeos: se graban una vez, se elige la mejor toma y se usa siempre esa
# (assets/voz/fijas/). Si el archivo no está, se generan como cualquier otra frase.
FIJAS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets", "voz", "fijas")
FIJAS = {"eslogan.wav": "¡Te lo explico en un minutito!", "cierre.wav": "¡Seguí a Minutito Musical para no perdértelo!"}

def _fija(nombre):
    fn = os.path.join(FIJAS_DIR, nombre)
    if not os.path.exists(fn): return None
    import soundfile as sf
    y, sr = sf.read(fn, dtype="float32")
    if y.ndim > 1: y = y.mean(axis=1)
    if sr != SR_OUT:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=SR_OUT)
    return (y / (np.max(np.abs(y)) + 1e-9) * 0.8).astype(np.float32)

def speak(text, cache_dir=None):
    """Devuelve audio float32 mono a 44.1 kHz, recortado y normalizado. Las frases fijas (eslogan, cierre)
    salen de su grabación elegida; si la frase tiene más texto, ese resto se genera y se pega delante."""
    for nombre, frase in FIJAS.items():
        if frase in text:
            fija = _fija(nombre)
            if fija is None: break
            antes = text.split(frase)[0].strip()
            if not antes: return fija
            return np.concatenate([_speak(antes, cache_dir), np.zeros(int(0.18 * SR_OUT), np.float32), fija])
    return _speak(text, cache_dir)

def _speak(text, cache_dir=None):
    tag = (f"cb|{os.path.basename(VOICE_REF)}|{os.environ.get('VOICE_EXAGGERATION', '0.9')}|{os.environ.get('VOICE_CFG', '0.4')}|{PULIR}"
           if ENGINE == "chatterbox" else f"{VOICE}|{SPEED}|{SESEO}")
    dicho = to_text(text) if ENGINE == "chatterbox" else re.sub(BATERIA_VOZ[0][0], BATERIA_VOZ[0][1], text)
    for a, b in BATERIA_VOZ[1:]: dicho = re.sub(a, b, dicho)
    key = hashlib.sha1(f"v12|{tag}|{text}|{dicho}".encode()).hexdigest()[:16] if tipo_pregunta(text) else \
        hashlib.sha1(f"v11|{tag}|{text}|{dicho}".encode()).hexdigest()[:16]
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        fn = os.path.join(cache_dir, key + ".npy")
        if os.path.exists(fn):
            return np.load(fn)
    if ENGINE == "chatterbox":
        # la voz B a veces repite palabras: si el audio dura mucho más de lo esperado, se regenera
        palabras = len(to_text(text).split())
        esperado = 0.42 * palabras + 0.8
        mejor = None
        pregunta = tipo_pregunta(text)
        slogan = bool(SLOGAN_RE.search(text)) or pregunta is not None  # eslogan y preguntas: con más énfasis
        medir = (lambda y_, sr_: subida_final(y_, sr_)) if pregunta == "si_no" else expresividad
        tomas = []  # varias tomas buenas y gana la más expresiva (o la que más sube, si es pregunta de sí o no)
        for intento in range(6 if slogan else 4):
            s, sr = _speak_chatterbox(text, SLOGAN_EXAG if slogan else None)
            s = np.asarray(s, np.float32)
            dur = len(clean_speech(s, sr)) / sr
            if dur > esperado * 1.9 + 1.0:
                print(f"  ↻ salió demasiado larga ({dur:.1f}s, esperado ~{esperado:.1f}s): se regenera", flush=True)
                if mejor is None: mejor = (0.0, s, sr)
                continue
            s = clean_speech(s, sr)
            nota = puntuar(s, sr, to_text(text)) if VOICE_CHECK else None
            s = recortar_a_palabras(s, sr, ULTIMOS_LIMITES if nota is not None else None)
            if nota is None: mejor = (1.0, s, sr); break
            if mejor is None or nota > mejor[0]: mejor = (nota, s, sr)
            if slogan and nota >= UMBRAL:
                tomas.append((medir(s, sr), s, sr))
                if len(tomas) < 3: continue
                e, s, sr = max(tomas, key=lambda x: x[0]); mejor = (nota, s, sr)
                print(f"  ★ {'pregunta' if pregunta else 'eslogan'}: elegida la mejor toma ({e:.1f} st)", flush=True); break
            if nota >= UMBRAL: break
            print(f"  ↻ no se entiende bien (coincidencia {nota:.0%}): se regenera", flush=True)
        if slogan and tomas and len(tomas) < 3:
            e, s0, sr0 = max(tomas, key=lambda x: x[0]); mejor = (max(mejor[0], UMBRAL), s0, sr0)
        nota, s, sr = mejor
        if nota < UMBRAL: print(f"  ⚠️ mejor intento con {nota:.0%} de coincidencia: revisá esta frase en el vídeo", flush=True)
    else:
        s, sr = _kokoro().create(to_phonemes(text), voice=VOICE, speed=SPEED, lang="es", is_phonemes=True)
    s = np.asarray(s, dtype=np.float32)
    n = int(len(s) * SR_OUT / sr)
    s = np.interp(np.linspace(0, len(s) - 1, n), np.arange(len(s)), s).astype(np.float32)
    if ENGINE != "chatterbox": s = clean_speech(s, SR_OUT)  # la voz B ya se limpió y recortó arriba
    s = acelerar(s, SR_OUT)
    s = pulir(s, SR_OUT)
    s = s / (np.max(np.abs(s)) + 1e-9) * 0.8
    if cache_dir:
        np.save(fn, s)
    return s
