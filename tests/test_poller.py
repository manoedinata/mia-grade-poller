from mia_grade_poller.poller import changes


def course(letter, score):
    return {"name": "Web", "grade": [letter, score]}


def test_changes():
    none, a, b = course("-", 0), course("A", 90), course("B", 70)
    assert changes({"1": none}, {"1": none}) == []
    assert changes({"1": none}, {"1": a}) == ["Web: - (0) → A (90)"]
    assert changes({"1": b}, {"1": a}) == ["Web: B (70) → A (90)"]
    assert changes({"1": a}, {}) == ["Web: A (90) → - (0)"]
    assert changes({}, {"1": none}) == []
    assert changes({}, {"1": a}) == ["Web: - (0) → A (90)"]
