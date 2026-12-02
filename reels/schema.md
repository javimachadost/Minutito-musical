# Formato del guion de un Reel

Un guion es un JSON con esta forma:

```json
{
  "id": "2026-11-28-acordes-disminuidos",
  "topic": "Acordes disminuidos",
  "label": "Armonía",                     // sección del canal, arriba del vídeo (máx. 28 caracteres): Acordes, Armonía, Cifrado, Lectura, Ritmo, Guitarra, Estilos… (nunca "Teoría")
  "ig_caption": "Texto del post de Instagram (sin hashtags). Puede tener saltos de línea y viñetas •.",
  "hashtags": ["teoriamusical", "acordes"],  // sin '#', máximo 8
  "scenes": [ ... ]
}
```

## Escenas (en este orden: `hook` primero, `cta` al final)

**hook**: gancho de 2–4 s.
```json
{"type": "hook", "symbols": ["Cdim", "Csus4"], "headline": "¿Y estos?",
 "segs": [{"say": "...", "cap": "..."}]}
```

**chord**: explica un acorde sobre el teclado.
```json
{"type": "chord", "symbol": "Cdim", "name": "Do disminuido", "compare_to": "Cm",
 "segs": [
   {"say": "...", "cap": "...", "show": "compare"},  // teclado con el acorde de comparación
   {"say": "...", "cap": "...", "show": "chord"},    // teclado con el acorde; lo distinto en otro color
   {"notes": true},                                  // el sistema dice y escribe las notas
   {"play": true}                                    // suena el acorde (1,9 s, sin voz)
 ]}
```
- `visual` (opcional): qué se dibuja en la pizarra. **Por defecto, pentagrama + teclado** (no hace falta ponerlo).
  El mástil de un instrumento (`"guitarra"`, 6 cuerdas, o `"bajo"`, 4 cuerdas) SOLO se usa cuando el contenido
  no es teoría pura sino su aplicación a ese instrumento (cómo tocarlo en la guitarra o en el bajo), y el tema o sus
  indicaciones en temas.txt lo dicen. Ejemplo: `["pentagrama", "guitarra"]`. Si el tema es teoría general, no lo uses.
- `forma` (opcional, con guitarra o bajo): `{"cuerda": 5, "traste": 3}` muestra solo esa forma (raíz en esa cuerda y traste,
  3 cuerdas y 3 trastes) en vez de todas las posiciones del mástil.
- `diff_color` (opcional): `"rojo"` para notas a evitar o errores, `"verde"` para lo que suena bien; por defecto celeste.
  `diff_label`: el texto de la leyenda (por defecto "nota que cambia").
- `show` puede ser `none` (pizarra vacía), `compare` o `chord`.
- `compare_to` es opcional. Las notas que cambian respecto a él salen en turquesa.
- Las notas NUNCA se escriben a mano: `{"notes": true}` las calcula el sistema a partir del cifrado.

**grid**: una fila de símbolos que se iluminan uno a uno (por ejemplo, letras → notas o grados).
```json
{"type": "grid", "items": [{"top": "C", "bottom": "Do", "note": "C"}, {"top": "Dm", "bottom": "ii", "chord": "Dm"}],
 "segs": [{"say": "...", "cap": "...", "item": -1}, {"say": "...", "cap": "...", "item": 0}]}
```

Un item puede llevar `"notes": ["C", "E"]` para mostrar (y hacer sonar con play_items) un intervalo: dos notas a la vez.
Con `"acumular": true` en la escena grid, las notas se van sumando en el teclado (útil para construir un acorde nota a nota).
Para progresiones, usa items con `"chord"` y un seg `{"play_items": [0, 1, 2, 3], "cap": "Escuchá la progresión"}`:
cada acorde suena en orden mientras se ilumina (opcional `"dur"`, segundos por acorde, por defecto 1.1).

