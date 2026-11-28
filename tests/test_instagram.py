import reels.instagram as ig

class R:
    def __init__(self, j): self.j, self.status_code, self.text = j, 200, ""
    def json(self): return self.j

def test_publish_flow(monkeypatch):
    calls = []
    def post(url, data=None, timeout=None):
        calls.append(("POST", url, dict(data)))
        return R({"id": "C1"} if url.endswith("/media") else {"id": "M1"})
    states = iter(["IN_PROGRESS", "FINISHED"])
    def get(url, params=None, timeout=None):
        calls.append(("GET", url, params))
        if url.endswith("/C1"): return R({"status_code": next(states)})
        return R({"permalink": "https://www.instagram.com/reel/abc/"})
    monkeypatch.setattr(ig.requests, "post", post); monkeypatch.setattr(ig.requests, "get", get)
    monkeypatch.setattr(ig.time, "sleep", lambda s: None)
    monkeypatch.setenv("IG_ACCESS_TOKEN", "t"); monkeypatch.setenv("IG_USER_ID", "42")
    r = ig.publish_reel("https://x/v.mp4", "hola", log=lambda *a: None)
    assert r == {"media_id": "M1", "permalink": "https://www.instagram.com/reel/abc/"}
    first = calls[0]
    assert first[1].endswith("/42/media") and first[2]["media_type"] == "REELS" and first[2]["is_ai_generated"] == "true"
    assert any(c[1].endswith("/42/media_publish") and c[2]["creation_id"] == "C1" for c in calls)
