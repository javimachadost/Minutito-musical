"""Publicación de Reels con la API de Instagram (Instagram Login, host graph.instagram.com).

Flujo: crear contenedor REELS con video_url público -> esperar a que Instagram lo procese -> media_publish.
"""
import os, time
import requests

API = os.environ.get("IG_API_VERSION", "v26.0")
HOST = f"https://graph.instagram.com/{API}"


def _token():
    t = os.environ.get("IG_ACCESS_TOKEN")
    if not t: raise RuntimeError("Falta IG_ACCESS_TOKEN")
    return t


def _check(r):
    try: j = r.json()
    except ValueError: j = {"raw": r.text}
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(f"Error de Instagram ({r.status_code}): {j}")
    return j


def whoami():
    return _check(requests.get(f"{HOST}/me", params={"fields": "user_id,username,account_type", "access_token": _token()}, timeout=30))


def publish_reel(video_url, caption, ig_user_id=None, ai_label=True, wait_max=900, log=print):
    ig = ig_user_id or os.environ.get("IG_USER_ID") or whoami()["user_id"]
    data = {"media_type": "REELS", "video_url": video_url, "caption": caption[:2200], "share_to_feed": "true",
            "access_token": _token()}
    if ai_label: data["is_ai_generated"] = "true"
    c = _check(requests.post(f"{HOST}/{ig}/media", data=data, timeout=60))["id"]
    log(f"Contenedor creado: {c}")
    t0 = time.time(); status = None
    while time.time() - t0 < wait_max:
        time.sleep(20)
        status = _check(requests.get(f"{HOST}/{c}", params={"fields": "status_code,status", "access_token": _token()}, timeout=30))
        log(f"Estado: {status.get('status_code')}")
        if status.get("status_code") == "FINISHED": break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram no pudo procesar el vídeo: {status}")
    else:
        raise RuntimeError(f"Instagram tardó demasiado en procesar el vídeo: {status}")
    mid = _check(requests.post(f"{HOST}/{ig}/media_publish", data={"creation_id": c, "access_token": _token()}, timeout=60))["id"]
    info = _check(requests.get(f"{HOST}/{mid}", params={"fields": "permalink", "access_token": _token()}, timeout=30))
    return dict(media_id=mid, permalink=info.get("permalink"))


def refresh_token():
    """Renueva un token de larga duración (60 días). Devuelve el token nuevo."""
    r = _check(requests.get("https://graph.instagram.com/refresh_access_token",
                            params={"grant_type": "ig_refresh_token", "access_token": _token()}, timeout=30))
    return r["access_token"], r.get("expires_in")
