"""Hilfsmodul der Tests ohne Home Assistant (eigener Name statt conftest, damit es neben tests/ha nicht kollidiert).

Laedt const.py, model.py, api.py und alarm_rules.py als Paket 'nasowl_core', ohne custom_components/nas_owl/__init__.py
auszufuehren (das braucht Home Assistant). So laufen Parser- und Alarmtests mit reinem Python + aiohttp.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = ROOT / "custom_components" / "nas_owl"
FIXTURES = ROOT / "tests" / "fixtures"

if "nasowl_core" not in sys.modules:
    pkg = types.ModuleType("nasowl_core")
    pkg.__path__ = [str(PKG_DIR)]  # type: ignore[attr-defined]
    sys.modules["nasowl_core"] = pkg

const = importlib.import_module("nasowl_core.const")
model = importlib.import_module("nasowl_core.model")
api = importlib.import_module("nasowl_core.api")
alarm_rules = importlib.import_module("nasowl_core.alarm_rules")


def load_expected(case: str) -> dict:
    return json.loads((FIXTURES / "md" / case / "expected.json").read_text())


@pytest.fixture
def expected():
    return load_expected
