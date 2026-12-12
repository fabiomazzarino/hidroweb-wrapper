# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Live integration tests against the ANA HidroWeb production API.

These tests are skipped automatically unless both ``HIDROWEBID`` and
``HIDROWEBPASSWD`` environment variables are set, and are excluded from
default ``pytest`` runs unless invoked with ``pytest -m integration``.
"""

import os
import pytest

from hidroweb_wrapper import HidroWebWrapper

HAS_CREDENTIALS = bool(os.getenv("HIDROWEBID") and os.getenv("HIDROWEBPASSWD"))

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not HAS_CREDENTIALS,
        reason="HIDROWEBID and HIDROWEBPASSWD environment variables are required for live integration tests.",
    ),
]


@pytest.fixture(scope="module")
def live_client() -> HidroWebWrapper:
    """Provides an authenticated HidroWebWrapper instance against the live ANA API."""
    return HidroWebWrapper(
        id=os.environ["HIDROWEBID"],
        password=os.environ["HIDROWEBPASSWD"],
        authcache=False,
    )


def test_live_oauth_authentication(live_client):
    """Authenticates against the live ANA OAuth service."""
    auth_tuple = live_client.ServiceOAuth()
    assert auth_tuple is not None, f"OAuth failed: {live_client.lasterror}"
    token, tokenauth, tokenexpiry = auth_tuple
    assert isinstance(token, str) and len(token) > 0
    assert isinstance(tokenauth, str) and len(tokenauth) > 0
    assert isinstance(tokenexpiry, str) and len(tokenexpiry) > 0


def test_live_catalog_queries(live_client):
    """Queries lightweight reference catalogs (UF, Bacia, and SP station inventory)."""
    ufs = live_client.ServiceHidroUF()
    assert isinstance(ufs, list) and len(ufs) >= 27, f"ServiceHidroUF failed: {live_client.lasterror}"

    bacias = live_client.ServiceHidroBacia()
    assert isinstance(bacias, list) and len(bacias) > 0, f"ServiceHidroBacia failed: {live_client.lasterror}"

    stations_sp = live_client.ServiceHidroInventarioEstacoes(state="SP")
    assert isinstance(stations_sp, list) and len(stations_sp) > 0, (
        f"ServiceHidroInventarioEstacoes failed: {live_client.lasterror}"
    )