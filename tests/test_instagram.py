import reels.instagram as ig

class R:
    def __init__(self, j): self.j, self.status_code, self.text = j, 200, ""
    def json(self): return self.j

def _fake(monkeypatch, calls):
    def post(url, data=None, timeout=None):
        calls.append(("POST", url, dict(data)))
        return R({"id": "C1"} if url.endswith("/media") else {"id": "M1"})
    states = iter(["IN_PROGRESS", "FINISHED"])
    def get(url, params=None, timeout=None):
        calls.append(("GET", url, params))
        if url.endswith("/C1"): return R({"status_code": next(states)})
        return R({"permalink": "https://www.instagram.com/reel/abc/", "id": "42", "username": "minutitomusical"})
    monkeypatch.setattr(ig.requests, "post", post); monkeypatch.setattr(ig.requests, "get", get)
    monkeypatch.setattr(ig.time, "sleep", lambda s: None)

def test_publish_flow_system_user_token(monkeypatch):
    calls = []; _fake(monkeypatch, calls)
    monkeypatch.setenv("IG_ACCESS_TOKEN", "EAAtoken"); monkeypatch.setenv("IG_USER_ID", "42")
    r = ig.publish_reel("https://x/v.mp4", "hola", log=lambda *a: None)
    assert r == {"media_id": "M1", "permalink": "https://www.instagram.com/reel/abc/"}
    assert calls[0][1].startswith("https://graph.facebook.com/") and calls[0][1].endswith("/42/media")
    assert calls[0][2]["media_type"] == "REELS" and calls[0][2]["is_ai_generated"] == "true"
    assert ig.refresh_token() == (None, None)

def test_instagram_login_token_uses_instagram_host(monkeypatch):
    calls = []; _fake(monkeypatch, calls)
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGAAtoken"); monkeypatch.setenv("IG_USER_ID", "42")
    assert ig.es_token_instagram() and ig.host() == "https://graph.instagram.com/v26.0"
    assert ig.whoami()["username"] == "minutitomusical"
    assert calls[0][1] == "https://graph.instagram.com/v26.0/me"

def test_system_user_whoami_uses_ig_user_id(monkeypatch):
    calls = []; _fake(monkeypatch, calls)
    monkeypatch.setenv("IG_ACCESS_TOKEN", "  EAAtoken \n"); monkeypatch.setenv("IG_USER_ID", "17841474376162220")
    assert not ig.es_token_instagram() and ig.host() == "https://graph.facebook.com/v26.0"
    r = ig.whoami()
    assert calls[0][1] == "https://graph.facebook.com/v26.0/17841474376162220"
    assert calls[0][2]["fields"] == "id,username,name" and r["user_id"] == r["id"]
