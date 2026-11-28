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
