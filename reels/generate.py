"""Genera el guion de un episodio con Claude y lo valida antes de renderizar."""
import os, json, re
from .theory import Chord, BRACE_RE, expand_say

ROOT = os.path.join(os.path.dirname(__file__), "..")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
VISUALES = ("pentagrama", "teclado", "guitarra", "bajo")
# visuales de instrumento: solo si el tema (o sus indicaciones en temas.txt) habla de ese instrumento
INSTRUMENTOS = {"guitarra": r"guitarr", "bajo": r"bajist|bajo eléctrico|\bpara bajo\b|\ben el bajo\b"}
NOTE_RE = re.compile(r"\[(\w+)\]")
LETTER_READ = re.compile(r"\b(ce|efe|ge|je|be)\s+(menor|mayor|siete|séptima|sus|dim|disminuido|aumentado|barra|eme|seis|nueve|novena|once|trece)\b", re.I)
WRITTEN_SYM = re.compile(r"\b[A-G][#b]?(?:m|maj|dim|sus|aug|add)?\d+\b|\b[A-G][#b]?(?:maj|dim|sus|aug|m)\b|\b[A-G]/[A-G]")
VALID_NOTES = {"Do", "Re", "Mi", "Fa", "Sol", "La", "Si"}

SYSTEM = """Eres guionista de Minutito Musical (@minutitomusical), un canal de Instagram de música en español para músicos (guitarristas, pianistas y músicos en general).
El canal toca teoría y armonía, pero también instrumentos, estilos, lectura musical y otros temas: adapta el guion al tema que te toque.
Escribes Reels verticales de 45–70 segundos: claros, directos, sin relleno, con un solo concepto por vídeo.
Tono cálido, entusiasta y cercano, como un profe que disfruta lo que enseña: usá exclamaciones naturales (¡Escuchá!, ¡Mirá qué fácil!) sin exagerar. {dialecto} Teoría siempre correcta: si dudas de algo, no lo digas.
Respondes SOLO con el JSON del guion, sin texto antes ni después y sin bloques de código."""

DIALECTOS = {
    "rioplatense": "Escribe en español rioplatense: voseo (vos tenés, fijate, tocá, mirá), vocabulario natural de Argentina y Uruguay, sin regionalismos que no se entiendan en el resto de Latinoamérica.",
    "neutro": "Escribe en español neutro, tuteando al espectador.",
}
def system_prompt():
    return SYSTEM.replace("{dialecto}", DIALECTOS.get(os.environ.get("DIALECTO", "rioplatense"), DIALECTOS["neutro"]))

