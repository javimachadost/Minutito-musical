"""Diseño sonoro jazz, sintetizado aquí mismo (sin muestras ajenas ni licencias):

- intro y cierre: Rhodes con un ii–V–I (Dm9 → G13 → Cmaj9) y contrabajo, sin platillo
- (opcional, desactivado) fondo de ride y escobillas: variable JAZZ_FONDO=1
- tiza: rasgueo de tiza cuando se escribe un título o un subtítulo nuevo
- borrador: barrido suave en cada cambio de escena
- cierre: acorde Cmaj9 con contrabajo
"""
import numpy as np

SR = 44100
BPM = float(__import__("os").environ.get("JAZZ_BPM", "116"))
BEAT = 60 / BPM
RNG = np.random.default_rng(12)


def _t(d): return np.arange(int(d * SR)) / SR
def _hz(m): return 440 * 2 ** ((m - 69) / 12)

def _bandnoise(d, lo, hi, seed=0):
    rng = np.random.default_rng(seed); n = rng.normal(0, 1, int(d * SR)).astype(np.float32)
    F = np.fft.rfft(n); f = np.fft.rfftfreq(len(n), 1 / SR)
    F[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(F, len(n)).astype(np.float32)
    return y / (np.abs(y).max() + 1e-9)

def _add(buf, sig, t0, gain=1.0):
    i = int(t0 * SR)
    if i >= len(buf) or i + len(sig) <= 0: return
    a, b = max(0, i), min(len(buf), i + len(sig))
    buf[a:b] += sig[a - i:b - i] * gain

# ---------- instrumentos ----------
def rhodes(m, d=2.2, vel=0.5):
    t = _t(d); f = _hz(m)
    idx = 1.6 * np.exp(-t * 3.5)  # índice FM que decae: ataque "campana" del Rhodes
    y = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    y += 0.25 * np.sin(2 * np.pi * f * 14 * t) * np.exp(-t * 40)  # golpe del martillo
    env = np.minimum(t / 0.004, 1) * np.exp(-t * 1.3)
    rel = np.ones_like(t); r = int(0.3 * SR); rel[-r:] = np.linspace(1, 0, r)
    trem = 1 + 0.12 * np.sin(2 * np.pi * 4.5 * t)
    return (y * env * rel * trem * vel).astype(np.float32)

def rhodes_chord(ms, d=2.2, vel=0.22, strum=0.012):
    out = np.zeros(int((d + strum * len(ms)) * SR), np.float32)
    for i, m in enumerate(ms): _add(out, rhodes(m, d, vel), i * strum)
    return out

def upright(m, d=0.9, vel=0.55):
    t = _t(d); f = _hz(m)
    y = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) * np.exp(-t * 6) + 0.2 * np.sin(6 * np.pi * f * t) * np.exp(-t * 9)
    env = np.minimum(t / 0.01, 1) * np.exp(-t * 3.2)
    thump = _bandnoise(0.05, 60, 400, int(m)) * np.exp(-_t(0.05) * 80) * 0.4
    y[:len(thump)] += thump
    rel = np.ones_like(t); r = int(0.08 * SR); rel[-r:] = np.linspace(1, 0, r)
    return (y * env * rel * vel).astype(np.float32)

_RIDE = None
def ride(vel=0.12):
    global _RIDE
    if _RIDE is None:
        t = _t(1.4)
        parts = sum(np.sin(2 * np.pi * f * t + RNG.uniform(0, 6)) * a for f, a in
                    [(3150, 1), (4230, .8), (5370, .7), (6720, .5), (8100, .4), (9480, .3)])
        hiss = _bandnoise(1.4, 6000, 14000, 5)
        _RIDE = ((parts / 3.7 + 0.5 * hiss) * np.exp(-t * 3.2) * np.minimum(t / 0.002, 1)).astype(np.float32)
    return _RIDE * vel

def brush_slap(vel=0.12):
    t = _t(0.18); return (_bandnoise(0.18, 1500, 7000, 9) * np.exp(-t * 28) * vel).astype(np.float32)

def brush_swish(d, vel=0.05, seed=0):
    t = _t(d); n = _bandnoise(d, 2000, 7500, seed)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
    return (n * env * vel).astype(np.float32)

def chalk(d=0.55, vel=0.07, seed=0):
    """Tiza en la pizarra: ráfagas cortas de ruido agudo, como letras."""
    rng = np.random.default_rng(seed); t = _t(d)
    n = _bandnoise(d, 1800, 6500, seed + 100)
    gate = np.zeros_like(t); i = 0
    while i < len(t):
        L = int(rng.uniform(0.02, 0.07) * SR); gate[i:i + L] = rng.uniform(0.4, 1.0); i += L + int(rng.uniform(0.005, 0.03) * SR)
    gate = np.convolve(gate, np.ones(80) / 80, mode="same")
    fade = np.minimum(1, np.minimum(t / 0.03, (d - t) / 0.08))
    return (n * gate * fade * vel).astype(np.float32)

