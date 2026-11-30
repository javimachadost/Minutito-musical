"""Publicación de Reels con la API de Instagram.

Hay dos tipos de token y cada uno funciona en un host distinto:
- Token de Instagram Login (empieza por "IG", p. ej. IGAA…): host graph.instagram.com.
  Caduca a los 60 días y se renueva con refresh_token().
- Token de usuario del sistema / Facebook Login (empieza por "EAA"): host graph.facebook.com.
  No caduca. En graph.instagram.com da el error 190 "Cannot parse access token".

Flujo: crear contenedor REELS con video_url público -> esperar a que Instagram lo procese -> media_publish.
"""
import os, time
import requests

API = os.environ.get("IG_API_VERSION", "v26.0")


def _token():
    t = os.environ.get("IG_ACCESS_TOKEN")
    if not t: raise RuntimeError("Falta IG_ACCESS_TOKEN")
    return t.strip()


def es_token_instagram():
    """True si el token es de Instagram Login (empieza por "IG")."""
    return _token().startswith("IG")


def host():
    return f"https://graph.instagram.com/{API}" if es_token_instagram() else f"https://graph.facebook.com/{API}"


def _check(r):
    try: j = r.json()
    except ValueError: j = {"raw": r.text}
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(f"Error de Instagram ({r.status_code}): {j}")
    return j


def whoami():
    if es_token_instagram():
        return _check(requests.get(f"{host()}/me", params={"fields": "user_id,username,account_type", "access_token": _token()}, timeout=30))
    ig = os.environ.get("IG_USER_ID")
    if not ig: raise RuntimeError("Falta IG_USER_ID (necesario con token de usuario del sistema)")
    r = _check(requests.get(f"{host()}/{ig.strip()}", params={"fields": "id,username,name", "access_token": _token()}, timeout=30))
    r["user_id"] = r.get("id")
    return r


def publish_reel(video_url, caption, ig_user_id=None, ai_label=True, wait_max=900, log=print):
    HOST = host()
    ig = ig_user_id or os.environ.get("IG_USER_ID") or whoami()["user_id"]
    data = {"media_type": "REELS", "video_url": video_url, "caption": caption[:2200], "share_to_feed": "true",
            "access_token": _token()}
    if ai_label: data["is_ai_generated"] = "true"
    # Portada: el primer frame es negro (fundido de entrada); a los 3,5 s ya se ve el título completo.
    data["thumb_offset"] = os.environ.get("IG_THUMB_OFFSET_MS", "3500")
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
    """Renueva un token de Instagram Login (60 días). Devuelve (token, expires_in).
    Con token de usuario del sistema (no caduca) devuelve (None, None) sin llamar a nada."""
    if not es_token_instagram():
        return None, None
    r = _check(requests.get("https://graph.instagram.com/refresh_access_token",
                            params={"grant_type": "ig_refresh_token", "access_token": _token()}, timeout=30))
    return r["access_token"], r.get("expires_in")
