"""Serie Lectura: ejercicios para leer notas en el pentagrama, cada vez más rápido.

Las notas pasan de derecha a izquierda por una franja amarilla fija. Cuando una nota llega a la franja,
suena y aparece su nombre abajo: la idea es decirla antes de que aparezca. Cada nivel va más rápido.
"""
import random
from .theory import Note, parse_note, LETTERS

ESPACIO = 250      # píxeles entre una nota y la siguiente (igual en todos los niveles: lo que cambia es la velocidad)
VENTANA = 0.45     # fracción del tiempo entre notas en que se ve el nombre (la nota todavía está en la franja)
ENTRADA = 1.4      # segundos desde que arranca el nivel hasta que la primera nota llega a la franja


def secuencia(pool, n, seed):
    """n notas al azar del grupo, sin repetir la misma dos veces seguidas (siempre igual para el mismo seed)."""
    rnd = random.Random(seed); out = []
    for _ in range(n):
        op = [p for p in pool if not out or p != out[-1]]
        out.append(rnd.choice(op))
    return out


def nota(s):
    return Note(*parse_note(s))


def dibujar(layer, d, sc, nivel, seg_t, t_scene):
    """nivel: None (solo pentagrama y franja) o dict(seq, per)."""
    from .pizarra import staff, write, line, circle, TIZA, AMARILLA, GRIS, TITLE, HAND, ease, BASE_CLAVE, W
    from PIL import ImageDraw
    box = (60, 640, 1020, 1060)
    izq, bottom, g, _ = staff(layer, d, box, None, {}, [], AMARILLA, t_scene, clave=sc.get("clave", "sol"))
    x1 = box[2]; bx = izq + (x1 - izq) * 0.38
    # la franja de lectura
    va = ease((t_scene - 0.3) / 0.5)
    # la franja va detrás de las notas (en la misma capa de tiza, dibujada antes) para no taparlas
    franja = ImageDraw.Draw(layer, "RGBA")  # mezcla con lo de abajo: las líneas del pentagrama se siguen viendo
    franja.rectangle([bx - g * 1.1, bottom - 6.2 * g, bx + g * 1.1, bottom + 2.2 * g], fill=(240, 200, 80, int(40 * va)))
    franja.polygon([(bx - g * 0.6, bottom - 7.4 * g), (bx + g * 0.6, bottom - 7.4 * g), (bx, bottom - 6.6 * g)],
              fill=(240, 200, 80, int(255 * va)))
    if not nivel: return
    ref = BASE_CLAVE.get(sc.get("clave", "sol"))
    per = nivel["per"]; vel = ESPACIO / per
    nombre_y = bottom + 4.2 * g
    for i, s in enumerate(nivel["seq"]):
        n = nota(s); ti = ENTRADA + i * per
        x = bx + (ti - seg_t) * vel
        if x > x1 + g or x < izq + g * 0.5: continue
        al = min(1.0, (x1 + g - x) / (g * 2.5), (x - izq - g * 0.5) / (g * 2.5))
        rel = LETTERS.index(n.letter) + 7 * ((n.midi - n.acc) // 12 - 1) - ref
        y = bottom - rel * g / 2
        paso = seg_t >= ti
        col = AMARILLA if 0 <= seg_t - ti < VENTANA * per else (GRIS if paso else TIZA)  # amarilla mientras se ve su nombre
        for ls in (range(-2, rel - 1, -2) if rel <= -2 else []):
            yy = bottom - ls * g / 2; line(d, (x - g * 1.1, yy), (x + g * 1.1, yy), TIZA, 5, 50 + i, 1.0, int(255 * al))
        for ls in (range(10, rel + 1, 2) if rel >= 10 else []):
            yy = bottom - ls * g / 2; line(d, (x - g * 1.1, yy), (x + g * 1.1, yy), TIZA, 5, 60 + i, 1.0, int(255 * al))
        circle(d, x, y, g * 0.72, g * 0.5, col, 8, 200 + i, 1.0, int(255 * max(0.0, al)))  # entra y sale con transparencia, sin dibujarse a medias
    # el nombre de la nota que acaba de pasar por la franja
    k = int((seg_t - ENTRADA) // per) if seg_t >= ENTRADA else -1
    if 0 <= k < len(nivel["seq"]):
        dt = seg_t - (ENTRADA + k * per)
        if dt < VENTANA * per:
            write(layer, nota(nivel["seq"][k]).es, TITLE, g * 2.6, AMARILLA, bx, nombre_y, ease(dt / 0.12))
