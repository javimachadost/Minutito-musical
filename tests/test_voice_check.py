import numpy as np
import reels.voice as v

class Seg:
    def __init__(self, t): self.text = t

def _setup(monkeypatch, oidos):
    it = iter(oidos)
    class M:
        def transcribe(self, a, **k): return [Seg(next(it))], None
    monkeypatch.setattr(v, "_wh", M())
    sr = 24000
    monkeypatch.setattr(v, "_speak_chatterbox", lambda text: (np.sin(np.linspace(0, 2000, sr * 2)).astype(np.float32) * 0.5, sr))
    monkeypatch.setattr(v, "ENGINE", "chatterbox"); monkeypatch.setattr(v, "VOICE_CHECK", True)

def test_regenera_si_repite(monkeypatch):
    _setup(monkeypatch, ["La letra e es mi mi mi mi mi", "La letra e es Mi."])
    calls = []
    orig = v._speak_chatterbox
    monkeypatch.setattr(v, "_speak_chatterbox", lambda t: (calls.append(t), orig(t))[1])
    v.speak("La letra e es [Mi].")
    assert len(calls) == 2  # el primer intento repetía "mi": se regeneró una vez

def test_normaliza_letras_y_numeros():
    assert v._norm("La letra G es Sol, Do 7") == ["la", "letra", "ge", "es", "sol", "do", "siete"]
