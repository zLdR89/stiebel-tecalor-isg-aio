"""
OPTIONALE Live-Tests gegen eine echte ISG. Werden automatisch GESKIPPT, wenn die
Umgebungsvariable ISG_HOST nicht gesetzt ist (CI/offline bleibt grün).

Lauf gegen echte Anlage:
    ISG_HOST=<isg-ip-or-hostname> pytest -q tests/test_live_isg.py

NUR LESEND — führt keine Writes aus.
"""

import os
import urllib.request

import pytest

from custom_components.stiebel_isg_aio import coordinator_webui as cw
from custom_components.stiebel_isg_aio import webui_params as params

ISG_HOST = os.environ.get("ISG_HOST")

pytestmark = pytest.mark.skipif(not ISG_HOST, reason="ISG_HOST nicht gesetzt — Live-Tests übersprungen")


@pytest.fixture(autouse=True)
def _allow_isg_socket():
    """Das HA-Test-Plugin sperrt Netzwerk (nur 127.0.0.1) — für Live-Tests den ISG freigeben."""
    import pytest_socket

    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts([ISG_HOST, "127.0.0.1"])
    yield


def fetch_page(host, page):
    return urllib.request.urlopen(f"http://{host}/?s={page}", timeout=15).read().decode("utf-8", "ignore")


class scrape:
    fetch_page = staticmethod(fetch_page)
    extract_isg_web_version = staticmethod(cw.extract_isg_web_version)


def test_version_is_in_allowlist():
    html = scrape.fetch_page(ISG_HOST, "4,0,4")
    version = scrape.extract_isg_web_version(html)
    assert version is not None, "keine versionsNummer gefunden"
    assert version in params.TESTED_ISG_WEB_VERSIONS, (
        f"ISG-Web-Version {version} nicht in TESTED_ISG_WEB_VERSIONS — "
        "Map neu verifizieren"
    )


def test_all_params_readable():
    """Alle gemappten val-IDs sollten auf ihrer Seite auffindbar sein (Wert oder leer)."""
    pages = {}
    missing = []
    for page, vid, oid, *_ in params.WEBUI_PARAMS:
        pages.setdefault(page, scrape.fetch_page(ISG_HOST, page))
        import re
        if not re.search(r"jsvalues\['" + re.escape(vid) + r"'\]", pages[page]):
            missing.append((page, vid, oid))
    assert not missing, f"val-IDs auf ihrer Seite nicht gefunden: {missing}"
