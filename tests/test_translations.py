"""Übersetzungen: en/de deckungsgleich, alle isg_error-Keys vorhanden."""

from __future__ import annotations

import json
from pathlib import Path
import re

BASE = Path(__file__).parent.parent / "custom_components" / "stiebel_isg_aio"


def _keys(d: dict, prefix: str = "") -> set[str]:
    out: set[str] = set()
    for k, v in d.items():
        p = f"{prefix}.{k}" if prefix else k
        out |= _keys(v, p) if isinstance(v, dict) else {p}
    return out


def _load(lang: str) -> dict:
    return json.loads((BASE / "translations" / f"{lang}.json").read_text())


def test_en_de_same_keys():
    assert _keys(_load("en")) == _keys(_load("de"))


def test_all_exception_keys_translated():
    used = set()
    for py in BASE.glob("*.py"):
        used |= set(re.findall(r'isg_error\(\s*\w+,\s*"(\w+)"', py.read_text()))
    assert used, "keine isg_error-Aufrufe gefunden"
    for lang in ("en", "de"):
        assert used <= set(_load(lang)["exceptions"]), lang
