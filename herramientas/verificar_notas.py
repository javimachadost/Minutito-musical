"""Comprueba la regla de congruencia piano / guitarra / pentagrama con casos conocidos y revisa todos los guiones.
Uso: python herramientas/verificar_notas.py"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reels.theory import posiciones, escrito, parse_note, Note, nombre_midi
from reels.render import compile_spec

def nota(s):
    L, a, m = parse_note(s); return Note(L, a, m)

CASOS = [  # (altura que suena, instrumento, dónde se toca, cómo se escribe)
    ("C4", "guitarra", (2, 1), "C5"),   # 2ª cuerda, traste 1: suena el Do central, se escribe una octava arriba
    ("C3", "guitarra", (5, 3), "C4"),   # 5ª cuerda, traste 3: se escribe en el Do central (línea adicional abajo)
    ("C3", "guitarra", (6, 8), "C4"),
    ("G2", "guitarra", (6, 3), "G3"),   # Sol de la 6ª cuerda: debajo de la 2ª línea adicional de abajo
    ("E2", "guitarra", (6, 0), "E3"),   # 6ª al aire
    ("E4", "guitarra", (1, 0), "E5"),   # 1ª al aire
    ("E1", "bajo", (4, 0), "E2"),
]
fallas = []
for suena, inst, pos, escrita in CASOS:
    m = nota(suena).midi
    if pos not in posiciones(m, inst): fallas.append(f"{suena} en {inst}: no aparece en cuerda {pos[0]}, traste {pos[1]}")
    if nombre_midi(escrito(nota(suena), inst).midi) != escrita: fallas.append(f"{suena} en {inst}: se escribe {escrita}")
for f in sorted(glob.glob("episodios/*.json") + glob.glob("episodios/nuevos/*.json")):
    try: compile_spec(json.load(open(f)))
    except ValueError as e: fallas.append(f"{f}: {e}")
print("\n".join(fallas) if fallas else "Todo coincide: piano, guitarra y pentagrama.")
sys.exit(1 if fallas else 0)