def eraser(d=0.35, vel=0.06, seed=0):
    t = _t(d); n = _bandnoise(d, 300, 2500, seed + 200)
    return (n * np.sin(np.pi * t / d) ** 2 * vel).astype(np.float32)

# ---------- piezas ----------
INTRO = 1.6  # segundos de intro antes de la primera frase

def intro_sting(percusion=False):
    """ii–V–I en Do: Dm9 → G13 → Cmaj9, con contrabajo (≈1.6 s + cola). Sin platillo salvo que se pida."""
    buf = np.zeros(int(3.4 * SR), np.float32); b = 0.38
    _add(buf, rhodes_chord([53, 57, 60, 64]), 0.0)        # Dm9 sin raíz: Fa La Do Mi
    _add(buf, upright(38), 0.0)                            # Re
    _add(buf, rhodes_chord([53, 59, 64, 69], 1.6), b * 2)  # G13: Fa Si Mi La
    _add(buf, upright(43), b * 2)                          # Sol
    _add(buf, rhodes_chord([52, 55, 59, 62], 2.6), b * 4)  # Cmaj9: Mi Sol Si Re
    _add(buf, upright(36, 1.4), b * 4)                     # Do
    if percusion:
        for k in range(5):
            _add(buf, ride(0.10), k * b)
            if k % 2: _add(buf, brush_slap(0.10), k * b)
        _add(buf, brush_swish(b * 4, 0.05, 1), 0)
    return buf

OUTRO = 3.0  # segundos que se agregan al final para que cierre con el mismo ii–V–I de la intro

def outro_sting():
    """El cierre repite el ii–V–I de la intro: el vídeo termina como empieza."""
    return intro_sting()

def bed(total, seed=3):
    """Ride + escobillas con swing, sin alturas definidas."""
    buf = np.zeros(int(total * SR), np.float32); t = 0.0; k = 0
    sw = BEAT * 2 / 3  # corchea swing
    while t < total:
        _add(buf, ride(0.075), t)                          # 1, 2, 3, 4
        if k % 2 == 1:
            _add(buf, ride(0.045), t + sw)                 # "da" del ding-da-ding
            _add(buf, brush_slap(0.05), t)                 # 2 y 4
        if k % 4 == 0:
            _add(buf, brush_swish(BEAT * 4, 0.022, seed + k), t)
        t += BEAT; k += 1
    return buf

# Progresiones suaves para el fondo (MIDI: bajo, voicing de Rhodes). Cambian cada 2 compases.
PROGRESIONES = [
    [(50, [60, 65, 69, 72]), (43, [59, 64, 65, 69]), (48, [59, 62, 64, 67]), (45, [60, 64, 67, 71])],  # Dm9 G13 Cmaj9 Am9
    [(48, [59, 62, 64, 67]), (45, [60, 64, 67, 71]), (50, [60, 65, 69, 72]), (43, [59, 64, 65, 69])],  # Cmaj9 Am9 Dm9 G13
    [(53, [57, 60, 64, 67]), (52, [55, 59, 62, 65]), (50, [60, 65, 69, 72]), (43, [59, 62, 65, 69])],  # Fmaj9 Em7 Dm9 G9
    [(48, [59, 62, 64, 67]), (53, [57, 60, 64, 67]), (52, [55, 59, 62, 65]), (45, [60, 64, 67, 71])],  # Cmaj9 Fmaj9 Em7 Am9
]

def _lowpass(y, fc):
    a = np.exp(-2 * np.pi * fc / SR); out = np.empty_like(y); z = 0.0
    # filtro de un polo (vectorizado por bloques sería más rápido, pero el fondo es corto)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], y).astype(np.float32)

