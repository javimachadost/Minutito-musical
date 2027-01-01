"""Línea de comandos.

  python -m reels generar [--fecha AAAA-MM-DD] [--guion archivo.json]   -> crea guion + vídeo en build/<id>/
  python -m reels previsualizar episodios/x.json                         -> fotogramas de muestra en build/preview/
  python -m reels publicar --id <id> --url <url_publica_del_video>
  python -m reels quien-soy                                              -> comprueba el token de Instagram
  python -m reels renovar-token                                          -> imprime un token renovado
"""
import argparse, datetime, json, os, re, sys, unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATE = os.path.join(ROOT, "estado.json")


def load_state():
    if os.path.exists(STATE): return json.load(open(STATE, encoding="utf-8"))
    return {"siguiente_tema": 0, "episodios": []}


def save_state(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:50]


def gh_output(**kv):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            for k, v in kv.items(): f.write(f"{k}={v}\n")


# El crédito de la voz (OpenSLR 61, CC BY-SA 4.0) va en la bio de cada red, no en cada post.
CREDITO_VOZ = os.environ.get("CREDITO_VOZ", "")

def caption_of(spec):
    hs = [h.lstrip("#") for h in spec.get("hashtags", [])]
    marca = os.environ.get("HASHTAG_MARCA", "minutitomusical")
    if marca and marca not in hs: hs.insert(0, marca)  # el hashtag propio del canal va siempre
    tags = " ".join("#" + h for h in hs)
    credito = ("\n\n" + CREDITO_VOZ) if CREDITO_VOZ and os.environ.get("VOICE_ENGINE", "chatterbox") == "chatterbox" else ""
    return spec["ig_caption"].strip() + credito + ("\n\n" + tags if tags else "")


