# Stiebel Eltron / Tecalor ISG — All-in-One for Home Assistant

🇬🇧 English | [🇩🇪 Deutsch](#deutsch)

A single Home Assistant custom integration (`stiebel_isg_aio`) that combines two data sources of
the ISG (Internet Service Gateway) under **one Home Assistant device**:

1. **Modbus TCP (port 502)** via [`pystiebeleltron`](https://pypi.org/project/pystiebeleltron/)
   (`>=0.8.0,<0.12.0`): operating data and the officially writable control values.
2. **ISG web UI scrape (`/?s=…` + `save.php`)**: the installer/service parameters that are not
   available over Modbus. Reading always works, **writing only behind a lock and a version gate**.

**Tecalor** (e.g. THZ 404 eco) and **Stiebel Eltron** (e.g. LWZ) units share the same ISG, the same
Modbus registers and the same web UI, so the integration covers both brands.

Without a web UI host the integration runs with **Modbus only** (still one device, no web UI
coordinator, no version gate). **No MQTT** is used; history is stored by the HA recorder.

> **Disclaimer.** This is an unofficial community project, not affiliated with Stiebel Eltron or
> Tecalor. The integration can **write to your heat pump**. Wrong values can affect comfort,
> efficiency or equipment. Use at your own risk. Writing is disabled by default behind a lock
> (see below). Installer parameters are meant for qualified personnel.

> **AI-assisted development.** This integration was written largely by an AI coding agent
> (Claude, run through OpenCode) under the direction of the repository owner. The owner reviewed
> the results and tested them on a real Tecalor THZ 404 eco. Review the code before trusting it
> with write access to your heat pump.

## Tested with

| Item | Version |
|---|---|
| Heat pump | Tecalor THZ 404 eco |
| ISG web UI | v12.2.2 |
| Home Assistant | ≥ 2026.10 (see `hacs.json`) |

Other LWZ/THZ models with the same ISG should work for the Modbus part (the config flow accepts
the `LWZ` and `LWZ_x04_SOL` controller models of `pystiebeleltron`). The web UI parameter map was
only verified against ISG web v12.2.2; other versions are read-only (see *Version gate*).

## What you get

- **Sensors** from Modbus: temperatures, setpoints, dew points, humidity, supply/extract air, fan
  speeds, energy counters and more.
- **Binary sensors** for the operating status bits.
- **Climate** for heating circuit 1 and 2 (target temperature) and a **select** for the
  operating mode.
- **Switches** for SG Ready.
- **39 web UI sensors** (installer parameters) as `sensor`.
- **Numbers** for writing: 17 Modbus values (room, DHW and manual setpoints, heating curve,
  fan stages) and 8 web UI installer parameters. All are created **disabled by default**.
- **Lock** `lock.stiebel_isg_aio_schreibschutz` guarding every write.
- **Sensor** "ISG web version" (also shown as the device `sw_version`).

## Installation

### Marketplace (Home Assistant 2026.11+)
1. *Settings → Marketplace* → ⋮ → *Custom repositories* → add this repository URL, category
   **Integration** (until the repository is listed in the default catalog).
2. Install "Stiebel Eltron / Tecalor ISG (All-in-One)". A restart is usually not needed.
3. *Settings → Devices & services → Add integration → Stiebel Eltron / Tecalor ISG*.

On Home Assistant 2026.10 the same steps work with HACS (restart after installing).

### Manual
Copy `custom_components/stiebel_isg_aio/` to `<config>/custom_components/stiebel_isg_aio/`,
restart Home Assistant and add the integration. The built-in `modbus` integration is used as a
dependency.

## Configuration

| Option | Default | Meaning |
|---|---|---|
| Host / port | – / 502 | Modbus TCP of the ISG |
| Modbus interval | 30 s | Modbus polling |
| WebUI host | empty | Empty ⇒ Modbus only. Set ⇒ web UI coordinator and web UI entities |
| WebUI interval | 600 s | Web UI polling |
| Auto re-lock | 15 min | The lock closes again after this time (0 = off) |

All options can be changed later (options flow, reloads the entry). Host, port and web UI host
can be changed via *⋮ → Reconfigure* without losing entities or history.

If the ISG is discovered via DHCP (hostname `servicewelt*`), the entry is bound to its MAC
address and a changed IP address is picked up automatically.

The device is named **ISG** (brand-neutral), so entity IDs look like `sensor.isg_outside_temperature`.
Installations from v0.2.0 or older keep their entity IDs; only the device name (and thus the
displayed entity names) changes from "Tecalor ISG" to "ISG" unless you renamed the device.

For bug reports: *device page → ⋮ → Download diagnostics* (host addresses are redacted).

## How data is updated

- **Modbus** is polled every *Modbus interval* (default 30 s). One poll reads all registers via
  `pystiebeleltron`; all Modbus entities update together.
- **Web UI** is polled every *WebUI interval* (default 600 s). Each poll fetches every parameter page
  once. Installer parameters rarely change, so a long interval keeps load on the ISG low.
- After a write the matching coordinator refreshes at once, so the new value shows without waiting.
- If the ISG cannot be reached, the affected entities become `unavailable`; the log notes the lost
  connection once and once again when it is back.

## Writing safely

### Lock
`lock.stiebel_isg_aio_schreibschutz` guards **all** write paths (Modbus and web UI), also without
a web UI host. It is **locked** by default. The state is held in memory only, so it is locked again
after every Home Assistant restart. After unlocking, it re-locks automatically after the
configured time.

### Enabling number entities
All `number` entities are created but **disabled by default**. Enable only those you need:
Settings → Devices & services → device → entities (show disabled) → entity → cog → *Enabled*.
Writing still requires an unlocked lock.

### Order of checks
- **Modbus write:** lock unlocked → range check against the `pystiebeleltron` limits → write.
- **Web UI write:** version gate → lock unlocked → range/step → POST. Otherwise a clear error is
  raised and **nothing is sent**.

### Version gate
The ISG web version read from the page must be listed in `TESTED_ISG_WEB_VERSIONS` (currently
`v12.2.2`). If not, reading continues, **web UI writing is blocked** (Modbus writing is not), and
a repair issue is shown. The web UI value IDs can change with ISG firmware, hence this gate.

### Audit event
Every write attempt, successful **and** rejected, fires the event `stiebel_isg_aio_write` with
`entity`, `old`, `new`, `user`, `result` (`ok` / `rejected` / `error`), `source`
(`modbus` / `webui`) and `reason`. You can use it for logging or notifications.

## Use cases

- **One dashboard for the heat pump**: operating data (Modbus) and installer parameters (web UI)
  on one device, with long-term statistics from the recorder.
- **PV surplus / SG Ready**: switch SG Ready from an automation when there is solar surplus.
- **Tuning short cycling**: watch compressor and hysteresis parameters over weeks, then change
  them carefully from Home Assistant instead of the ISG web page.
- **Audit**: get notified about every write attempt, including rejected ones.

## Automation examples

Entity IDs below are examples; take the real ones from the device page.

Notify on every write attempt:

```yaml
automation:
  - alias: "ISG: write attempt"
    triggers:
      - trigger: event
        event_type: stiebel_isg_aio_write
    actions:
      - action: notify.notify
        data:
          message: >-
            {{ trigger.event.data.entity }}: {{ trigger.event.data.old }} → {{ trigger.event.data.new }}
            ({{ trigger.event.data.result }}, {{ trigger.event.data.source }})
```

SG Ready on PV surplus (unlock, switch, lock again):

```yaml
automation:
  - alias: "ISG: SG Ready on PV surplus"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.grid_export_power
        above: 2000
        for: "00:10:00"
    actions:
      - action: lock.unlock
        target:
          entity_id: lock.stiebel_isg_aio_schreibschutz
      - action: switch.turn_on
        target:
          entity_id: switch.isg_sg_ready_active
      - action: lock.lock
        target:
          entity_id: lock.stiebel_isg_aio_schreibschutz
```

## Removal

1. *Settings → Devices & services → Stiebel Eltron / Tecalor ISG → ⋮ → Delete*. Entities, the
   device and the lock state are removed; the recorder history stays until it is purged.
2. Optional: remove the files via *Marketplace → ⋮ → Remove* (or delete
   `<config>/custom_components/stiebel_isg_aio/` for a manual install) and restart Home Assistant.

Removing the integration does not change any setting on the heat pump.

## Migrating from the old Modbus integration or an MQTT scraper

There is **no automatic migration**. The following method keeps entity IDs **and history**. It has
been used once on the author's system (85 Modbus entities plus 39 scraper sensors), without data
loss. Treat it as advanced and **take a backup/snapshot first**.

1. Set up this integration next to the old one and check that the values match.
2. Back up `.storage/core.entity_registry` and take a VM/container snapshot.
3. For each old entity: **remove it from the entity registry**, then **rename the new entity to the
   old entity ID** (UI: entity settings → entity ID, or the websocket command
   `config/entity_registry/update` with `new_entity_id`).
4. The recorder refuses to move history to an existing ID. This is expected (log lines such as
   "Cannot rename/migrate history"): the new entity simply writes into the old history, so
   graphs and statistics continue.
5. Entities that are `unavailable` on your system should not be switched over.
6. Afterwards disable or remove the old integration. If you stop an MQTT scraper, clear its retained
   discovery/state topics, otherwise the MQTT entities come back.

Dashboards and automations keep working because the IDs stay the same. The `unique_id` is based on
the config entry plus the Modbus field name or web UI value ID.

## Known limitations

- On the author's THZ 404 eco these entities stay `unavailable` (the ISG returns no value; cause
  not established): SG Ready inputs 1/2, compressor speed, compressor starts, defrost initiated,
  FEK values, humidity HC1 and some actual/target temperatures. They may work on other units.
- The Climate entities have no preset modes; use the operating mode select.
- Not live-tested: Climate `set_hvac_mode`, the SG Ready switch, fan stages 0 and 2.
- Web UI scraping depends on the ISG firmware. Only v12.2.2 was verified.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Setup: *Modbus connection failed* | Check host and port 502 and that Modbus TCP is enabled on the ISG. |
| Setup: *Conflict with an existing Modbus connection* | Home Assistant's `modbus` integration already holds a connection to this host with different settings (e.g. a `modbus:` YAML hub). Remove or align it. |
| Setup: *Controller model not supported* | Only the LWZ family (`LWZ`, `LWZ_x04_SOL`) is supported. WPM units are not. |
| Setup: *WebUI not reachable* / *No ISG web version found* | Open `http://<isg>/` in a browser. Leave the WebUI host empty to run with Modbus only. |
| Entry shows *retrying setup* | The ISG was offline at start. It retries on its own. |
| Many entities `unavailable` | The ISG returns no value for these registers on your unit (see *Known limitations*). |
| Write fails with *Write protection active* | Unlock `lock.stiebel_isg_aio_schreibschutz` first. |
| Repair issue *ISG web version not tested* | Your firmware is newer than v12.2.2. Web UI writing stays blocked; reading and Modbus writing continue. Please open an issue with diagnostics. |

For an issue, attach *diagnostics* (device page → ⋮) and a debug log (*integration page → ⋮ →
Enable debug logging*).

## Tests

```bash
pip install -r requirements-test.txt   # Python >= 3.14 (pytest-homeassistant-custom-component)
pytest -q                              # offline, mocked HA; live tests are skipped
ISG_HOST=<isg-ip-or-hostname> pytest -q   # additionally runs live tests against a real ISG
```

See [`tests/README.md`](./tests/README.md).

## Credits / License

MIT, see [`LICENSE`](./LICENSE). The Modbus register mapping and concepts are derived from
[`pail23/stiebel_eltron_isg_component`](https://github.com/pail23/stiebel_eltron_isg_component)
(MIT).

---

<a id="deutsch"></a>

# Deutsch

[🇬🇧 English](#stiebel-eltron--tecalor-isg--all-in-one-for-home-assistant) | 🇩🇪 Deutsch

Eine einzige Home-Assistant-Custom-Integration (`stiebel_isg_aio`), die zwei Datenquellen des ISG
(Internet Service Gateway) unter **einem HA-Gerät** zusammenführt:

1. **Modbus TCP (Port 502)** über [`pystiebeleltron`](https://pypi.org/project/pystiebeleltron/)
   (`>=0.8.0,<0.12.0`): Betriebsdaten und die offiziell schreibbaren Regelwerte.
2. **ISG-WebUI-Scrape (`/?s=…` + `save.php`)**: die Fachmann-/Service-Parameter, die über Modbus
   nicht verfügbar sind. Lesen immer, **Schreiben nur hinter Lock und Versions-Gate**.

**Tecalor** (z. B. THZ 404 eco) und **Stiebel Eltron** (z. B. LWZ) sind baugleich (gleiches ISG,
gleiche Modbus-Register, gleiche WebUI). Die Integration gilt für beide Marken.

Ohne WebUI-Host läuft die Integration **nur mit Modbus** (ein Gerät, kein WebUI-Coordinator, kein
Versions-Gate). Es wird **kein MQTT** verwendet; die Historie legt der HA-Recorder an.

> **Haftungshinweis.** Inoffizielles Community-Projekt ohne Verbindung zu Stiebel Eltron oder
> Tecalor. Die Integration kann **auf die Wärmepumpe schreiben**. Falsche Werte können Komfort,
> Effizienz oder die Anlage beeinträchtigen. Nutzung auf eigenes Risiko. Schreiben ist
> standardmäßig hinter einem Lock gesperrt (siehe unten). Fachmann-Parameter sind für
> qualifiziertes Personal gedacht.

> **KI-gestützte Entwicklung.** Diese Integration wurde größtenteils von einem KI-Coding-Agenten
> (Claude, über OpenCode) unter Anleitung des Repository-Inhabers geschrieben. Der Inhaber hat die
> Ergebnisse geprüft und auf einer echten Tecalor THZ 404 eco getestet. Prüfe den Code, bevor du
> ihm Schreibzugriff auf deine Wärmepumpe gibst.

## Getestet mit

| Punkt | Version |
|---|---|
| Wärmepumpe | Tecalor THZ 404 eco |
| ISG-WebUI | v12.2.2 |
| Home Assistant | ≥ 2026.10 (siehe `hacs.json`) |

Andere LWZ-/THZ-Modelle mit demselben ISG sollten für den Modbus-Teil funktionieren (der Config-Flow
akzeptiert die Reglermodelle `LWZ` und `LWZ_x04_SOL` aus `pystiebeleltron`). Die WebUI-Parameter-Map
wurde nur gegen ISG-Web v12.2.2 geprüft; andere Versionen sind nur lesend (siehe *Versions-Gate*).

## Funktionsumfang

- **Sensoren** aus Modbus: Temperaturen, Sollwerte, Taupunkte, Feuchte, Zu-/Abluft, Lüfterdrehzahlen,
  Energiezähler und mehr.
- **Binary-Sensoren** für die Betriebsstatus-Bits.
- **Climate** für Heizkreis 1 und 2 (Solltemperatur) und ein **Select** für die Betriebsart.
- **Schalter** für SG Ready.
- **39 WebUI-Sensoren** (Fachmann-Parameter) als `sensor`.
- **Numbers** zum Schreiben: 17 Modbus-Werte (Raum-, Warmwasser- und Handbetrieb-Sollwerte,
  Heizkurve, Lüfterstufen) und 8 WebUI-Fachmann-Parameter. Alle werden **standardmäßig deaktiviert**
  angelegt.
- **Lock** `lock.stiebel_isg_aio_schreibschutz`, der jeden Schreibzugriff absichert.
- **Sensor** „ISG-Web-Version" (steht auch in der Geräte-`sw_version`).

## Installation

### Marketplace (Home Assistant 2026.11+)
1. *Einstellungen → Marketplace* → ⋮ → *Benutzerdefinierte Repositories* → Repository-URL
   eintragen, Kategorie **Integration** (bis das Repo im Standard-Katalog gelistet ist).
2. „Stiebel Eltron / Tecalor ISG (All-in-One)" installieren. Ein Neustart ist meist nicht nötig.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Stiebel Eltron / Tecalor ISG*.

Unter Home Assistant 2026.10 funktioniert dasselbe mit HACS (danach neu starten).

### Manuell
`custom_components/stiebel_isg_aio/` nach `<config>/custom_components/stiebel_isg_aio/` kopieren,
HA neu starten, Integration hinzufügen. Die HA-Integration `modbus` wird als Abhängigkeit genutzt.

## Konfiguration

| Option | Default | Bedeutung |
|---|---|---|
| Host / Port | – / 502 | Modbus-TCP des ISG |
| Modbus-Intervall | 30 s | Polling Modbus |
| WebUI-Host | leer | Leer ⇒ nur Modbus. Gesetzt ⇒ WebUI-Coordinator und WebUI-Entities |
| WebUI-Intervall | 600 s | Polling WebUI |
| Auto-Re-Lock | 15 min | Der Lock sperrt sich nach dieser Zeit wieder (0 = aus) |

Alle Optionen lassen sich nachträglich ändern (Options-Flow, lädt den Eintrag neu). Host, Port und
WebUI-Host lassen sich über *⋮ → Neu konfigurieren* ändern, Entities und Verlauf bleiben erhalten.

Wird die ISG per DHCP erkannt (Hostname `servicewelt*`), wird der Eintrag an die MAC-Adresse
gebunden und eine geänderte IP automatisch übernommen.

Das Gerät heißt **ISG** (markenneutral), Entity-IDs also z. B. `sensor.isg_outside_temperature`.
Installationen bis v0.2.0 behalten ihre Entity-IDs; nur der Gerätename (und damit die angezeigten
Entity-Namen) wechselt von „Tecalor ISG“ zu „ISG“, sofern das Gerät nicht umbenannt wurde.

Für Fehlerberichte: *Geräteseite → ⋮ → Diagnose herunterladen* (Host-Adressen sind geschwärzt).

## Datenaktualisierung

- **Modbus** wird alle *Modbus-Intervall* abgefragt (Standard 30 s). Ein Durchlauf liest alle
  Register über `pystiebeleltron`; alle Modbus-Entities aktualisieren sich gemeinsam.
- **WebUI** wird alle *WebUI-Intervall* abgefragt (Standard 600 s). Jede Parameterseite wird pro
  Durchlauf einmal geladen. Fachmann-Parameter ändern sich selten; das lange Intervall schont das ISG.
- Nach einem Schreibvorgang aktualisiert sich der passende Coordinator sofort.
- Ist das ISG nicht erreichbar, werden die betroffenen Entities `unavailable`; das Log meldet den
  Verbindungsverlust einmal und die Wiederherstellung einmal.

## Sicher schreiben

### Lock
`lock.stiebel_isg_aio_schreibschutz` sichert **alle** Schreibwege (Modbus und WebUI), auch ohne
WebUI-Host. Standard ist **gesperrt**. Der Zustand liegt nur im Speicher, ist also nach jedem
HA-Neustart wieder gesperrt. Nach dem Entsperren sperrt der Auto-Re-Lock nach der eingestellten
Zeit automatisch wieder.

### Number-Entities aktivieren
Alle `number`-Entities werden angelegt, sind aber **standardmäßig deaktiviert**. Nur die aktivieren,
die du brauchst: Einstellungen → Geräte & Dienste → Gerät → Entities (deaktivierte einblenden) →
Entity → Zahnrad → *Aktiviert*. Geschrieben wird trotzdem nur bei entsperrtem Lock.

### Reihenfolge der Prüfungen
- **Modbus-Schreiben:** Lock entsperrt → Bereichsprüfung gegen die Grenzen von `pystiebeleltron`
  → Schreiben.
- **WebUI-Schreiben:** Versions-Gate → Lock entsperrt → Range/Step → POST. Andernfalls gibt es eine
  klare Fehlermeldung und **es wird nichts gesendet**.

### Versions-Gate
Die gelesene ISG-Web-Version muss in `TESTED_ISG_WEB_VERSIONS` stehen (aktuell `v12.2.2`). Sonst
läuft das Lesen weiter, **WebUI-Schreiben ist gesperrt** (Modbus-Schreiben nicht), und es erscheint
ein Repairs-Eintrag. Die WebUI-Value-IDs können sich mit der ISG-Firmware ändern, daher dieses Gate.

### Audit-Event
Jeder Schreibversuch, erfolgreich **und** abgelehnt, feuert das Event `stiebel_isg_aio_write` mit
`entity`, `old`, `new`, `user`, `result` (`ok` / `rejected` / `error`), `source`
(`modbus` / `webui`) und `reason`. Nutzbar für Protokoll oder Benachrichtigungen.

## Anwendungsfälle

- **Ein Dashboard für die Wärmepumpe**: Betriebsdaten (Modbus) und Fachmann-Parameter (WebUI) an
  einem Gerät, mit Langzeitstatistik aus dem Recorder.
- **PV-Überschuss / SG Ready**: SG Ready per Automation bei Solarüberschuss schalten.
- **Takten optimieren**: Verdichter- und Hysterese-Parameter über Wochen beobachten und dann
  vorsichtig aus HA statt über die ISG-Webseite ändern.
- **Audit**: bei jedem Schreibversuch benachrichtigen, auch bei abgelehnten.

## Automations-Beispiele

Die Entity-IDs sind Beispiele; die echten stehen auf der Geräteseite.

Benachrichtigung bei jedem Schreibversuch:

```yaml
automation:
  - alias: "ISG: Schreibversuch"
    triggers:
      - trigger: event
        event_type: stiebel_isg_aio_write
    actions:
      - action: notify.notify
        data:
          message: >-
            {{ trigger.event.data.entity }}: {{ trigger.event.data.old }} → {{ trigger.event.data.new }}
            ({{ trigger.event.data.result }}, {{ trigger.event.data.source }})
```

SG Ready bei PV-Überschuss (entsperren, schalten, wieder sperren):

```yaml
automation:
  - alias: "ISG: SG Ready bei PV-Überschuss"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.netz_einspeisung
        above: 2000
        for: "00:10:00"
    actions:
      - action: lock.unlock
        target:
          entity_id: lock.stiebel_isg_aio_schreibschutz
      - action: switch.turn_on
        target:
          entity_id: switch.isg_sg_ready_aktiv
      - action: lock.lock
        target:
          entity_id: lock.stiebel_isg_aio_schreibschutz
```

## Entfernen

1. *Einstellungen → Geräte & Dienste → Stiebel Eltron / Tecalor ISG → ⋮ → Löschen*. Entities,
   Gerät und Lock-Zustand werden entfernt; die Recorder-Historie bleibt bis zur Bereinigung.
2. Optional: Dateien über *Marketplace → ⋮ → Entfernen* löschen (bzw. bei manueller Installation
   `<config>/custom_components/stiebel_isg_aio/` löschen) und HA neu starten.

Das Entfernen ändert keine Einstellung an der Wärmepumpe.

## Umstieg von der alten Modbus-Integration oder einem MQTT-Scraper

Es gibt **keine automatische Migration**. Die folgende Methode erhält Entity-IDs **und Historie**.
Sie wurde einmal auf der Anlage des Autors angewendet (85 Modbus-Entities und 39 Scraper-Sensoren),
ohne Datenverlust. Sie ist für Fortgeschrittene gedacht, **vorher Backup/Snapshot anlegen**.

1. Diese Integration neben der alten einrichten und prüfen, ob die Werte übereinstimmen.
2. `.storage/core.entity_registry` sichern und einen VM-/Container-Snapshot anlegen.
3. Pro alter Entity: **aus der Entity-Registry entfernen**, danach die **neue Entity auf die alte
   Entity-ID umbenennen** (UI: Entity-Einstellungen → Entity-ID, oder der WebSocket-Befehl
   `config/entity_registry/update` mit `new_entity_id`).
4. Der Recorder verweigert das Umhängen der Historie auf eine existierende ID. Das ist erwartet
   (Logzeilen wie „Cannot rename/migrate history"): Die neue Entity schreibt einfach in die alte
   Historie, Diagramme und Statistiken laufen weiter.
5. Entities, die bei dir `unavailable` sind, nicht umstellen.
6. Danach die alte Integration deaktivieren oder entfernen. Wird ein MQTT-Scraper abgeschaltet, die
   retained Discovery-/State-Topics leeren, sonst kommen die MQTT-Entities zurück.

Dashboards und Automationen funktionieren weiter, weil die IDs gleich bleiben. Die `unique_id`
basiert auf Config-Entry plus Modbus-Feldname bzw. WebUI-Value-ID.

## Bekannte Einschränkungen

- Auf der THZ 404 eco des Autors bleiben diese Entities `unavailable` (das ISG liefert keinen Wert,
  Ursache nicht belegt): SG-Ready-Eingänge 1/2, Verdichterdrehzahl, Verdichterstarts, Abtauung
  eingeleitet, FEK-Werte, Feuchte HK1 und einige Ist-/Solltemperaturen. Bei anderen Anlagen
  funktionieren sie womöglich.
- Die Climate-Entities haben keine Preset-Modi; die Betriebsart steht im Select.
- Nicht live getestet: Climate `set_hvac_mode`, der SG-Ready-Schalter, Lüfterstufen 0 und 2.
- Das WebUI-Scraping hängt von der ISG-Firmware ab. Nur v12.2.2 wurde geprüft.

## Fehlersuche

| Symptom | Ursache / Lösung |
|---|---|
| Einrichtung: *Modbus connection failed* | Host und Port 502 prüfen und ob Modbus TCP im ISG aktiviert ist. |
| Einrichtung: *Conflict with an existing Modbus connection* | Die HA-Integration `modbus` hält zu diesem Host bereits eine Verbindung mit anderen Einstellungen (z. B. ein `modbus:`-YAML-Hub). Entfernen oder angleichen. |
| Einrichtung: *Controller model not supported* | Nur die LWZ-Familie (`LWZ`, `LWZ_x04_SOL`) wird unterstützt, keine WPM. |
| Einrichtung: *WebUI not reachable* / *No ISG web version found* | `http://<isg>/` im Browser öffnen. WebUI-Host leer lassen = nur Modbus. |
| Eintrag zeigt *Einrichtung wird wiederholt* | Das ISG war beim Start offline. Es wird automatisch erneut versucht. |
| Viele Entities `unavailable` | Das ISG liefert für diese Register keinen Wert (siehe *Bekannte Einschränkungen*). |
| Schreiben scheitert mit *Write protection active* | Zuerst `lock.stiebel_isg_aio_schreibschutz` entsperren. |
| Reparatur-Hinweis *ISG web version not tested* | Firmware neuer als v12.2.2. WebUI-Schreiben bleibt gesperrt; Lesen und Modbus-Schreiben laufen weiter. Bitte Issue mit Diagnose öffnen. |

Für ein Issue *Diagnose* (Geräteseite → ⋮) und ein Debug-Log (*Integrationsseite → ⋮ →
Debug-Protokollierung aktivieren*) anhängen.

## Tests

```bash
pip install -r requirements-test.txt   # Python >= 3.14 (pytest-homeassistant-custom-component)
pytest -q                              # offline, HA gemockt; Live-Tests werden übersprungen
ISG_HOST=<isg-ip-oder-hostname> pytest -q   # zusätzlich Live-Tests gegen ein echtes ISG
```

Siehe [`tests/README.md`](./tests/README.md).

## Herkunft / Lizenz

MIT, siehe [`LICENSE`](./LICENSE). Register-Mapping und Konzepte sind abgeleitet von
[`pail23/stiebel_eltron_isg_component`](https://github.com/pail23/stiebel_eltron_isg_component)
(MIT).