**summary**: tabla resumen. Cada fila se ilumina y su acorde suena bajito.
```json
{"type": "summary", "rows": [{"symbol": "Cdim", "text": "menor + 5ª disminuida"}],
 "segs": [{"say": "...", "cap": "...", "rows": [0, 1]}]}
// En un grid, "items": [1, 2] hace lo mismo con las casillas: se iluminan en orden mientras se habla.
// "rows": una frase recorre varias filas en orden; cada fila se ilumina y su acorde suena mientras se habla.
// Filas sin acorde (tonos, intervalos): agregá "notes": ["C", "D"] para que suenen esas notas.
// Mencioná los acordes en la frase en el mismo orden que las filas. Resumen en 2 frases como máximo.
```

**cta**: cierre anunciando el próximo tema de la misma serie, enfático y sin fecha: `sub` es «¡En otro minutito!». Nunca prometas frecuencia ni fechas («mañana», «próximamente», «un Reel por día», «todos los días»…). El canal se llama **Minutito Musical** (@minutitomusical): el último `say` es «En otro minutito: <tema>. ¡Seguí a Minutito Musical para no perdértelo!» y su `cap` «En otro minutito: <tema corto>\nSeguí a @minutitomusical».
```json
{"type": "cta", "sub": "¡En otro minutito!", "headline": "Inversiones: C/E",
 "segs": [{"say": "...", "cap": "..."}]}
```

## Reglas del texto hablado (`say`)

- **Los acordes se escriben SIEMPRE entre llaves con su cifrado: `{Cmaj7}`, `{G7}`, `{Cm}`, `{C/E}`, `{G7(13)}`.**
  El sistema los convierte en el nombre que se dice en español: «Do séptima mayor», «Sol séptima», «Do menor»,
  «Do mayor con bajo en Mi», «Sol séptima con trecena». Nunca leas un acorde con la letra («ce siete», «ge siete»): está mal.
  Solo se nombran las letras cuando el tema es justamente el cifrado («la letra C es [Do]»). Al decir la letra G,
  escríbela «Je» (suena con jota); las demás: Ce, De, E, Efe, A, Be.
- Los nombres de notas van entre corchetes para que se pronuncien bien: `[Do]`, `[Re]`, `[Mi]`, `[Fa]`, `[Sol]`, `[La]`, `[Si]`.
  Alteraciones con palabra: `[Mi] bemol`, `[Fa] sostenido`.
- Cada frase entre 5 y 15 palabras: la voz repite o pronuncia mal las frases de menos de 5 palabras («Resumen.», «Do menor.»). Todo el vídeo: 110–190 palabras habladas (45–70 s).

## Subtítulos (`cap`)

- Máximo 45 caracteres. Aquí sí se usa el cifrado escrito (Cm7) y los símbolos ♭ ♯ ª ½ →.

## Serie «Ritmo»: escena "ritmo"

```json
{"type": "ritmo", "titulo": "Negra", "compas": "4/4", "figuras": ["n", "n", "n", "n"], "tempo": 80, "nombres": true,
 "segs": [{"say": "La negra dura un tiempo: es la que marca el pulso.", "cap": "Negra = 1 tiempo"},
          {"tocar": true, "cap": "1 · 2 · 3 · 4"}]}
```
- Figuras: `r` redonda · `b` blanca · `n` negra · `c` corchea · `s` semicorchea. `-n` = silencio de negra,
  `n.` = con puntillo, `t3c` = corchea de tresillo (van de a tres), `"|"` = barra de compás.
- Cada compás tiene que sumar lo que pide la cifra (4/4 = 4 negras, 3/4 = 3, 6/8 = 3 negras = 6 corcheas).
- `"tocar": true` hace sonar el ritmo con metrónomo; la figura que suena y el tiempo que se cuenta se iluminan.
  Toda escena de ritmo lleva al menos un `tocar`.
- `"resaltar": [0, 2]` en un seg con `say` pinta esas figuras de amarillo mientras se habla.
- `"nombres": true` escribe el nombre debajo de cada figura (solo si hay pocas por compás).
- Los guiones de ritmo llevan `"serie": "ritmo"` y `"label": "Ritmo"`; el cierre anuncia el próximo de la serie.

- `"melodico": true` en un grid o resumen: las notas de cada casilla suenan una después de la otra (para mostrar
  distancias: tonos, semitonos, intervalos). `"melodico": "ambos"`: primero una tras otra y después juntas.
  Sin él suenan juntas, como acorde.
