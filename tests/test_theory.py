from reels.theory import Chord, diff_notes
def names(s): return [n.es for n in Chord(s).all_notes]
def test_basic():
    assert names("C") == ["Do", "Mi", "Sol"]
    assert names("Cm7") == ["Do", "Mi♭", "Sol", "Si♭"]
    assert names("Cmaj7") == ["Do", "Mi", "Sol", "Si"]
    assert names("F#m7b5") == ["Fa♯", "La", "Do", "Mi"]
    assert names("Bbmaj7") == ["Si♭", "Re", "Fa", "La"]
    assert names("Ebm") == ["Mi♭", "Sol♭", "Si♭"]
    assert names("Cdim7") == ["Do", "Mi♭", "Sol♭", "Si𝄫"]
    assert names("Caug") == ["Do", "Mi", "Sol♯"]
    assert names("Dsus4") == ["Re", "Sol", "La"]
    assert names("G9") == ["Sol", "Si", "Re", "Fa", "La"]
    assert names("B7") == ["Si", "Re♯", "Fa♯", "La"]
    assert names("Db7#9") == ["Re♭", "Fa", "La♭", "Do♭", "Mi"]
    assert names("C/E") == ["Mi", "Do", "Mi", "Sol"]
def test_midi_and_diff():
    assert Chord("Cm").midi == [60, 63, 67]
    assert diff_notes(Chord("Cm"), Chord("C")) == [63]
    assert Chord("C7").say_notes() == "[Do], [Mi], [Sol] y [Si] bemol."