def cmd_generar(a):
    from .generate import load_topics, generate
    from .render import build
    st = load_state(); fecha = a.fecha or datetime.date.today().isoformat()
    import glob
    hechos = {e["id"] for e in st["episodios"] if e.get("estado") in ("pendiente", "publicado")}
    # colas independientes: la principal (episodios/, aprobados/) y las series aparte, cada una en su carpeta
    # (episodios/lectura/ + aprobados/lectura/, episodios/intervalos/ + aprobados/intervalos/)
    serie = getattr(a, "cola", None) or "principal"
    sub_ = "" if serie == "principal" else serie
    cola = [g for g in sorted(glob.glob(os.path.join(ROOT, "episodios", sub_, "*.json")))
            if json.load(open(g, encoding="utf-8")).get("id") not in hechos]
    if a.guion:
        spec = json.load(open(a.guion, encoding="utf-8")); spec["id"] = spec.get("id") or f"{fecha}-{slug(spec['topic'])}"
    elif cola:  # primero, los guiones ya escritos en episodios/, en orden
        a.guion = cola[0]
        spec = json.load(open(a.guion, encoding="utf-8"))
        print(f"Siguiente guion de la cola: {os.path.basename(a.guion)}")
    elif serie != "principal":
        sys.exit(f"No quedan guiones de {serie} en la cola.")
    else:  # cola vacía: Claude escribe uno nuevo con el siguiente tema de temas.txt
        topics = load_topics(); i = st["siguiente_tema"]
        if i >= len(topics): sys.exit("No quedan temas en temas.txt: añade más.")
        topic = topics[i]; nxt = topics[i + 1] if i + 1 < len(topics) else None
        ep_id = f"{fecha}-{slug(topic['title'])}"
        spec = generate(topic, nxt, ep_id, label=os.environ.get("REEL_LABEL", "Música"))
        st["siguiente_tema"] = i + 1
    out = os.path.join(ROOT, "build", spec["id"]); os.makedirs(out, exist_ok=True)
    if not a.guion:
        n = len(glob.glob(os.path.join(ROOT, "episodios", "*.json"))) + 1
        json.dump(spec, open(os.path.join(ROOT, "episodios", f"{n:02d}-{spec['id']}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    # si ya hay un vídeo revisado y aprobado para este guion (aprobados/NN-tema.mp4), se publica ese tal cual:
    # volver a generarlo daría otra toma de voz, distinta de la que se revisó
    aprobado = os.path.join(ROOT, "aprobados", sub_, os.path.basename(a.guion or "")[:-5] + ".mp4") if a.guion else ""
    if aprobado and os.path.exists(aprobado):
        import shutil, subprocess
        dst = os.path.join(out, "reel.mp4"); shutil.copy(aprobado, dst)
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            info = subprocess.run([get_ffmpeg_exe(), "-i", dst], capture_output=True, text=True).stderr
            hh, mm, ss = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups(); total = int(hh) * 3600 + int(mm) * 60 + float(ss)
        except Exception:
            total = 0.0
        r = {"path": dst, "total": total}
        print(f"Uso el vídeo aprobado: {os.path.relpath(aprobado, ROOT)}")
    else:
        r = build(spec, os.path.join(out, "reel.mp4"), os.path.join(out, "work"))
    open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(caption_of(spec))
    st["episodios"] = [e for e in st["episodios"] if e["id"] != spec["id"]]
    st["episodios"].append({"id": spec["id"], "tema": spec["topic"], "fecha": fecha, "estado": "pendiente",
                            "duracion_s": round(r["total"], 1), "serie": serie})
    save_state(st)
    print(f"Vídeo listo: {r['path']} ({r['total']:.1f} s)")
    gh_output(id=spec["id"], topic=spec["topic"], video=r["path"])


def cmd_previsualizar(a):
    from .render import build
    spec = json.load(open(a.guion, encoding="utf-8"))
    r = build(spec, None, os.path.join(ROOT, "build", "preview"), preview_times=[float(x) for x in a.tiempos.split(",")])
    print("\n".join(r["previews"]), f"\nDuración: {r['total']:.1f} s")


def cmd_video(a):
    from .render import build
    spec = json.load(open(a.guion, encoding="utf-8"))
    out = os.path.abspath(os.path.expanduser(a.salida))
    work = os.path.join(ROOT, "build", "video-" + slug(os.path.basename(a.guion)))
    print("Generando… (tarda varios minutos)")
    r = build(spec, out, work)
    print(f"Listo: {out} ({r['total']:.1f} s)")


def cmd_todos(a):
    """Regenera todos los guiones de episodios/ con la voz elegida."""
    import glob
    from .render import build
    if a.voz: os.environ["VOICE_ENGINE"] = a.voz
    from . import voice
    voice.ENGINE = os.environ.get("VOICE_ENGINE", "chatterbox")
    sufijo = "" if voice.ENGINE == "chatterbox" else " (voz respaldo)"
    dest = os.path.abspath(os.path.expanduser(a.carpeta)); os.makedirs(dest, exist_ok=True)
    guiones = sorted(glob.glob(os.path.join(ROOT, "episodios", "*.json")))
    for i, g in enumerate(guiones, 1):
        spec = json.load(open(g, encoding="utf-8"))
        num = os.path.basename(g)[:2]
        pref = f"{num} - " if num.isdigit() else ""
        out = os.path.join(dest, f"{pref}{spec['topic']}{sufijo}.mp4".replace("/", "-").replace(":", " -"))
        if os.path.exists(out) and not a.rehacer:
            print(f"[{i}/{len(guiones)}] Ya existe, lo salto: {os.path.basename(out)}"); continue
        print(f"\n[{i}/{len(guiones)}] {spec['topic']}", flush=True)
        r = build(spec, out, os.path.join(ROOT, "build", "todos-" + spec["id"]))
        print(f"   ✅ {os.path.basename(out)} ({r['total']:.0f} s)")
    print(f"\nListo. Vídeos en: {dest}")


def cmd_publicar(a):
    from .instagram import publish_reel
    import glob
    spec = next(json.load(open(g, encoding="utf-8")) for g in sorted(glob.glob(os.path.join(ROOT, "episodios", "**", "*.json"), recursive=True))
                if json.load(open(g, encoding="utf-8")).get("id") == a.id)
    res = publish_reel(a.url, caption_of(spec), ai_label=os.environ.get("IG_AI_LABEL", "true") == "true")
    st = load_state()
    for e in st["episodios"]:
        if e["id"] == a.id: e.update(estado="publicado", permalink=res["permalink"], media_id=res["media_id"])
    save_state(st)
    print(f"Publicado: {res['permalink']}")
    gh_output(permalink=res["permalink"] or "")


def cmd_estado(a):
    st = load_state()
    for e in st["episodios"]:
        if e["id"] == a.id: e["estado"] = a.estado
    save_state(st)


def cmd_quien(a):
    from .instagram import whoami
    print(json.dumps(whoami(), indent=2))


def cmd_renovar(a):
    from .instagram import refresh_token
    tok, exp = refresh_token()
    if tok is None:
        print("El token es de usuario del sistema (no caduca): no hace falta renovarlo.")
        return
    if os.environ.get("GITHUB_ACTIONS"): print(f"::add-mask::{tok}")
    dest = os.environ.get("TOKEN_FILE")
    if dest:
        with open(dest, "w") as f: f.write(tok)
    else:
        print(tok)
    print(f"Token renovado; caduca en {int(exp or 0) // 86400} días.")


def main():
    p = argparse.ArgumentParser(prog="reels"); sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generar"); g.add_argument("--fecha"); g.add_argument("--guion")
    g.add_argument("--cola", choices=["principal", "lectura", "intervalos"], default="principal"); g.set_defaults(f=cmd_generar)
    v = sub.add_parser("previsualizar"); v.add_argument("guion"); v.add_argument("--tiempos", default="3,12,20,30,40"); v.set_defaults(f=cmd_previsualizar)
    vd = sub.add_parser("video"); vd.add_argument("guion"); vd.add_argument("salida"); vd.set_defaults(f=cmd_video)
    td = sub.add_parser("todos"); td.add_argument("carpeta"); td.add_argument("--voz", choices=["chatterbox", "kokoro"])
    td.add_argument("--rehacer", action="store_true"); td.set_defaults(f=cmd_todos)
    u = sub.add_parser("publicar"); u.add_argument("--id", required=True); u.add_argument("--url", required=True); u.set_defaults(f=cmd_publicar)
    e = sub.add_parser("estado"); e.add_argument("--id", required=True); e.add_argument("--estado", required=True); e.set_defaults(f=cmd_estado)
    sub.add_parser("quien-soy").set_defaults(f=cmd_quien)
    sub.add_parser("renovar-token").set_defaults(f=cmd_renovar)
    a = p.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
