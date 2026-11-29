"""Renumera los guiones según el orden de lanzamiento y rehace el cierre «Próximamente: …» de cada uno.
Uso: python -m herramientas.encadenar slug1 slug2 ...   (los slugs del lanzamiento, en orden; el resto de
episodios/ y los borradores siguen después, en su orden actual)."""
import json, os, glob, sys
B = "¡Seguí a Minutito Musical para no perdértelo!"
ANUNCIO = {
 "tonos-y-semitonos": ("Tonos y semitonos", "qué es un tono y qué es un semitono", "tonos y semitonos"),
 "sostenidos-y-bemoles": ("♯ y ♭", "qué son los sostenidos y los bemoles", "sostenidos y bemoles"),
 "intervalos": ("Los intervalos", "los intervalos, de la segunda a la octava", "los intervalos"),
 "como-se-construye-una-triada": ("La tríada", "cómo se construye una tríada", "cómo se arma una tríada"),
 "cifrado-de-acordes": ("C · Cm · C7", "cómo se lee el cifrado de los acordes", "cómo leer el cifrado"),
 "inversiones-la-barra": ("La barra: C/E", "los acordes con barra", "los acordes con barra"),
 "acordes-aumentados": ("Caug", "los acordes aumentados", "acordes aumentados"),
 "acordes-suspendidos": ("Csus4 · Csus2", "los acordes suspendidos", "los acordes sus"),
 "disminuidos-y-semidisminuidos": ("C° · Cø", "los acordes disminuidos y semidisminuidos", "disminuidos y semidisminuidos"),
 "power-chords": ("C5", "los páuer cords, los acordes del rock", "los power chords"),
 "sexta-y-novena": ("C6 · Cadd9", "los acordes de sexta y novena", "sexta y novena"),
 "la-escala-mayor": ("La escala mayor", "la escala mayor", "la escala mayor"),
 "acordes-relativos": ("Acordes relativos", "por qué {C} y {Am} son parientes", "acordes relativos"),
 "el-circulo-de-quintas": ("El círculo de quintas", "el círculo de quintas", "el círculo de quintas"),
 "la-progresion-i-iv-v": ("I – IV – V", "la progresión base del blues y del rock", "la progresión I–IV–V"),
 "los-cuatro-acordes-del-pop": ("4 acordes", "los cuatro acordes que suenan en miles de canciones", "los 4 acordes del pop"),
 "el-acorde-dominante": ("El dominante", "por qué {G7} siempre quiere ir a {C}", "el acorde dominante"),
 "la-progresion-ii-v-i": ("El ii – V – I", "la progresión más famosa del jazz", "el ii–V–I del jazz"),
 "septimas-con-novena": ("C9 · Cmaj9", "las séptimas con novena", "séptimas con novena"),
 "el-acorde-7sus4": ("C7sus4", "el acorde séptima sus cuatro", "el 7sus4"),
 "menor-con-septima-mayor": ("CmMaj7", "el acorde menor con séptima mayor", "el menor con séptima mayor"),
 "tensiones-prohibidas": ("Tensiones", "las notas que no conviene agregarle a un acorde", "tensiones prohibidas"),
 "dominantes-alterados": ("C7b9 · C7#9", "los dominantes alterados", "dominantes alterados"),
 "intercambio-modal-iv-menor": ("El iv menor", "el truco del cuatro menor", "el iv menor"),
}
slug = lambda n: n.split("-", 1)[1]

def de_la_serie(f):  # solo la serie principal (armonía); las otras series (ritmo) se encadenan aparte
    return json.load(open(f, encoding="utf-8")).get("serie", "armonia") == "armonia"

def main(orden):
    lanz = {slug(os.path.basename(f)[:-5]): f for f in glob.glob("episodios/*.json") if de_la_serie(f)}
    seq = [lanz.pop(s) for s in orden] + sorted(lanz.values()) + sorted(f for f in glob.glob("episodios/borradores/*.json") if de_la_serie(f))
    specs = [(os.path.dirname(f), slug(os.path.basename(f)[:-5]), json.load(open(f, encoding="utf-8"))) for f in seq]
    salida = []
    for i, (d, sl, s) in enumerate(specs):
        # «Mañana» cuando el siguiente ya está en la cola de publicación (se publica uno por día);
        # «Próximamente» cuando el siguiente todavía es un borrador
        palabra = "Mañana" if i + 1 < len(specs) and os.path.dirname(seq[i + 1]) == "episodios" else "Próximamente"
        if i + 1 < len(specs):
            h, st, ct = ANUNCIO[specs[i + 1][1]]
            say, cap = f"{palabra}: {st}. {B}", f"{palabra}: {ct}\nSeguí a @minutitomusical"
        else:
            h, say, cap = "Más armonía", f"{palabra}: más secretos de la armonía. {B}", f"{palabra}: más armonía\nSeguí a @minutitomusical"
        s["scenes"][-1] = {"type": "cta", "sub": palabra, "headline": h, "segs": [{"say": say, "cap": cap}]}
        salida.append((os.path.join(d, f"{i + 1:02d}-{sl}.json"), s))
    for f in seq: os.remove(f)  # se borra recién cuando todo está listo en memoria
    for new, s in salida:
        json.dump(s, open(new, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for new, _ in salida: print(new)

if __name__ == "__main__":
    main(sys.argv[1:])
