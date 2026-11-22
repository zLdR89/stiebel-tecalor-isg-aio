"""
Offline-Tests für die WebUI-Logik (kein Netz/keine echte ISG nötig).

Lauf:  pytest -q
"""

import pytest

from custom_components.stiebel_isg_aio import coordinator_webui as scrape
from custom_components.stiebel_isg_aio import webui_params as params


# ---------- Map-Konsistenz ----------

def test_param_map_has_expected_count():
    assert len(params.WEBUI_PARAMS) == 39


def test_object_ids_unique():
    oids = [p[2] for p in params.WEBUI_PARAMS]
    assert len(oids) == len(set(oids)), "object_ids müssen eindeutig sein"


def test_vid_unique_per_page():
    seen = set()
    for page, vid, *_ in params.WEBUI_PARAMS:
        key = (page, vid)
        assert key not in seen, f"doppelte (page,vid): {key}"
        seen.add(key)


def test_writable_rows_have_valid_bounds():
    for row in params.WEBUI_PARAMS:
        page, vid, oid, name, unit, icon, writable, vtype, vmin, vmax, vstep = row
        if writable:
            assert vtype in ("int", "float", "double"), f"{oid}: vtype"
            assert vmin is not None and vmax is not None and vstep is not None, f"{oid}: bounds"
            assert vmin < vmax, f"{oid}: min<max"
            if vtype == "int":
                assert vstep == 1
        else:
            assert vtype is None and vmin is None and vmax is None and vstep is None


def test_known_real_limits():
    """Echte, aus der ISG v12.2.2 ausgelesene Grenzen dürfen nicht versehentlich driften."""
    by_oid = {p[2]: p for p in params.WEBUI_PARAMS}
    integ = by_oid["integralanteil_heizen"]
    assert (integ[7], integ[8], integ[9]) == ("int", 1, 999)
    takt = by_oid["verdichter_taktung"]
    assert (takt[7], takt[8], takt[9]) == ("int", 0, 20)
    asym = by_oid["asymetrie_der_hysteresen"]
    assert (asym[7], asym[8], asym[9]) == ("int", 1, 5)


def test_tested_versions_present():
    assert "v12.2.2" in params.TESTED_ISG_WEB_VERSIONS


# ---------- Parser ----------

SAMPLE_HTML = """
... jsvalues['61'] = new Array();
jsvalues['61']['id']='val61';
jsvalues['61']['val']='200';
jsvalues['162']['val']='4,0';
jsvalues['99']['val']='';
jsvalues['98']['val']='?';
<span class="versionsNummer">v12.2.2</span>
"""


def test_extract_value_int():
    assert scrape.extract_value(SAMPLE_HTML, "61") == "200"


def test_extract_value_comma_to_dot():
    assert scrape.extract_value(SAMPLE_HTML, "162") == "4.0"


def test_extract_value_empty_is_none():
    assert scrape.extract_value(SAMPLE_HTML, "99") is None
    assert scrape.extract_value(SAMPLE_HTML, "98") is None


def test_extract_value_missing_is_none():
    assert scrape.extract_value(SAMPLE_HTML, "12345") is None


def test_extract_isg_web_version():
    assert scrape.extract_isg_web_version(SAMPLE_HTML) == "v12.2.2"


# ---------- Schreib-Hilfen (Format) ----------

@pytest.mark.parametrize("val,vtype,expected", [
    (2.0, "float", "2,0"),
    (4.5, "float", "4,5"),
    (0.1, "float", "0,1"),
    (200, "int", "200"),
    (20.0, "int", "20"),
    (0.3, "double", "0,30"),
])
def test_ha_float_to_webui(val, vtype, expected):
    assert scrape.ha_float_to_webui(val, vtype) == expected
