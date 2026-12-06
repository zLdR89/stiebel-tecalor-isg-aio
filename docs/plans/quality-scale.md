# Plan: Integration Quality Scale (Bronze → Silver → Gold)

Stand: 2026-12-06. Quelle: https://contributors.home-assistant.io/core/quality-scale/rules/

Ziel: Regeln Bronze/Silver/Gold erfüllen bzw. begründet ausnehmen (`quality_scale.yaml`).
WebUI-Scraping bleibt (Custom-Integration, kein Core-Ziel). Release v0.2.0 nach Freigabe.

## Bronze
- [x] `coordinator.py` (Modbus + WebUI zusammen), Imports/Tests anpassen
- [x] README: Entfernen (EN/DE)
- [x] Config-Flow-Tests 100 %

## Silver
- [ ] Coverage >95 % je Modul
- [ ] `quality_scale.yaml` (exempt: Actions, Reauth, Trigger/Conditions)

## Gold
- [ ] `icons.json` statt `_attr_icon` (WebUI-Parameter übernehmen)
- [ ] README: Datenaktualisierung, Fehlersuche, Beispiele, Anwendungsfälle
- [ ] `quality_scale.yaml` Gold-Regeln (exempt: dynamic-devices, stale-devices)

## Platinum (optional, später)
- [ ] mypy strict in CI
