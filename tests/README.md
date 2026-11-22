# Tests

Two levels / Zwei Ebenen:

1. **Offline tests** (default, no network) — WebUI parameter map consistency, parser,
   write format, write safety (lock, version gate, bounds), config flow, coordinators,
   failure handling, climate, lifecycle.
   *Offline-Tests (Standard, kein Netz).*

2. **Optional live tests** (`test_live_isg.py`, `test_live_integration.py`) — only run when
   `ISG_HOST` is set, otherwise skipped. `test_live_isg.py` is read-only.
   *Optionale Live-Tests, nur mit gesetztem `ISG_HOST`.*

## Run / Ausführen

```bash
pip install -r requirements-test.txt

# Offline (always):
pytest -q

# Against a real system (read-only for test_live_isg.py):
ISG_HOST=<isg-ip-or-hostname> pytest -q
```
