"""ml/ is a perception library: it must not depend on Django."""

from pathlib import Path
import re

ML = Path(__file__).resolve().parents[1] / "ml"


def test_ml_does_not_import_django():
    assert ML.is_dir(), f"perception package missing: {ML}"
    offenders = [
        f"{p.relative_to(ML)}:{number}"
        for p in ML.rglob("*.py")
        for number, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if re.match(r"\s*(from|import)\s+django", line)
    ]
    assert not offenders, f"ml/ must not import Django: {offenders}"
