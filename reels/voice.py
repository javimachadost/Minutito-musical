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
# Voz base: Piper "daniela" (es_AR, dataset OpenSLR 61, CC BY-SA 4.0), que Chatterbox vuelve más natural
VOICE_REF = os.environ.get("VOICE_REF") or os.path.join(os.path.dirname(__file__), "..", "assets", "voz", "base_daniela.wav")
# Chatterbox lee texto normal: la tilde fuerza el acento en las notas átonas
NOTE_TXT = {"Do": "Do", "Re": "Re", "Mi": "Mí", "Fa": "Fa", "Sol": "Sol", "La": "La", "Si": "Sí"}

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

def to_text(text):
    t = re.sub(r"\[(\w+)\]", lambda m: NOTE_TXT[m.group(1)], text)
    for a, b in LETRAS_FIX: t = re.sub(a, b, t)
    return t

def _speak_chatterbox(text):
    if not os.path.exists(VOICE_REF):
        raise FileNotFoundError(f"No encuentro el audio de referencia VOICE_REF={VOICE_REF!r}")
    m = _chatterbox()
    print("  🗣️ " + to_text(text), flush=True)
    wav = m.generate(to_text(text), language_id="es", audio_prompt_path=VOICE_REF,
                     exaggeration=float(os.environ.get("VOICE_EXAGGERATION", "0.9")),
                     cfg_weight=float(os.environ.get("VOICE_CFG", "0.4")))
    return np.asarray(wav.squeeze().cpu().numpy(), dtype=np.float32), m.sr


def noise_gate(y, sr, thr_db=-24, floor=0.06, attack=0.008, release=0.06):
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


def clean_speech(s, sr, thr_db=-24, max_gap=0.45, keep_gap=0.28):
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
    end = min(n, last + 9)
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

def puntuar(audio, sr, texto):
    """0..1: cuánto se parece lo que se oye al texto. None si no hay reconocedor."""
    m = _whisper()
    if not m: return None
    a16 = np.interp(np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / sr)), np.arange(len(audio)), audio).astype(np.float32)
    segs, _ = m.transcribe(a16, language="es", beam_size=1, vad_filter=False, condition_on_previous_text=False)
    oido = _norm(" ".join(x.text for x in segs)); esperado = _norm(texto)
    import difflib
    ratio = difflib.SequenceMatcher(None, esperado, oido).ratio()
    if len(oido) > len(esperado) * 1.35 + 1: ratio *= 0.6  # sobran palabras: repitió algo
    return ratio


def speak(text, cache_dir=None):
    """Devuelve audio float32 mono a 44.1 kHz, recortado y normalizado."""
    tag = f"cb|{os.path.basename(VOICE_REF)}" if ENGINE == "chatterbox" else f"{VOICE}|{SPEED}|{SESEO}"
    key = hashlib.sha1(f"v3|{tag}|{text}".encode()).hexdigest()[:16]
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
        for intento in range(4):
            s, sr = _speak_chatterbox(text)
            s = np.asarray(s, np.float32)
            dur = len(clean_speech(s, sr)) / sr
            if dur > esperado * 1.9 + 1.0:
                print(f"  ↻ salió demasiado larga ({dur:.1f}s, esperado ~{esperado:.1f}s): se regenera", flush=True)
                if mejor is None: mejor = (0.0, s, sr)
                continue
            nota = puntuar(clean_speech(s, sr), sr, to_text(text)) if VOICE_CHECK else None
            if nota is None: mejor = (1.0, s, sr); break
            if mejor is None or nota > mejor[0]: mejor = (nota, s, sr)
            if nota >= 0.75: break
            print(f"  ↻ no se entiende bien (coincidencia {nota:.0%}): se regenera", flush=True)
        nota, s, sr = mejor
        if nota < 0.75: print(f"  ⚠️ mejor intento con {nota:.0%} de coincidencia: revisá esta frase en el vídeo", flush=True)
    else:
        s, sr = _kokoro().create(to_phonemes(text), voice=VOICE, speed=SPEED, lang="es", is_phonemes=True)
    s = np.asarray(s, dtype=np.float32)
    n = int(len(s) * SR_OUT / sr)
    s = np.interp(np.linspace(0, len(s) - 1, n), np.arange(len(s)), s).astype(np.float32)
    s = clean_speech(s, SR_OUT)
    s = s / (np.max(np.abs(s)) + 1e-9) * 0.8
    if cache_dir:
        np.save(fn, s)
    return s
