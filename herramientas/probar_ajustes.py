"""Genera las mismas frases difíciles con distintos ajustes de la voz, para elegir de oído.
Uso: python -m herramientas.probar_ajustes <carpeta_salida>"""
import os, sys
import numpy as np, soundfile as sf
from reels.theory import expand_say

FRASES = [
    "Si subimos la quinta medio tono, así nace {Caug}.",
    "¿Viste {Csus4} o {Csus2} en un cifrado y no sabés qué tocar?",
    "Sus, significa suspendido: es un acorde que no tiene tercera.",
    "Si bajamos la quinta medio tono, tenemos {Cdim}: los disminuidos.",
    "La barra en {C/E} quiere decir: [Do] con bajo en [Mi].",
    "Si ves máj siete, la séptima es mayor: {Cmaj7}.",
    "Los páuer cords son los acordes del rock.",
]
AJUSTES = [  # nombre, expresividad, cfg, limpieza
    ("A-actual", "0.9", "0.4", True),
    ("B-sin-limpieza", "0.9", "0.4", False),
    ("C-mas-clara", "0.7", "0.6", False),
    ("D-muy-clara", "0.5", "0.7", False),
]

def main():
    salida = sys.argv[1]; os.makedirs(salida, exist_ok=True)
    import reels.voice as v
    for nombre, exag, cfg, limpieza in AJUSTES:
        os.environ["VOICE_EXAGGERATION"] = exag; os.environ["VOICE_CFG"] = cfg; v.PULIR = limpieza
        audio = []
        for fr in FRASES:
            audio += [v.speak(expand_say(fr)), np.zeros(int(0.5 * v.SR_OUT), np.float32)]
        sf.write(os.path.join(salida, f"{nombre}.wav"), np.concatenate(audio), v.SR_OUT)
        print(f"✓ {nombre}", flush=True)

if __name__ == "__main__":
    main()
