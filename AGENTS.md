# stiebel-tecalor-isg-aio — Agent Rules

Public repository (HACS). Global host policies (secrets, git, infrastructure access) apply in addition.

## Purpose
Home Assistant custom integration `stiebel_isg_aio`: Modbus TCP plus ISG web UI for Stiebel Eltron / Tecalor heat pumps, one HA device.

## Rules
- Docs, code comments and commit messages in English (README keeps its German section).
- Never commit private hostnames, IP addresses, serial numbers, personal data, credentials or tokens, not even in tests or docs. Use generic examples (`192.0.2.x`).
- Machine-specific values (own ISG, own HA) live only in `LOCAL_ACCESS.md` (gitignored). Never move them into tracked files.
- Writing to the heat pump stays behind the lock and version gate. Never weaken these safeguards.
- Tests: `pip install -r requirements-test.txt && pytest`.
