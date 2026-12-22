from importlib.machinery import SourceFileLoader
from pathlib import Path

changes = SourceFileLoader("poller", str(Path(__file__).with_name("mia-grade-poller"))).load_module().changes


def course(letter, score):
    return {"name": "Web", "grade": [letter, score]}


none, a, b = course("-", 0), course("A", 90), course("B", 70)
assert changes({"1": none}, {"1": none}) == []
assert changes({"1": none}, {"1": a}) == ["Web: - (0) → A (90)"]
assert changes({"1": b}, {"1": a}) == ["Web: B (70) → A (90)"]
assert changes({"1": a}, {}) == ["Web: A (90) → - (0)"]
assert changes({}, {"1": none}) == []
assert changes({}, {"1": a}) == ["Web: - (0) → A (90)"]
print("ok")