def load_topics():
    topics = []
    for line in open(os.path.join(ROOT, "temas.txt"), encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"): continue
        title, _, notes = line.partition("|")
        topics.append(dict(title=title.strip(), notes=notes.strip()))
    return topics

def build_prompt(topic, next_topic, ep_id, label):
    schema = open(os.path.join(os.path.dirname(__file__), "schema.md"), encoding="utf-8").read()
    example = open(os.path.join(os.path.dirname(__file__), "ejemplo_guion.json"), encoding="utf-8").read()
    lec_p = os.path.join(os.path.dirname(__file__), "lecciones.md")
    lecciones = open(lec_p, encoding="utf-8").read() if os.path.exists(lec_p) else ""
    return f"""Escribe el guion del episodio de hoy.

Tema: {topic['title']}
Indicaciones: {topic['notes'] or '(ninguna)'}
Próximo tema (para la escena cta: «En otro minutito: <tema>. ¡Seguí a Minutito Musical para no perdértelo!», sin fechas): {next_topic['title'] if next_topic else 'otro concepto de armonía'}
id: {ep_id}
label: {label}

{schema}

Lecciones aprendidas al revisar vídeos anteriores (respétalas todas):
{lecciones}

Ejemplo de un guion válido (otro tema):
{example}
"""

def validate(spec):
    errs = []
    for k in ("id", "topic", "ig_caption", "hashtags", "scenes"):
        if k not in spec: errs.append(f"Falta el campo '{k}'.")
    if errs: return errs
    sc = spec["scenes"]
    if not (3 <= len(sc) <= 9): errs.append("Debe haber entre 3 y 9 escenas.")
    if sc[0].get("type") != "hook": errs.append("La primera escena debe ser 'hook'.")
    if sc[-1].get("type") != "cta": errs.append("La última escena debe ser 'cta'.")
    if len(spec["hashtags"]) > 8: errs.append("Máximo 8 hashtags.")
    if len(spec.get("label", "")) > 28: errs.append("label: máximo 28 caracteres.")
    if "teor" in spec.get("label", "").lower(): errs.append("label: no uses la palabra «Teoría»; elige una sección concreta (Acordes, Armonía, Cifrado…).")
    words = 0
    def chk_sym(s, where):
        try: Chord(s)
        except Exception as e: errs.append(f"{where}: {e}")
    for i, s in enumerate(sc):
        t = s.get("type"); w = f"escena {i + 1} ({t})"
        if t not in ("hook", "chord", "grid", "summary", "cta", "ritmo", "arbol", "pares", "cifra", "bateria", "lectura"): errs.append(f"{w}: tipo desconocido."); continue
        if t == "ritmo":
            from .ritmo import validar as validar_ritmo
            for e in validar_ritmo(s.get("figuras", []), s.get("compas", "4/4")): errs.append(f"{w}: {e}.")
            if not any(g.get("tocar") for g in s["segs"]): errs.append(f"{w}: falta un seg con \"tocar\": true (que se escuche el ritmo).")
        if t == "lectura":
            from .lectura import validar as validar_lec
            for e in validar_lec(s.get("melodia", []), s.get("compas", "4/4")): errs.append(f"{w}: {e}.")
        if t == "bateria" and s.get("modo") == "patron":
            from .bateria import validar as validar_bat
            for voz in ("manos", "pies"):
                if s.get(voz):
                    for e in validar_bat(s[voz], s.get("compas", "4/4")): errs.append(f"{w} ({voz}): {e}.")
        if not s.get("segs"): errs.append(f"{w}: no tiene segs."); continue
        if t == "hook":
            if not s.get("simbolos_texto"):  # "simbolos_texto": true → texto libre en el gancho (claves, ♯ ♭, 4/4…)
                for x in s.get("symbols", []):
                    for parte in x.split(" · "): chk_sym(parte.strip(), w)  # se permite "Cdim · C°"
        if t == "chord":
            chk_sym(s.get("symbol", ""), w)
            if s.get("compare_to"): chk_sym(s["compare_to"], w)
            if not any(g.get("notes") for g in s["segs"]): errs.append(f"{w}: falta un seg con \"notes\": true.")
            vis = s.get("visual", ["pentagrama", "teclado"]); vis = [vis] if isinstance(vis, str) else vis
            if not (1 <= len(vis) <= 2) or any(v not in VISUALES for v in vis):
                errs.append(f"{w}: 'visual' debe ser una lista de 1–2 de: {', '.join(VISUALES)}.")
            tema = (spec.get("topic", "") + " " + spec.get("_indicaciones", "")).lower()
            for v in vis:
                if v in INSTRUMENTOS and not re.search(INSTRUMENTOS[v], tema):
                    errs.append(f"{w}: '{v}' solo se usa en temas de {v}; usa pentagrama y teclado.")
        if t == "grid":
            n = len(s.get("items", []))
            if not 1 <= n <= 9: errs.append(f"{w}: grid necesita 1–9 items.")
            for it in s.get("items", []):
                if it.get("chord"): chk_sym(it["chord"], w)
                if it.get("note") and not re.fullmatch(r"[A-G][#b]?[0-8]?", it["note"]): errs.append(f"{w}: nota inválida {it['note']}.")
                for nn in it.get("notes", []):
                    if not re.fullmatch(r"[A-G][#b]?[0-8]?", nn): errs.append(f"{w}: nota inválida {nn}.")
            for g in s["segs"]:
                if not -1 <= g.get("item", -1) < n: errs.append(f"{w}: item fuera de rango.")
                if any(not 0 <= i < n for i in g.get("items", [])): errs.append(f"{w}: items fuera de rango.")
                for it in g.get("play_items") or []:
                    if not 0 <= it < n or not (s["items"][it].get("chord") or s["items"][it].get("notes") or s["items"][it].get("note")): errs.append(f"{w}: play_items debe apuntar a items con 'chord', 'notes' o 'note'.")
        if t == "summary":
            rows = s.get("rows", [])
            if not 2 <= len(rows) <= 8: errs.append(f"{w}: summary necesita 2–8 filas.")
            for r in rows:
                if not (r.get("notes") or r.get("texto")): chk_sym(r.get("symbol", ""), w)
            for g in s["segs"]:
                if not -1 <= g.get("row", -1) < len(rows): errs.append(f"{w}: row fuera de rango.")
                if any(not 0 <= i < len(rows) for i in g.get("rows", [])): errs.append(f"{w}: rows fuera de rango.")
        for g in s["segs"]:
            if g.get("notes") and t == "chord":
                try: words += len(Chord(s["symbol"]).say_notes().split())
                except Exception: pass
            if "say" in g:
                try: words += len(expand_say(g["say"]).split())
                except Exception: words += len(g["say"].split())
                for sym in BRACE_RE.findall(g["say"]): chk_sym(sym.strip(), w)
                if re.search(r"\b[A-G]\b", BRACE_RE.sub("", re.sub(r"\[\w+\]", "", g["say"]))):
                    errs.append(f"{w}: letra de acorde suelta en {g['say']!r}; la voz no sabe leerla. Usa {{C}} o escribe el nombre de la letra (ce, de, e, efe, ge, a, be).")
                if WRITTEN_SYM.search(BRACE_RE.sub("", g["say"])):
                    errs.append(f"{w}: 'say' contiene un cifrado sin llaves ({g['say']!r}); escribe los acordes entre llaves, p. ej. {{Cmaj7}}.")
                if LETTER_READ.search(g["say"]):
                    errs.append(f"{w}: acorde leído con la letra ({g['say']!r}); en español se dice con la nota: usa {{Cmaj7}} → «Do séptima mayor».")
                for n in NOTE_RE.findall(g["say"]):
                    if n not in VALID_NOTES: errs.append(f"{w}: [{n}] no es una nota válida.")
                if len(g["say"].split()) > 22: errs.append(f"{w}: frase demasiado larga ({g['say'][:40]}…).")
                try: n_pal = len(expand_say(g["say"]).replace("[", "").replace("]", "").split())
                except Exception: n_pal = len(g["say"].split())
                if n_pal < 5: errs.append(f"{w}: frase demasiado corta ({g['say']!r}); la voz falla con menos de 5 palabras.")
            if max(map(len, g.get("cap", "").split("\n"))) > 45: errs.append(f"{w}: subtítulo de más de 45 caracteres ({g['cap']!r}).")
            if not ("say" in g or g.get("notes") or g.get("play") or g.get("play_items") or g.get("tocar") or g.get("pasada")): errs.append(f"{w}: seg vacío.")
    textos = " ".join([spec.get("ig_caption", "")] + [g.get("say", "") + " " + g.get("cap", "") for s_ in sc for g in s_.get("segs", [])]
                      + [s_.get("headline", "") + " " + s_.get("sub", "") for s_ in sc])
    if re.search(r"por d[ií]a|cada d[ií]a|todos los d[ií]as|diari[oa]|semanal|cada semana", textos, re.I):
        errs.append("No prometas frecuencia (un Reel por día, todos los días…).")
    # «Mañana» solo en el cierre (lo pone herramientas/encadenar.py cuando el siguiente ya está en la cola)
    cuerpo = " ".join(g.get("say", "") + " " + g.get("cap", "") for sc in spec["scenes"] if sc.get("type") != "cta" for g in sc["segs"])
    if re.search(r"\bmañana\b", cuerpo, re.I): errs.append("«Mañana» va solo en el cierre.")
    last = sc[-1]["segs"][-1] if sc and sc[-1].get("segs") else {}
    if "Minutito Musical" not in last.get("say", ""): errs.append("El cierre (cta) debe terminar con «¡Seguí a Minutito Musical para no perdértelo!».")
    minimo = 30 if spec.get("serie") == "lectura" else 85  # los ejercicios de lectura casi no tienen voz: las notas son el contenido
    if not minimo <= words <= 185: errs.append(f"El texto hablado tiene {words} palabras (contando acordes y notas); debe tener 90–180 para no pasarse del minuto.")
    try:  # la misma nota tiene que estar en el mismo lugar en piano, guitarra y pentagrama
        from .render import compile_spec
        compile_spec(spec)
    except ValueError as e:
        errs.append(str(e))
    return errs

def generate(topic, next_topic, ep_id, label="Música", max_tries=3):
    import anthropic
    client = anthropic.Anthropic()
    msgs = [{"role": "user", "content": build_prompt(topic, next_topic, ep_id, label)}]
    for attempt in range(max_tries):
        r = client.messages.create(model=MODEL, max_tokens=4000, system=system_prompt(), messages=msgs)
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        text = re.sub(r"^```(json)?|```$", "", text).strip()
        try:
            spec = json.loads(text)
            spec["_indicaciones"] = topic.get("notes", "") + " " + topic.get("title", "")
            errs = validate(spec)
        except json.JSONDecodeError as e:
            spec, errs = None, [f"JSON inválido: {e}"]
        if not errs:
            spec.pop("_indicaciones", None)
            spec["id"] = ep_id
            return spec
        print(f"Intento {attempt + 1}: {len(errs)} problemas -> corrigiendo"); [print("  -", e) for e in errs]
        msgs += [{"role": "assistant", "content": text},
                 {"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo:\n- " + "\n- ".join(errs)}]
    raise RuntimeError("No se pudo generar un guion válido:\n- " + "\n- ".join(errs))
