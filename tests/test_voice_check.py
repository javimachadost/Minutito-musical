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
    monkeypatch.setattr(v, "_speak_chatterbox", lambda text, exag=None: (np.sin(np.linspace(0, 2000, sr * 2)).astype(np.float32) * 0.5, sr))
    monkeypatch.setattr(v, "ENGINE", "chatterbox"); monkeypatch.setattr(v, "VOICE_CHECK", True)

def test_regenera_si_repite(monkeypatch):
    _setup(monkeypatch, ["La letra e es mi mi mi mi mi", "La letra e es Mi."])
    calls = []
    orig = v._speak_chatterbox
    monkeypatch.setattr(v, "_speak_chatterbox", lambda t, exag=None: (calls.append(t), orig(t))[1])
    v.speak("La letra e es [Mi].")
    assert len(calls) == 2  # el primer intento repetía "mi": se regeneró una vez

def test_normaliza_letras_y_numeros():
    assert v._norm("La letra G es Sol, Do 7") == ["la", "letra", "ge", "es", "sol", "do", "siete"]

def test_eslogan_elige_la_toma_mas_expresiva(monkeypatch):
    _setup(monkeypatch, ["Te lo explico en un minutito"] * 3)
    exags = []
    orig = v._speak_chatterbox
    monkeypatch.setattr(v, "_speak_chatterbox", lambda t, exag=None: (exags.append(exag), orig(t))[1])
    vals = iter([1.0, 3.0, 2.0])
    monkeypatch.setattr(v, "expresividad", lambda y, sr: next(vals))
    v.speak("¡Te lo explico en un minutito!")
    assert len(exags) == 3 and all(e == v.SLOGAN_EXAG for e in exags)

def test_penaliza_nota_agregada(monkeypatch):
    _setup(monkeypatch, [])
    class M:
        def transcribe(self, a, **k): return [Seg("Do Mi Sol mi")], None
    monkeypatch.setattr(v, "_wh", M())
    assert v.puntuar(np.zeros(16000, np.float32), 16000, "Do Mi Sol") < 0.75

def test_penaliza_pedazo_repetido(monkeypatch):
    _setup(monkeypatch, [])
    class M:
        def transcribe(self, a, **k): return [Seg("Do, Mi bemol, Sol bemol y Si bemol y Si bemol")], None
    monkeypatch.setattr(v, "_wh", M())
    assert v.puntuar(np.zeros(16000, np.float32), 16000, "Do, Mi bemol, Sol bemol y Si bemol.") < v.UMBRAL
