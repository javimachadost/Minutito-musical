import json, os
from reels.render import compile_spec
from reels.generate import validate
ROOT = os.path.join(os.path.dirname(__file__), "..")
def test_example_compiles_and_validates():
    spec = json.load(open(os.path.join(ROOT, "episodios", "08-disminuidos-y-semidisminuidos.json"), encoding="utf-8"))
    assert validate(spec) == []
    sc = compile_spec(spec)
    cdim = sc[1]
    notes = [g for g in cdim["segs"] if g.get("say", "").startswith("[Do]")][0]
    assert notes["say"] == "[Do], [Mi] bemol y [Sol] bemol."
    assert notes["diff"] == [66]  # Sol♭ cambia respecto a Cm


def test_ritmo_valida_y_dura():
    from reels import ritmo
    assert ritmo.validar(["r"], "4/4") == []
    assert ritmo.validar(["n", "n", "n"], "3/4") == []
    assert ritmo.validar(["n.", "n."], "6/8") == []
    assert ritmo.validar(["t3c", "t3c", "t3c", "n", "b"], "4/4") == []
    assert ritmo.validar(["n", "n"], "4/4")  # suma 2 y pide 4
    assert abs(ritmo.duracion(["b", "b", "|", "r"], "4/4", 60) - 8.0) < 1e-9
