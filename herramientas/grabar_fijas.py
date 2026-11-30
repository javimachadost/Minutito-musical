"""Graba varias tomas del eslogan y del cierre para elegir la mejor de oído.
Uso: python -m herramientas.grabar_fijas <carpeta_salida> [tomas]
La elegida se guarda como assets/voz/fijas/eslogan.wav o cierre.wav y se usa en todos los vídeos."""
import os, sys
import soundfile as sf

def main():
    salida = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    os.makedirs(salida, exist_ok=True)
    import reels.voice as v
    for nombre, frase in v.FIJAS.items():
        base = nombre[:-4]
        for k in range(1, n + 1):
            y = v._speak(frase)  # sin caché: cada toma sale distinta
            sf.write(os.path.join(salida, f"{base}-{k}.wav"), y, v.SR_OUT)
            print(f"✓ {base}-{k}", flush=True)

if __name__ == "__main__":
    main()
