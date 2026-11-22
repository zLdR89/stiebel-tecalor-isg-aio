"""
REFERENZ (nicht die finale Integrations-Datei, aber 1:1 übernehmbar).

Vollständige, VERIFIZIERTE Parameter-Map der ISG-Servicewelt-WebUI
(Tecalor THZ 404 eco / Stiebel Eltron LWZ, ISG-Web v12.2.2).

Quelle: produktiv laufender Scraper (Servicewelt-Skript, alle 39 Werte
werden real geliefert). Für den AIO-Build wird diese Map übernommen und für die
schreibbaren Parameter um (writable, min, max, step) ergänzt.

WICHTIG:
- Lesen: GET http://<host>/?s=<page>  → Regex jsvalues['<vid>']['val']='<wert>'
- Schreiben (nur Phase 3, nur hinter Lock + Versions-Gate):
    POST http://<host>/save.php  body: data=[{"name":"<vid>","value":"<wert>"}]
  (Dezimaltrennzeichen wie in der WebUI: KOMMA, z.B. "2,0")
- min/max/step unten sind KONSERVATIVE Startwerte. Vor Aktivierung des Schreibens
  final gegen die WebUI-Anzeige (getValidcode-Regex je Feld) bestätigen.
"""

# Feld-Reihenfolge: page, vid, object_id, name, unit, icon, writable, vtype, vmin, vmax, vstep
# writable=False => read-only Sensor. writable=True => number/select hinter Lock.
# vtype/vmin/vmax: ECHTE Werte aus valSettings['val<id>'] der ISG-WebUI (v12.2.2), real ausgelesen.
#   vtype 'int'   -> step 1
#   vtype 'float' -> step 0.1  (WebUI akzeptiert 1 Nachkommastelle, getValidcode 'float')
#   vtype 'double'-> step 0.01 (2 Nachkommastellen)
WEBUI_PARAMS = [
    # --- 4,0,2 HEIZKURVE HK1 ---  (Steigung bevorzugt via Modbus gradient_hk1/1007 schreiben!)
    ("4,0,2", "35",  "hk1_steigung",            "HK1 Steigung",               None,   "mdi:chart-bell-curve-cumulative", False, None,   None, None, None),
    ("4,0,2", "16",  "hk1_fusspunkt",           "HK1 Fusspunkt",              "°C",   "mdi:chart-line",                  False, None,   None, None, None),
    ("4,0,2", "37",  "hk1_raumeinfluss",        "HK1 Raumeinfluss",           None,   "mdi:home-thermometer",            False, None,   None, None, None),
    ("4,0,2", "127", "hk1_anteil_vorlauf",      "HK1 Anteil Vorlauf",         "%",    "mdi:percent",                     False, None,   None, None, None),
    ("4,0,2", "22",  "hk1_hktemp_soll_max",     "HK1 HK-Temp Soll Max",       "°C",   "mdi:thermometer-high",            False, None,   None, None, None),
    ("4,0,2", "56",  "hk1_hktemp_soll_min",     "HK1 HK-Temp Soll Min",       "°C",   "mdi:thermometer-low",             False, None,   None, None, None),
    # --- 4,0,4 GRUNDEINSTELLUNG HEIZEN ---
    ("4,0,4", "61",  "integralanteil_heizen",   "Integralanteil Heizen",      "K·min","mdi:sigma",                       True,  "int",  1,    999,  1),  # Hauptstellhebel Takten (ISG min1/max999)
    ("4,0,4", "130", "max_stufen_heizung",      "Max Stufen Heizung",         None,   "mdi:stairs",                      False, None,   None, None, None),
    ("4,0,4", "21",  "max_vorlauftemp_heizen",  "Maximale Vorlauftemp Heizen","°C",   "mdi:thermometer-high",            False, None,   None, None, None),
    ("4,0,4", "40",  "sommerbetrieb",           "Sommerbetrieb",              "°C",   "mdi:weather-sunny",               False, None,   None, None, None),
    ("4,0,4", "133", "hysterese_sommer_winter", "Hysterese Sommer Winter",    "K",    "mdi:sun-snowflake",               False, None,   None, None, None),
    ("4,0,4", "34",  "daempfung_aussentemp",    "Daempfung Aussentemp",       "h",    "mdi:timer-sand",                  False, None,   None, None, None),
    ("4,0,4", "64",  "bivalenz_heizung",        "Bivalenz Heizung",           "°C",   "mdi:call-split",                  False, None,   None, None, None),
    ("4,0,4", "131", "zeitsperre_ne_heizen",    "Zeitsperre NE Heizen",       "min",  "mdi:timer-lock",                  False, None,   None, None, None),
    ("4,0,4", "134", "korrektur_at",            "Korrektur AT",               "K",    "mdi:thermometer-plus",            False, None,   None, None, None),
    ("4,0,4", "187", "maskierzeit_temp_messung","Maskierzeit Temp Messung",   "min",  "mdi:timer-outline",               False, None,   None, None, None),
    # --- 4,0,5 HYSTERESEN ---  (ECHTE Grenzen aus valSettings)
    ("4,0,5", "162", "hysterese_1",             "Hysterese 1",                "K",    "mdi:format-line-spacing",         True,  "float",0,    10,   0.1),
    ("4,0,5", "163", "hysterese_2",             "Hysterese 2",                "K",    "mdi:format-line-spacing",         True,  "float",0,    10,   0.1),
    ("4,0,5", "164", "hysterese_3",             "Hysterese 3",                "K",    "mdi:format-line-spacing",         True,  "float",0,    5,    0.1),
    ("4,0,5", "165", "hysterese_4",             "Hysterese 4",                "K",    "mdi:format-line-spacing",         True,  "float",0,    5,    0.1),
    ("4,0,5", "166", "hysterese_5",             "Hysterese 5",                "K",    "mdi:format-line-spacing",         True,  "float",0,    5,    0.1),
    ("4,0,5", "167", "asymetrie_der_hysteresen","Asymetrie der Hysteresen",   None,   "mdi:arrow-expand-vertical",       True,  "int",  1,    5,    1),
    # --- 4,6,2 KAELTEAGGREGAT ---
    ("4,6,2", "152", "verdichter_taktung",      "Verdichter Taktung",         "min",  "mdi:timer-cog-outline",           True,  "int",  0,    20,   1),  # Taktsperre-artig (ISG min0/max20)
    ("4,6,2", "153", "drehzahl_fortlueftung",   "Drehzahl Fortlueftung",      "%",    "mdi:fan",                         False, None,   None, None, None),
    # --- 4,6,5 PUMPENZYKLEN ---
    ("4,6,5", "155", "pumpenzyklen_min",        "Pumpenzyklen Min",           None,   "mdi:sync-circle",                 False, None,   None, None, None),
    ("4,6,5", "154", "pumpenzyklen_max",        "Pumpenzyklen Max",           None,   "mdi:sync-circle",                 False, None,   None, None, None),
    ("4,6,5", "157", "pumpenzyklen_at_min",     "Pumpenzyklen AT Min",        "°C",   "mdi:sync-circle",                 False, None,   None, None, None),
    ("4,6,5", "156", "pumpenzyklen_at_max",     "Pumpenzyklen AT Max",        "°C",   "mdi:sync-circle",                 False, None,   None, None, None),
    # --- 4,6,4 PUMPEN ---
    ("4,6,4", "370", "pumpendrehzahl_ww",       "Pumpendrehzahl WW",          "%",    "mdi:pump",                        False, None,   None, None, None),
    ("4,6,4", "369", "pumpendrehzahl_heizen",   "Pumpendrehzahl Heizen",      "%",    "mdi:pump",                        False, None,   None, None, None),
    ("4,6,4", "439", "nachlauf_mischerpumpe",   "Nachlauf Mischerpumpe",      "min",  "mdi:pump",                        False, None,   None, None, None),
    # --- 4,1,1 WW-GRUNDEINSTELLUNG ---
    ("4,1,1", "60",  "ww_hysterese",            "WW Hysterese",               "K",    "mdi:water-thermometer",           False, None,   None, None, None),
    ("4,1,1", "111", "ww_zeitsperre_ne",        "WW Zeitsperre NE",           "min",  "mdi:timer-lock",                  False, None,   None, None, None),
    ("4,1,1", "112", "ww_temp_freigabe_ne",     "WW Temp Freigabe NE",        "°C",   "mdi:thermometer",                 False, None,   None, None, None),
    ("4,1,1", "109", "ww_intervall_antilegionellen","WW Intervall Antilegionellen","d","mdi:bacteria-outline",           False, None,   None, None, None),
    ("4,1,1", "62",  "ww_max_dauer_erzeugung",  "WW Max Dauer Erzeugung",     "h",    "mdi:timer",                       False, None,   None, None, None),
    ("4,1,1", "110", "ww_antilegionellentemperatur","WW Antilegionellentemperatur","°C","mdi:bacteria",                  False, None,   None, None, None),
    ("4,1,1", "113", "ww_ne_stufe",             "WW NE Stufe",                None,   "mdi:stairs",                      False, None,   None, None, None),
    ("4,1,1", "115", "ww_max_vorlauftemp",      "WW Maximale Vorlauftemp",    "°C",   "mdi:thermometer-high",            False, None,   None, None, None),
]

