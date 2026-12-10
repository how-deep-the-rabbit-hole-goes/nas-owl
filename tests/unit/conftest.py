"""Fixtures der Tests ohne Home Assistant. Die Module laedt core_loader.py.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import pytest
from core_loader import load_expected


@pytest.fixture
def expected():
    return load_expected


@pytest.fixture(autouse=True)
def _allow_local_sockets(request):
    """Die Abruf-Tests brauchen einen echten Server auf 127.0.0.1.

    Laufen sie zusammen mit den HA-Tests, sperrt das HA-Testplugin (pytest-socket) Sockets; dann hier freigeben.
    """
    if request.node.module.__name__.endswith(("test_api", "test_tls")):
        try:
            request.getfixturevalue("socket_enabled")
        except pytest.FixtureLookupError:
            pass
    yield
