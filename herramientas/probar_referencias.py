"""Arma voces de referencia a partir de grabaciones REALES de mujeres argentinas (OpenSLR 61, CC BY-SA 4.0)
y genera la misma frase con cada una, para elegir la más cálida.

Uso: python herramientas/probar_referencias.py <carpeta_del_dataset> <carpeta_salida> [cantidad]
"""
import os, sys, glob, collections
import numpy as np, soundfile as sf

FRASES = [
    "¡Hola! ¿Sabías que con solo cuatro acordes podés tocar miles de canciones?",
    "¡Te lo explico en un minutito!",
    "Si bajamos la quinta medio tono, tenemos el acorde disminuido: [Do], [Mi] bemol y [Sol] bemol.",
]

def recortar(y, sr, thr=0.02):
    idx = np.where(np.abs(y) > thr * np.abs(y).max())[0]
    return y[max(0, idx[0] - int(.05 * sr)): idx[-1] + int(.1 * sr)] if len(idx) else y

def armar_referencia(archivos, objetivo=14.0):
    partes, total, sr0 = [], 0.0, None
    for f in archivos:
        y, sr = sf.read(f, dtype="float32")
        if y.ndim > 1: y = y.mean(1)
        dur = len(y) / sr
        if not 3.0 <= dur <= 8.0: continue
        sr0 = sr0 or sr
        if sr != sr0: continue
        y = recortar(y, sr); y = y / (np.abs(y).max() + 1e-9) * 0.8
        partes += [y, np.zeros(int(0.35 * sr), np.float32)]; total += len(y) / sr
        if total >= objetivo: break
    return (np.concatenate(partes), sr0) if partes else (None, None)

def main():
    base, salida = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    os.makedirs(salida, exist_ok=True)
    wavs = glob.glob(os.path.join(base, "**", "*.wav"), recursive=True)
    por_voz = collections.defaultdict(list)
    for w in wavs: por_voz[os.path.basename(w).split("_")[1]].append(w)
    elegidas = sorted(por_voz, key=lambda k: -len(por_voz[k]))[:n]
    print(f"{len(wavs)} grabaciones, {len(por_voz)} voces; pruebo {elegidas}", flush=True)
    import reels.voice as v
    voces = [("actual", v.VOICE_REF)]
    for i, k in enumerate(elegidas, 1):
        ref, sr = armar_referencia(sorted(por_voz[k]))
        if ref is None: continue
        fn = os.path.join(salida, f"voz-{i:02d}-referencia.wav"); sf.write(fn, ref, sr)
        voces.append((f"voz-{i:02d}", fn))
        print(f"voz-{i:02d} = hablante {k}", flush=True)
    for nombre, ref in voces:
        v.VOICE_REF = ref
        audio = []
        for fr in FRASES:
            audio += [v.speak(fr), np.zeros(int(0.35 * v.SR_OUT), np.float32)]
        sf.write(os.path.join(salida, f"{nombre}-prueba.wav"), np.concatenate(audio), v.SR_OUT)
        print(f"✓ {nombre}", flush=True)

if __name__ == "__main__":
    main()