# HINWEIS zu den Grenzen: vtype/vmin/vmax der writable-Parameter wurden am 2026-11-06 REAL
# aus valSettings['val<id>'] der ISG (v12.2.2) ausgelesen. Die restlichen writable=False-Felder
# könnten bei Bedarf später ebenso mit Grenzen versehen und freigeschaltet werden.

# ISG-Web-Versionen, mit denen diese val-ID-Map getestet wurde (Versions-Gate).
# Nur bei Match ist WebUI-SCHREIBEN erlaubt. Lesen läuft defensiv immer.
TESTED_ISG_WEB_VERSIONS = ["v12.2.2"]


# ---------------------------------------------------------------------------
# Typisierte Sicht auf WEBUI_PARAMS (die Tupel oben bleiben die Quelle der Wahrheit).
# ---------------------------------------------------------------------------
from dataclasses import dataclass  # noqa: E402


@dataclass(frozen=True)
class WebUiParam:
    """Ein WebUI-Parameter (val-ID) mit optionalen Schreibgrenzen."""

    page: str
    vid: str
    object_id: str
    name: str
    unit: str | None
    icon: str
    writable: bool
    vtype: str | None
    vmin: float | None
    vmax: float | None
    vstep: float | None


PARAMS: tuple[WebUiParam, ...] = tuple(WebUiParam(*row) for row in WEBUI_PARAMS)
PARAMS_BY_OBJECT_ID: dict[str, WebUiParam] = {p.object_id: p for p in PARAMS}
PAGES: tuple[str, ...] = tuple(dict.fromkeys(p.page for p in PARAMS))