def bed_musical(total, seed=0):
    """Fondo musical tranquilo: Rhodes suave con acordes que cambian y un contrabajo en dos tiempos.
    Sin platillos ni percusión. Cada vídeo usa una progresión distinta según su número."""
    rng = np.random.default_rng(seed)
    prog = PROGRESIONES[seed % len(PROGRESIONES)]
    buf = np.zeros(int((total + 3) * SR), np.float32)
    compas = BEAT * 4; t = 0.0; k = 0
    while t < total:
        bajo, voicing = prog[(k // 2) % len(prog)]
        if k % 2 == 0:  # el acorde suena al principio de cada par de compases, y se repite suave en el segundo
            _add(buf, rhodes_chord(voicing, compas * 2, vel=0.05, strum=0.03), t)
        else:
            _add(buf, rhodes_chord(voicing[1:], compas, vel=0.03, strum=0.05), t + BEAT * 2.5)
        # contrabajo: tiempos 1 y 3, con una nota de paso hacia el próximo acorde
        sig = prog[((k + 1) // 2) % len(prog)][0]
        notas = [bajo, bajo + 7] if k % 2 == 0 else [bajo, sig + (1 if rng.random() < .5 else -1)]
        for i, m in enumerate(notas):
            _add(buf, upright(m, BEAT * 1.8, vel=0.16), t + i * BEAT * 2)
        t += compas; k += 1
    buf = _lowpass(buf[:int(total * SR)], 2500) * float(__import__("os").environ.get("FONDO_VOLUMEN", "0.75"))
    f = int(1.0 * SR); buf[:f] *= np.linspace(0, 1, f); buf[-f:] *= np.linspace(1, 0, f)
    return buf

VOZ_FONDO = float(__import__("os").environ.get("FONDO_BAJO_VOZ", "0.45"))  # volumen del fondo mientras habla

def ducking(total, voice_spans, chord_spans, soft_spans):
    """Envolvente del colchón: 0 con acordes de ejemplo, el nivel de la voz con notas suaves debajo, 1 en silencio."""
    n = int(total * SR); env = np.ones(n, np.float32)
    def setv(spans, v, pad=0.12):
        for a, b in spans:
            i, j = max(0, int((a - pad) * SR)), min(n, int((b + pad) * SR)); env[i:j] = np.minimum(env[i:j], v)
    # con notas sueltas debajo de la voz, el fondo queda como bajo la voz (antes 0.25: casi no se oía en
    # los vídeos donde suenan notas en casi todas las frases)
    setv(voice_spans, VOZ_FONDO); setv(soft_spans, VOZ_FONDO); setv(chord_spans, 0.0, 0.2)
    k = int(0.08 * SR); env = np.convolve(env, np.ones(k) / k, mode="same").astype(np.float32)
    return env


def _pluck(m, d, seed=0):
    """Cuerda pulsada (Karplus-Strong)."""
    n = int(d * SR); f = _hz(m); per = max(2, int(SR / f))
    rng = np.random.default_rng(int(m) + seed)
    buf = rng.uniform(-1, 1, per).astype(np.float32); out = np.empty(n, np.float32)
    for i in range(n):
        out[i] = buf[i % per]
        buf[i % per] = 0.5 * (buf[i % per] + buf[(i + 1) % per]) * 0.996
    return out

SF2 = [__import__("os").environ.get("GUITARRA_SF2", ""), "/usr/share/sounds/sf2/FluidR3_GM.sf2"]

def _fluid(prog, notas, d, det=0, retraso=0.0, banco=None):
    """Toca notas con un banco de sonidos grabados (FluidR3, licencia MIT) usando fluidsynth."""
    import os, shutil, subprocess, tempfile, soundfile as sf
    import mido
    sf2 = banco if banco and os.path.exists(banco) else next((s for s in SF2 if s and os.path.exists(s)), None)
    if not sf2 or not shutil.which("fluidsynth"): return None
    with tempfile.TemporaryDirectory() as tmp:
        mid = mido.MidiFile(ticks_per_beat=480); tr = mido.MidiTrack(); mid.tracks.append(tr)
        tr.append(mido.MetaMessage("set_tempo", tempo=500000))  # 1 tick = 1/960 s
        tr.append(mido.Message("program_change", program=prog, time=0))
        if det: tr.append(mido.Message("pitchwheel", pitch=det, time=0))
        for i, n in enumerate(notas):
            tr.append(mido.Message("note_on", note=int(n), velocity=118, time=int(retraso * 960) if i == 0 else 6))
        tr.append(mido.Message("note_off", note=int(notas[0]), velocity=0, time=int(d * 960)))
        for n in notas[1:]: tr.append(mido.Message("note_off", note=int(n), velocity=0, time=0))
        tr.append(mido.MetaMessage("end_of_track", time=500))
        mid.save(os.path.join(tmp, "g.mid"))
        r = subprocess.run(["fluidsynth", "-ni", "-g", "0.8", "-r", str(SR), "-F", os.path.join(tmp, "g.wav"), sf2,
                            os.path.join(tmp, "g.mid")], capture_output=True)
        if r.returncode: return None
        y, _ = sf.read(os.path.join(tmp, "g.wav"), dtype="float32")
    return y.mean(axis=1) if y.ndim > 1 else y

def _peq(y, f0, g, q):
    from scipy.signal import lfilter
    w = 2 * np.pi * f0 / SR; A = 10 ** (g / 40); al = np.sin(w) / (2 * q)
    b = [1 + al * A, -2 * np.cos(w), 1 - al * A]; a = [1 + al / A, -2 * np.cos(w), 1 - al / A]
    return lfilter(np.array(b) / a[0], np.array(a) / a[0], y)

def _amp_marshall(y):
    """Amplificador valvular de alta ganancia estilo Marshall: pedal de medios, dos etapas de válvulas y caja 4x12."""
    from scipy.signal import butter, sosfilt
    y = y / (np.max(np.abs(y)) + 1e-9)
    y = sosfilt(butter(2, 80, "highpass", fs=SR, output="sos"), y)
    y = _peq(y, 800, 6, 0.7)
    for gan, bias in [(8, 0.2), (6, 0.1)]:
        y = np.tanh(gan * y + bias) - np.tanh(bias)
        y = sosfilt(butter(1, [60, 7000], "bandpass", fs=SR, output="sos"), y)
    for f0, g, q in [(700, 3, 0.8), (3200, 3, 1.0)]: y = _peq(y, f0, g, q)
    y = sosfilt(butter(4, 5200, "lowpass", fs=SR, output="sos"), y)
    y = _peq(_peq(y, 2400, 3, 1.5), 120, 2, 0.8)
    return y

def guitarra_clasica(ms, paso=0.45, vel=0.5):
    """Guitarra criolla (nylon) grabada, nota por nota (banco TimGM6mb, elegido por Javi). Respaldo: cuerda sintetizada."""
    y = _fluid(24, [ms[0]], 1.6, banco="/usr/share/sounds/sf2/TimGM6mb.sf2")
    out = np.zeros(int((paso * len(ms) + 1.8) * SR), np.float32)
    for i, m in enumerate(ms):
        s = _fluid(24, [m], 1.4, banco="/usr/share/sounds/sf2/TimGM6mb.sf2")
        if s is None: s = _pluck(m, 1.4, i)
        o = int(i * paso * SR); n = min(len(s), len(out) - o); out[o:o + n] += s[:n]
    return (out / (np.max(np.abs(out)) + 1e-9) * vel).astype(np.float32)

def guitarra_distorsion(ms, d=1.8, vel=0.5):
    """Power chord en guitarra eléctrica: guitarra limpia grabada (dos tomas) por un amplificador valvular estilo
    Marshall. Si no hay fluidsynth, una guitarra sintetizada de respaldo."""
    L = _fluid(27, ms, d); R = _fluid(27, ms, d, det=60, retraso=0.012)
    if L is not None and R is not None:
        n = min(len(L), len(R)); y = _amp_marshall(L[:n]) + _amp_marshall(R[:n])
        out = y.copy()
        for dl, gn in [(0.029, 0.08), (0.043, 0.06), (0.071, 0.05)]:
            k = int(dl * SR); out[k:] += y[:-k] * gn
        out = _peq(_peq(out, 110, 5, 0.7), 3000, -3, 1.0)  # más grave y menos chillón
        out = out[:int((d + 0.4) * SR)]
        env = np.ones_like(out); r = int(min(0.8, 0.3 * d) * SR); env[-r:] = np.linspace(1, 0, r) ** 1.5  # se apaga despacio
        return (out * env / (np.max(np.abs(out)) + 1e-9) * vel).astype(np.float32)
    from scipy.signal import butter, sosfilt
    y = np.zeros(int(d * SR), np.float32)
    for i, m in enumerate(ms):  # rasgueo hacia abajo: la nota grave primero
        s = _pluck(m, d - i * 0.012, i); o = int(i * 0.012 * SR); y[o:o + len(s)] += s
    y = np.tanh(y * 9.0)                                    # distorsión
    y = sosfilt(butter(2, [90, 4200], "bandpass", fs=SR, output="sos"), y)  # parlante de guitarra
    y = sosfilt(butter(2, 2600, "lowpass", fs=SR, output="sos"), y)
    env = np.ones_like(y); r = int(0.15 * SR); env[-r:] = np.linspace(1, 0, r)
    y = y * env; y = y / (np.max(np.abs(y)) + 1e-9) * vel
    return y.astype(np.float32)


def pad(ms, d=4.0, vel=0.06):
    """Acorde sostenido y suave (de fondo, para escuchar el color de un modo sobre su acorde)."""
    t = _t(d); out = np.zeros(len(t), np.float32)
    env = np.minimum(t / 0.25, 1) * np.clip((d - t) / 0.6, 0, 1)
    for m in ms:
        f = _hz(m)
        y = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
        out += (y * (1 + 0.04 * np.sin(2 * np.pi * 0.7 * t))).astype(np.float32)
    return (out * env * vel).astype(np.float32)
