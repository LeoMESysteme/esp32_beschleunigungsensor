# XYZ Setup und lokale Fehlererkennung – Umsetzungsplan

> **Für die Umsetzung mit Agents** `superpowers:subagent-driven-development` oder `superpowers:executing-plans` verwenden. Die Checkboxen markieren zukünftige Arbeiten.

**Ziel** Ein Monteur kann einen ESP mit eigenem Sensor vor Ort über USB oder WLAN einrichten, prüfen und dessen Einstellungen auf weitere passende Geräte übertragen. Der ESP überwacht die Maschine selbstständig. CAN Edge ergänzt den Befund durch unabhängige Messungen.

**Architektur** Die Firmware besitzt die verbindlichen Einstellungen und prüft Änderungen aus Panel und Shell gemeinsam. Das zweite Panel nutzt die Messdarstellung von XYZ Live und hält Änderungen bis zur Bestätigung als Entwurf. Die Messung im autonomen Betrieb läuft unabhängig von Vorschau und Gateway.

**Technik** XIAO ESP32-S3, IIS3DWB, ESP-IDF 6.0.2, C++, bestehende XYZ-Frames, HTML/JavaScript, lokales Python-Werkzeug für die WLAN-Einrichtung, CAN Edge auf dem Raspberry Pi.

**Grundlage** Stand 16.12.2026, Firmware `main` bei `612d729`. Anforderungen aus der lokalen Ideensammlung `docs/lokal/denkansaetze-xyz-setup-panel.md` sind hier für Leser des Online-Repos enthalten. Die [Erkennungsarchitektur](../../firmware/detection-architecture.md), das [Ereignismodell](../../firmware/ereigniserkennung.md) und der [bisherige Integrationsplan](2026-12-04-sensor-node-latency-and-can-edge.md) liefern den technischen Kontext. Neue Dateinamen, Formate, Transportwege und Abnahmewerte sind Entwurfsentscheidungen. Die Projektdateien für die Umsetzung entstehen erst in den jeweiligen Aufgaben.

## Übergreifende Anforderungen

- **Eine lokale Messquelle pro ESP.** Beim heutigen Aufbau sind es die drei Achsen des IIS3DWB. Extern gemessene Drehzahl, Last, Temperatur oder Position gehen ausschließlich an CAN Edge. Ein neuer Sensortyp kann später die lokale Quelle eines anderen Knotens bilden.
- **Herkunft sichtbar halten.** „Automatisch vom ESP“ gilt für eigene Geräteinformationen, direkte Messungen und klar bezeichnete Schätzungen aus dem lokalen Signal. Vorgaben, Dateiwerte, Katalogdaten, Eingaben des Monteurs und Messungen von CAN Edge bekommen eigene Herkunftsangaben.
- **Zwei gleichwertige Bedienwege.** Das neue Panel und die Shell bedienen dieselben Gerätefunktionen. Hilfetexte und weiche Warnungen gehören ins Panel. Verbindliche Grenzen und die Prüfung auf gleichzeitige Änderungen liegen im Gerät.
- **Verbindung, Datenvorschau und Überwachung haben getrennte Zustände.** Verbinden und Status lesen starten keinen Messstream. Vorschau erfordert Moduswahl und Start. Ein aktivierter autonomer Betrieb misst auch bei geschlossener Oberfläche. Bestehende Aufnahmewerkzeuge behalten ihren bisherigen Startpfad im klassischen Betrieb.
- **Kompatibilität.** Bestehendes XYZ Live, alte Aufnahmen, gespeicherte Einstellungen, USB-Shell, bisherige TCP-Clients und GSVmulti bleiben Teil der Regression. Neue Diagnosen laufen zunächst im Beobachtungsmodus. Eine veränderte Warnregel darf das bisherige Alarmverhalten erst nach nachvollziehbarer Freigabe verändern.

## Reihenfolge und Arbeitsteilung

Die Kapitel sind nach Zuständigkeit geordnet. Diese Tabelle legt fest, was zuerst umgesetzt und wann etwas freigegeben wird.

| Etappe | Aufgaben und Abhängigkeiten | Nachweis zum Abschluss |
| --- | --- | --- |
| 0 · Ausgangsstand sichern | M0. Vertrag und Beispieldaten aus T1 vorziehen, WLAN-Ressourcentest aus T2 früh durchführen | Reproduzierbare Vergleichsläufe, gleicher Gerätevertrag für alle Beteiligten |
| 1 · Nur lesen | F1, USB-Teil T1, Gerüst P1 mit simuliertem Gerät. Parallel D1 mit bisherigen Testaufnahmen | Identischer Status in Panel und Shell, null unbeabsichtigte Streams oder Schreibvorgänge |
| 2 · Einrichten über USB | F2 → F3 → F4, T1 fertigstellen, P1 → P2 → P3, heutige Regeln aus P4 | A1 mit zwei Geräten und USB, bisherige Ereignisse in D1 unverändert, erstes vor Ort nutzbares Zwischenprodukt |
| 3 · WLAN und autonomer Betrieb | T2 mit F4 integrieren, A1 über WLAN wiederholen. Parallel D2 auf Basis von D1 und F3 | Beide Wege richten dasselbe Gerät ein. Verbindungsverlust unterbricht die lokale Überwachung in A2 nicht |
| 4 · Verschleiß und frühe Schäden | D2 und D3 getrennt messen, dann gemeinsam prüfen. D4 auf geprüften Signalpfad aufsetzen. P2 und P4 jeweils um neue Fähigkeiten ergänzen | Vergleich von Zeitmerkmalen, Drift, Bandenergie und Hüllkurve in A3. Funktionen einzeln abschaltbar |
| 5 · CAN Edge und Pilot | D5 kann ab dem Befundformat D1 mit Testdaten beginnen. A1–A3 mit der fertigen Kombination wiederholen | Freigabematrix je Sensortyp, Montage, Betriebsbereich, Bedienweg und Diagnoseverfahren mit offenen Einschränkungen |

**Verteilung bei der Umsetzung.** Ein Firmware-Agent verantwortet F1–F4 und die Integration von T1/T2 am Gerät. Ein Panel-Agent übernimmt Brücke, Browseradapter und P1–P4. Ein Diagnose-Agent liefert D1–D5 mit Referenzdaten und separaten Änderungen im Gateway-Repo. Bei gemeinsam genutzten Dateien integriert jeweils ein Verantwortlicher die Änderungen nacheinander. Die Koordination entscheidet über Protokolländerungen, strittige Messbefunde und Freigaben. Hardwareläufe auf demselben Board erfolgen nacheinander.

### M0 – Ausgangsstand und Testmaterial sichern

**Stand 16.12.2026** Der USB-Teil ist erledigt, siehe [Ausgangsprotokoll](../../validation/xyz-setup.md). Offen sind Montage und Stromversorgung im ersten Punkt und eine Aufnahme mit echten Rhythmusereignissen im zweiten.

- [ ] In `docs/validation/xyz-setup.md` die Stände beider Repos, Buildvarianten, Board, Sensor, Montage, Stromversorgung, Netzbedingungen, wirksames Preset und Lernstand festhalten. Mit den bestehenden Prüfungen aus A3 starten. Fehler schon im Ausgangsstand separat protokollieren.
- [ ] Je eine kurze Referenzaufnahme für Monitoring, Vollrate, ein normales Ereignis und einen Rhythmusfall über `scripts/capture_xyz.py` oder vorhandene Aufnahmen sichern. Eine Unterbrechung und einen Neustart im selben Boot ergänzen. Zu jedem Fall Sollwerte, Herkunft, Nutzungsrechte, Prüfsumme und Reproduktionsweg unter `tests/fixtures/xyz_setup/` ablegen. Große oder vertrauliche Messreihen lokal halten und einen kleinen reproduzierbaren Ersatz für die automatischen Tests liefern.
- [x] Die Beispieldaten aus beiden Forschungszweigen mit Commit-ID und Erzeugungsskript festhalten. Referenzrechnungen in den Umsetzungszweig übernehmen oder als versionierte Ein-/Ausgaben beilegen. Die späteren Tests müssen ohne ausgecheckte Forschungszweige funktionieren. Vergleichsprotokoll und freigegebene Testdaten gemeinsam committen.

### Was heute begrenzt ist

| Messgröße | Ausgangsstand | Folgerung für das Panel und die Tests |
| --- | --- | --- |
| Lernen und Gedächtnis | Lernzeit 30 s bis 7 Tage, mindestens 30 gelernte Fenster. Gleitender Horizont 60 s bis 24 h. Beide standardmäßig 1 h | Fortschritt in gültigen Fenstern und tatsächliche Bereitschaft anzeigen. Auch ein festes Band nutzt höchstens 86.400 Werte je Kanal. Bei längerer Lernzeit erklären, welcher Anteil in die Berechnung eingeht |
| Signalanalyse | Nativ rund 26,67 kHz, verarbeitet 10 kHz, FFT mit 4.096 Punkten, Linienabstand ca. 2,44 Hz | Feste Werte anzeigen. Ausgabeintervall 0 bis 3.600 s getrennt von FFT-Größe und intern benötigter Analyse behandeln. 0 schaltet die Spektrumausgabe ab |
| Ereignis | Vorlauf 0–10 s, Nachlauf 1–60 ruhige Sekundenfenster, Ereignislimit 1–600 s | Das Limit begrenzt die Laufzeit. Den gesamten Clip beim Ende aus dem Ring zu lesen funktioniert bei langen Ereignissen nicht. Während des Ereignisses fortlaufend abführen |
| Speicher | Rund 397 KiB für neun hybride Lernhistorien laut Modell. Separater XYZ-Ring mit 262.144 Sätzen à 6 Byte, 1,5 MiB für rund 26 s bei 10 kHz | Jede neue Merkmalsgruppe separat budgetieren. Für den Trend zunächst feste Referenz und laufende Summen verwenden. Eine weitere 24-h-Historie pro Merkmal nur nach Messung einplanen |
| Gesamtsystem mit WLAN bei Vollrate | Im Vergleichslauf 166 KiB interner Heap frei, größter Block 124 KiB, 5.074 KiB PSRAM frei, Kern 1 zu 22,8 % ausgelastet | Die Anteile einzelner Detektoren und die Reserven bei TLS-Verbindungsaufbau sind noch zu messen |
| Übertragung | 87 abgebrochene Aufnahmen in 1 h bei Ø 156,5 KiB/s über TCP. Auch frühere Einstellungen hatten Abbrüche | Offene Abnahme für lückenlose WLAN-Vollrate. Lokale Erfassung, Monitoring und Vorschau getrennt messen |

Quellen im Projekt sind die [Grenzprüfung und Bandberechnung](../../../main/monitor.cpp), der [Signalpfad](../../../main/processing.hpp), die [Lernhistorie](../../research/compact-learned-set.md), die [Ressourcenmessungen](../../firmware/optimierungen.md) und der [WLAN-Dauertest](../../wifi-tcp.md#stability-at-full-rate).

## Prüfschwerpunkte

| Fehlersituation | Erwartetes Verhalten | Zuständigkeit |
| --- | --- | --- |
| Falsches Gerät oder geänderte Shell-Einstellung seit dem Lesen | Anwendung bricht vor dem Schreiben ab und zeigt den neuen Stand | Firmware, Profilimport, Abnahme A1 |
| Verbindung oder Strom fällt beim Speichern aus | Nach erneutem Lesen ist eine vollständige alte oder neue Revision sichtbar. Kein doppeltes Ausführen | Firmware, Transport, A1 |
| Der Empfänger stockt, startet neu oder ist bereits durch CAN Edge belegt | Lokale Überwachung bleibt aktiv, Konflikte und Lücken werden sichtbar | Firmware, Transport, A2 |
| Gesunde Lastwechsel, Montagewechsel oder bereits geschädigter Lernlauf | Keine stillschweigende Freigabe als neue Gesundreferenz | Panel, Detektoren, A3 |
| Schwacher, wiederkehrender Schaden ohne Zeittrigger, fehlende Drehzahl oder abgeschnittene Spitzen | Kontrollclips und Qualitätsangaben bleiben verfügbar, Ursachenangabe nur bei ausreichenden Belegen | Detektoren, CAN Edge, A3 |

## Zielbild für den Monteur

1. **Verbinden.** USB oder WLAN wählen, Gerät und Montagepunkt abgleichen, Sensorzustand und aktive Profilversion prüfen. Bei laufender Überwachung die Zuordnung zum richtigen Knoten bestätigen.
2. **Konfiguration vorbereiten.** Bestehendes Profil vom Gerät als Datei exportieren, fremde Profildatei als Entwurf öffnen oder mit einem passenden Preset beginnen. Änderungen und Auswirkungen auf die Referenz ansehen.
3. **Prüfen.** Messvorschau gezielt starten, Signalqualität, Messbereich und tatsächliche Schwellen prüfen. Eine Vorschau des Entwurfs verwendet Replay oder simulierte Daten und trägt eine eigene Kennzeichnung. Eine reale Vorschau zeigt die gerade wirksame Gerätekonfiguration.
4. **Anwenden.** Zielgerät, Änderungen und Warnungen prüfen, bestätigen, Ergebnis erneut lesen. Erforderlichen Messneustart bewusst auslösen. Übernommene Parameter und noch ausstehende Wirkung getrennt anzeigen.
5. **Einmessen.** Repräsentativen gesunden Betrieb samt Übergängen erfassen. Referenz prüfen und freigeben, Testfall wiedergeben und Befund kontrollieren. Fehlende Betriebszustände als ausstehend protokollieren. Ein geprüfter Signalweg, eine freigegebene Referenz und ein nachgewiesener Erkennungsnutzen sind drei verschiedene Ergebnisse.
6. **Übergeben.** Gewählten Betriebsmodus aktivieren, Wiederanlauf prüfen, Profil und Abnahmebericht lokal exportieren. Bei einer Störung eine frühere vollständige Konfiguration als neuen geprüften Entwurf einspielen. Bei einem neuen Einbau die Referenz erneut bewerten.

## Entscheidungen an den Schnittstellen

### Bedienung über USB und WLAN

Ein normaler Browser kann den vorhandenen rohen TCP-Port nicht direkt wie ein Messclient verwenden. Zudem startet Port 5001 heute beim Verbinden die Aufnahme und verwirft eingehende Befehle. Daher ist für WLAN eine lokale Brücke auf dem Einrichtungsrechner vorgesehen. Sie stellt die zweite Seite samt lokalen Ressourcen bereit und übersetzt zwischen Browser und einem eigenen, geschützten TCP-Einrichtungskanal des ESP. Das funktioniert im lokalen Netz ohne laufendes CAN Edge. Für USB nutzt die Seite wie XYZ Live die vom Benutzer gewählten seriellen Ports. [Browsergrenzen bei TCP](https://developer.chrome.com/docs/iwa/direct-sockets) · [Portauswahl](https://developer.mozilla.org/en-US/docs/Web/API/Serial/requestPort) · [Heutiges TCP-Verhalten](../../wifi-tcp.md#select-tcp)

| Funktion | USB | WLAN |
| --- | --- | --- |
| Status und Einstellungen | Shell-Port MI_02 mit maschinenlesbarer Sitzung | Lokale Brücke, geschützter Einrichtungskanal, separate Berechtigung pro Zielgerät |
| Vorschau | MI_00 erst nach Start öffnen, vorab Modus reservieren | Brücke reicht explizit angeforderte Binärframes aus dem Einrichtungskanal an dieselbe Anzeige weiter |
| Dauerbetrieb | Shell bleibt bedienbar, sofern der Anschluss frei ist | CAN Edge bleibt lesender Messclient. Kein Konfigurationsschreiben auf Port 5001 |

**Erstzugang.** Für fabrikneue Geräte ohne WLAN-Zugangsdaten ist die Ersteinrichtung per USB oder eine vorbereitete Provisionierung vorgesehen. Bereits eingebuchte, gekoppelte Geräte lassen sich vor Ort allein über WLAN vollständig einrichten. Soll schon der allererste Kontakt kabellos funktionieren, braucht das Produkt zusätzlich einen Weg zur Erstanmeldung. Dieser Wunsch ist vor der WLAN-Freigabe zu klären. Der Profilimport kopiert keine Kopplung.

### T1 – Steuerung und Vorschau auf einem gemeinsamen Gerätevertrag

**Stand 16.12.2026.** Der lesende USB-Teil ist umgesetzt: `tools/xyz-setup-transport.js` mit USB- und simuliertem Adapter, am Board geprüft ([Ergebnis](../../validation/xyz-setup.md#t1-and-p1-setup-page-over-usb-read-only)). Ein versehentlich gewählter Datenport wird vor dem Autostart der Aufnahme geschlossen. Der Maschinenmodus für lange Anfragen ist seit F3 Teil 2 in der Firmware (`setup frame <Länge> <crc32>`, höchstens 2048 Byte, [Protokoll](../../xyz-setup-protocol.md#long-requests-in-a-frame)), offline geprüft; der USB-Adapter sendet noch keine Frames. Offen sind dieser Adapterteil, die Reservierung des Datenports und `onFrame`, sie kommen mit F4.

**Dateien** Neu `docs/xyz-setup-protocol.md`, `tests/fixtures/xyz_setup_v1.json`, `tests/test_xyz_setup_contract.py`, `tools/xyz-setup-transport.js` und `tests/test_xyz_setup_transport.mjs`. Integrationspunkte `main/shell.cpp`, `main/data_stream.cpp`, `main/frames.hpp` und `scripts/capture_xyz.py`.

- [ ] Vor dem Gerätecode Vertragsbeispiele anlegen. Ein reines `describe → read → status` ergibt null Messframes. Eine zweite Statusabfrage während der Vorschau darf die binären Frames nicht beschädigen. Falsche Geräte-ID, veraltete Revision und ein wiederholtes Startkommando mit gleicher Kennung gezielt testen.
- [ ] `SetupTransport.request(message) → Promise<reply>`, `onFrame(bytes)` und `close()` festlegen. Geräteoperationen sind `describe`, `read`, `status`, `validate`, `apply`, `preview.start` und `preview.stop`. Das Panel ordnet Antworten über `requestId` zu. Ein Sitzungswechsel verwirft ausstehende Aktionen. Die Firmware meldet bei Moduskonflikten den aktiven Besitzer und eine erlaubte nächste Aktion.
- [ ] Die bestehende Shell hat 224 Byte Zeilenpuffer. Für längere Konfigurationen einen eigenen begrenzten, fragmentierbaren Maschinenmodus mit Vollständigkeitsprüfung verwenden. Abriss oder Übergröße vor der vollständigen Validierung verwerfen. Ein Wechsel zurück ins Terminal stellt Prompt und Echo wieder her. Datenport-Befehle bleiben dem bisherigen Aufnahmeprotokoll vorbehalten.
- [ ] Das Öffnen des Datenports im Setup-Modus muss den bisherigen Autostart für die reservierte Sitzung unterdrücken. Reservierung mit Ablaufzeit und expliziter Freigabe versehen. Prüfen, dass abgebrochene Portwahl, gleichzeitig laufender Recorder und ein irrtümlich gewählter Anschluss keine neue Konfiguration oder dauerhafte Sperre auslösen.
- [ ] `python -B -m unittest discover -s tests -p test_xyz_setup_contract.py -v` und `node --test tests/test_xyz_setup_transport.mjs` erst gegen die fehlende Implementierung und dann gegen beide Adapter ausführen. Gültige Sequenzen ergeben dieselben Antworten. Fehler erzeugen keine Nebeneffekte. Vertragsbeispiele und Adapter zusammen committen.

### T2 – WLAN-Steuerkanal und Live-Vorschau

**Dateien** Neu `scripts/xyz_setup_bridge.py`, `main/setup_server.cpp`, `main/setup_server.hpp`, `tests/test_xyz_setup_bridge.py`. Einbinden über `main/main.cpp`, `main/CMakeLists.txt` und `components/wifi/wifi_station.cpp`. Den Einrichtungsstart samt Abhängigkeiten in `docs/setup.md` dokumentieren.

- [ ] Mit einem simulierten ESP zunächst Tests für falsche Kopplung, abgebrochene Anwendung, unerlaubte Browserherkunft, zu große Nachrichten, langsame Vorschau und erneutes Verbinden schreiben. Ein Statusabruf darf dabei nie eine Verbindung zum klassischen Datenport aufbauen.
- [ ] Als frühen Machbarkeitstest eine per USB vorab eingerichtete gegenseitige Geräte- und Clientauthentisierung über TLS auf einem separaten TCP-Port prüfen. Gerätezertifikat an die Geräte-ID binden. Kopplung und Widerruf lokal ermöglichen. Bei fehlgeschlagener Prüfung geschlossen bleiben. Den Test mit realem Heap-Tiefstand, größtem freien Block, Flash-Belegung und laufender Erfassung bewerten, bevor der WLAN-Weg verbindlich wird. [TLS-Empfehlungen](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html)
- [ ] Die Brücke nur an Loopback binden, lokal ausgelieferte Seite, Origin-Prüfung und sitzungsgebundene Freigabe verwenden. Nur gekoppelte Ziele und definierte Setup-Operationen zulassen. Rohdaten und Antworten längenbegrenzt und eindeutig typisiert übertragen. Steuerantworten vor Vorschauframes bedienen. Bei überlasteter Vorschau die Lücke zählen, melden und bei Bedarf die Vorschau beenden. Zugangsdaten aus Logs, Exporten und Vorschau ausschließen. [WebSocket-Prüfungen](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html)
- [ ] WLAN-Änderungen als separate bestätigte Aktion behandeln. Zuletzt erreichbare Netzkonfiguration bis zur erfolgreichen Wiederverbindung mit demselben Gerät behalten. Fehlgeschlagene Übernahme zurücknehmen, USB-Wiederherstellung testen. Bei unklarer Antwort auf `apply` zuerst Gerät und Revision erneut lesen.
- [ ] `python -B -m unittest discover -s tests -p test_xyz_setup_bridge.py -v` muss alle Negativfälle und die Parität zu T1 bestätigen. Anschließend auf dem Board Verbindungsaufbau unter Last, Status ohne Stream und expliziten Start/Stopp beider Modi prüfen. Erst mit bestandenen Ressourcen- und Zugriffstests den Adapter freigeben und committen.

### Gemeinsame Regeln für zustandsändernde Aktionen

Für die erste Vertragsversion genügen wenige klar getrennte Aktionen. Diese Beispiele sind zukünftige Nachrichten im Steuerkanal. Das Profil auf der Festplatte enthält nur die übertragbaren Parameter und die zugehörigen Metadaten.

```json
{"op":"validate","requestId":"q101","deviceId":"esp-B","baseRev":7,"changes":{"range_g":8,"monitor.pre_s":3}}
{"requestId":"q101","ok":true,"configRev":7,"effect":"nextCapture","invalidates":["baseline","healthReference"]}
{"op":"apply","requestId":"q102","deviceId":"esp-B","baseRev":7,"changes":{"range_g":8,"monitor.pre_s":3}}
{"requestId":"q102","ok":true,"configRev":8,"activeRev":7,"effect":"nextCapture"}
```

- [ ] In T1 zusätzlich `preview.reserve` und `preview.release` für USB sowie `acquisition.start/stop`, `reference.capture/approve/discard`, `rhythm.accept` und `network.stage/confirm` als getrennte, fähigkeitsabhängige Aktionen spezifizieren. Ein Messstopp bei autonomem Betrieb erfordert einen eigenen ausdrücklichen Auftrag. Eine geänderte Referenz wird an Geräte-ID, Montageversion, wirksames Profil und konkrete Lauf-ID gebunden. Ein veralteter Vorschlag kann keine neue Referenz freigeben.
- [ ] In F1–F3 auch für das Terminal eine einfache Folge zum Lesen, Vormerken, Prüfen, Übernehmen und Verwerfen vorsehen. Beispielsweise öffnet `setup begin` einen Entwurf zur aktuellen Revision, `setup set monitor.pre_s 3` ändert ihn, `setup check` prüft ihn, `setup apply` bestätigt und `setup read` zeigt das Ergebnis. Für den Dateitransfer das gleiche Profilformat über ein lokales Hilfsprogramm nutzbar machen. Einzelne bisherige Shell-Befehle als vollständige Einzeländerung behandeln. Fehlercode, Feld, Wertebereich und Wirkung reichen als Rückmeldung.
- [ ] In F4 und D1 den Konflikt zwischen Monitoring und klassischer Aufnahme eindeutig behandeln. Neue Messstarts erhöhen eine Aufnahmeepoche, auch nach Stopp und Start innerhalb desselben Boots. Ein Vorschauwechsel erhöht sie bei weiterlaufender Messung nie. Für autonome Daten nach Wiederverbindung einen versionierten Beginn mit Gerät, Boot-ID, Epoche und laufendem Index ausgeben. Klassische Clients bekommen im klassischen Modus das alte Verhalten.
- [ ] Im autonomen Modus eine begrenzte Warteschlange für Befunde und Clipteile mit separaten Zählern für Erfassungs-, Speicher- und Transportverluste vorsehen. Bei Platzmangel zuerst Vorschau und Kontrollclips verwerfen. Ein fehlender Clip bleibt am Befund erkennbar. Für das Nachliefern über einen eigenen, versionierten Gateway-Kanal eindeutige Schlüssel aus Gerät, Boot, Epoche, Datentyp und Index verwenden. D5 quittiert erst nach dauerhafter Ablage und entfernt Duplikate. Port 5001 bleibt unverändert. Ohne Quittierung oder nach Verlust flüchtiger Daten keine vollständige Zustellung zusichern.

## Firmware

### F1 – Gemeinsamen Gerätezustand für Shell und Panel definieren

**Stand 16.12.2026** `describe`, `read` und `status` sind umgesetzt, mit simuliertem Gerät und am Board geprüft, siehe [Protokoll](../../xyz-setup-protocol.md) und [Ergebnis](../../validation/xyz-setup.md). `validate` kam mit F2 dazu, `apply` und `preview.*` antworten bis F3 und F4 mit `notSupported`. `configRev` und die wirksame Revision sind bis F3 `null`, weil der Speicher noch keine Revision führt.

- [x] **Test zuerst.** In `tests/setup_service_test.cpp` zwei simulierte Builds und einen unbekannten Sensor abfragen. Shell und Panel müssen bei gleichem Zustand dieselben Werte und Grenzen liefern. Kein Lesezugriff startet die Aufnahme, verändert Lernwerte oder schreibt Flash.
- [ ] **Umsetzung.** In `main/setup_service.{hpp,cpp}` einen transportunabhängigen Dienst für `describe`, `read`, `validate`, `apply`, `preview.start`, `preview.stop` und `status` anlegen. In `main/CMakeLists.txt` einbinden. `main/shell_commands.cpp` bietet dieselben Daten in lesbarer Form an. Protokollversion, Einstellungsformat und Firmwarestand getrennt ausweisen. Stabile `deviceId` des ESP von der Sensor-Typkennung unterscheiden. Antworten über `requestId` zuordnen.
- [x] `describe` meldet pro unterstütztem Feld Schlüssel, Typ, Einheit, Grenzen oder Auswahl, Schreibrecht, Übertragbarkeit und frühesten Wirkzeitpunkt. Quellen sind `main/iis3dwb.hpp`, `main/processing.hpp`, `main/monitor.hpp` und `main/presets.cpp`. Feste FFT-Größe und Abtastraten bleiben lesbar. Bei fehlender Sensorerkennung Befund melden und sensorabhängige Aktionen sperren.
- [ ] `read` liefert einen konsistenten Stand mit `configRev` des gespeicherten Solls, wirksamer Revision, Soll- und Istwerten, Herkunft, ausstehenden Änderungen und tatsächlicher Preset-Übereinstimmung. `status` liefert Aufnahme, Vorschau, Sensorfehler, Datenverluste, Lernphase, Bandherkunft und Auslösegrund mit Messzeitpunkt. Fehlende Messwerte ausdrücklich kennzeichnen.
- [ ] **Verifikation.** In `scripts/check_setup.ps1` die neuen C++-Hosttests mit simuliertem Sensor und Speicher einbinden und nach jeder Aufgabe zusätzlich zu `scripts/check.ps1` ausführen. Antworten auf Zugangsdaten prüfen. **Danach committen** als `feat: expose versioned node capabilities and state`.

### F2 – Alle Schreibwege gleich prüfen

**Stand 16.12.2026** Umgesetzt, mit simuliertem Gerät und am Board geprüft, siehe [Ergebnis](../../validation/xyz-setup.md#f2-one-check-for-every-change). Die Regeln stehen in `main/setup_validation.cpp`, das Schreiben in `main/setup_changes.cpp`, die Textbefehle in `main/setting_commands.cpp`. `baseRev` wird bis F3 nur auf seine Form geprüft. `healthReference` erscheint in `invalidates`, sobald es eine Gesundreferenz gibt.

- [x] **Test zuerst.** In `tests/setup_validation_test.cpp` gültige Grenzwerte und jeweils den ersten ungültigen Wert über Shell, Profil und USB-Datenbefehle prüfen. Ein ungültiges Feld in einem sonst gültigen Paket lässt sämtliche Werte, Lernzustand, Revision und Flash unverändert.
- [x] **Umsetzung.** In `main/setup_validation.{hpp,cpp}` die Regeln aus `main/monitor.cpp`, `main/processing.cpp` und `main/xyz_capture.cpp` als gemeinsame Quelle für Prüfung und Beschreibung bündeln. `validate` bildet aus dem letzten Soll und `changes` einen vollständigen Kandidaten. Presets zuerst auflösen. Unbekannte, doppelte, schreibgeschützte oder falsch typisierte Felder, Überläufe vor Typumwandlung, nicht endliche Zahlen und unzulässige Kombinationen ablehnen. Feld, Fehlercode und zulässige Werte zurückgeben.
- [x] Messbereich ±2/4/8/16 g, Quantil 0,9–0,999, Vorlauf höchstens 10 s, Spektrum 0–3600 s und GSVmulti nur über USB abdecken. Geräteidentität, Zugangsdaten, Standort, Transport und gelernte Daten vom Profiltransfer ausschließen. `main/shell_commands.cpp`, `main/data_stream.cpp` und `main/presets.cpp` dürfen diese Prüfung bei Änderungen derselben Einstellungen nicht umgehen.
- [x] **Verifikation.** Alle eingebauten Presets prüfen, Fehlercodes zwischen Bedienwegen vergleichen und wiederholtes `validate` ohne Nebenwirkungen nachweisen. **Danach committen** als `feat: validate complete node settings consistently`.

### F3 – Profile atomar speichern und Wirkung nachweisen

**Stand 18.12.2026, Teil 2 (`apply` und Aktivierung).** Offline und am Board mit Firmware `412aa2e` geprüft, alle 9 Boardprüfungen bestanden ([Ergebnis](../../validation/xyz-setup.md#f3-part-2-apply-and-activation)). `apply` in `main/setup_service.cpp` und `main/setup_changes.cpp`: Pflichtfelder `deviceId` und `baseRev`, Wiederholung über `requestId` und CRC-32 des Inhalts vor dem Revisionsvergleich, `staleRevision`, `requestIdReused`, `notSaved`. Alle Prüfungen und Schreibvorgänge laufen unter einer Sperre. Die ID der letzten Übernahme steht mit ihrer Revision im Speicherplatz, die gemeldete Wirkung nur im RAM (kein neues Speicherformat). Während einer Aufnahme wartet der ganze Kandidat bis zur spätesten nötigen Grenze: Fensterende (`processing.cpp`) oder nächster Messstart (`xyz_capture.cpp`). `read.activation` zeigt das Warten und einen beim Start abgelehnten Bereich oder SPI-Takt (`sensorSetup`); `activeRev` gilt erst nach der Übernahme durch den Sensor. Abweichungen: `data.mode` und `data.output` sind für `apply` `readOnly`, sie gehören dem Datenport; die Wirkung einer wiederholten Anfrage nach einem Neustart ist die dann noch ausstehende. Vom Boardtest von Teil 1: Änderungen der alten Firmware nach der Migration gingen still verloren. Jetzt hält die Migration eine CRC-32 von `node/settings` in `node/set.leg` fest; weicht der alte Datensatz später ab, meldet `read` `stored.legacyChanged` und `store` einen Hinweis, bis zur nächsten gespeicherten Änderung. Die alten Werte werden nicht übernommen. Ohne Vermerk (Slots von `9378a7c`) vergleicht der Knoten die Werte. Ablehnungen listen alle Probleme in `problems`, `describe.presets.*.values` nennt die Werte jedes Presets (größte Antwort 5724 von 8192 Byte).

Am Board geprüft (Teil 2), alle bestanden:

- [x] 1. `setup describe`: `operations.apply` `true`, jedes Preset mit `values`. Größte Antwort messen (offline 5,7 KB).
- [x] 2. `setup read`, dann `apply` mit `baseRev` = `configRev` und `{"monitor.k":4}`: `ok`, `configRev` +1, `writes` +1. Dieselbe Zeile erneut: gleiche Antwort, `writes` unverändert. Gleiche `requestId` mit `monitor.k` 5: `requestIdReused`. Neue `requestId` mit alter `baseRev`: `staleRevision` mit aktuellem `configRev`.
- [x] 3. `apply` mit fremder `deviceId`, ohne `baseRev` und mit einem ungültigen Wert neben gültigen: `wrongDevice`, `badRequest`, `outOfRange` mit allen Problemen. `configRev`, `writes` und die Werte bleiben gleich.
- [x] 4. `apply` senden und den Knoten sofort neu starten (Reset-Taste innerhalb 1 s nach der Antwort). Danach dieselbe Anfrage: `ok` mit derselben `configRev`, kein weiterer Schreibvorgang.
- [x] 5. Während einer Vollrate-Aufnahme `apply` mit `{"monitor.k":5}`: `activeRev` `null` und `activation.waiting` `nextWindow`, nach höchstens 1 s `activeRev` = `configRev`. Danach `{"range_g":8,"monitor.k":4}`: bis zum Aufnahmeende bleiben der alte Bereich und k 5 aktiv (`activation.waiting` `nextCapture`), die nächste Aufnahme meldet in INFO ±8 g und nutzt k 4. Keine FIFO-, SPI- oder Verlustfehler.
- [x] 6. Maschinenmodus mit einem Python-Skript (`zlib.crc32`): Anfrage `apply-profile` aus den Vertragsbeispielen mit aktueller `baseRev` → `ok`. Dieselbe mit falscher Prüfsumme → `badChecksum`, nur halb gesendet und 1 s warten → `incomplete`, Strg-C mitten im Frame → `incomplete`, Länge 3000 mit 3000 Byte `status\r` → `tooLong`, kein `status`-Befehl ausgeführt. Nach jedem Fall Prompt, Echo, Rücktaste und Strg-U wie vorher.
- [x] 7. Terminal wie vorher: Zeile über 224 Zeichen meldet weiter `error command too long`, `setup frame` ohne Prüfsumme ist ein normaler Befehl.
- [x] 8. Alte Firmware: mit gespeicherten Slots `0203e07` flashen, `trigger k 4`, 5 s warten, neue Firmware flashen. `setup read` zeigt die alten Slot-Werte und `stored.legacyChanged` `true`, `store` den Hinweis. Neustart: weiterhin `true`, `writes` 0. Danach eine Änderung (`trigger k 3` o. ä.) → `false`, auch nach einem Neustart. Beim ersten Start auf einer mit `9378a7c` migrierten Platine ohne Vermerk: `true`, falls die alten Werte von den Slots abweichen.
- [x] 9. Grundzustand wiederherstellen (`preset machine`, ±2 g, Lernzeit 1 h, `output usb`, `mode monitor`, SPI 5 MHz).

**Stand 18.12.2026, Teil 1 (Speicher).** Offline mit simuliertem NVS und am Board mit Firmware `9378a7c` geprüft ([Ergebnis](../../validation/xyz-setup.md#f3-part-1-atomic-storage-of-the-settings)). Am Board nicht erreichbar sind ein Abbruch mitten im NVS-Schreiben und die Startsperre `busy … restoring`. Zwei Speicherplätze `node/set.a`/`set.b` mit Auswahlvermerk `node/set.sel` in `main/settings_slots.cpp`, Datensatz, Migration und Bandprüfung in `main/stored_settings.cpp`, beide ohne ESP-IDF-Aufrufe und vom Hosttest `tests/setup_transaction_test.cpp` direkt geprüft. Jede wirksame Änderung über Shell, Datenport oder Preset ist eine Revision und genau ein Schreibauftrag. Der `store`-Task schreibt, die Shell wartet auf das Ergebnis, der Datenport nie. Keine automatische NVS-Löschung mehr. Offen für Teil 2: `apply` mit `deviceId`, `requestId`, Inhaltsprüfsumme und `baseRev`, parallele Anfragen, verlorene Antwort, Aktivierung an der spätesten Grenze und die Unterscheidung von adaptivem Band und Gesundreferenz, sobald es eine gibt.

Am Board geprüft (Teil 1):

- [x] 1. Erster Start nach `0203e07` mit dessen gespeicherten Einstellungen: `setup read` zeigt `boot` `migrated`, `configRev` 1, `savedRev` 1, `writes` 1 und dieselben Werte wie vorher. Zweiter Neustart: `boot` `slots`, `writes` 0.
- [x] 2. Rückweg auf `0203e07`: startet mit denselben Einstellungen wie vor der Migration, `node/settings` unverändert. Danach wieder die neue Firmware: `boot` `slots`.
- [x] 3. Je eine Änderung über Shell (`trigger k 4`), Datenport (`K 4` bei offener Aufnahme) und Preset: `configRev` und `writes` steigen um genau 1, dieselbe Änderung erneut um 0. Die Shell antwortet erst nach dem Speichern mit `ok`.
- [x] 4. `mode monitor` und `output usb`/`tcp`: je eine Revision. `output tcp` nicht geprüft.
- [x] 5. Änderungen während einer Vollrate-Aufnahme über den Datenport: keine FIFO-, SPI- oder Tag-Fehler, keine verlorenen Blöcke.
- [x] 6. Neustart direkt nach einer Änderung (innerhalb 1 s) und Stromunterbrechung während einer Folge von Änderungen: danach vollständig alter oder neuer Stand, `problem` `null` oder `fallback`. Eingeschränkt: `download` startet erst 300 ms später neu, ein Abbruch mitten im Schreiben bleibt Hosttest; keine Stromunterbrechung.
- [ ] 7. Beim Booten: Öffnen des Datenports und Shell-Befehle in den ersten 1 bis 2 s starten keine Aufnahme vor der Wiederherstellung (`busy … restoring`). Am Board nicht beobachtbar: erste Antwort bei 0,52 s, die Wiederherstellung war schon fertig.
- [x] 8. Band: gelernt bei ±2 g, `range 4`, Neustart → `bandProblem` `otherRange`, neu lernen. Bereichswechsel während das Band weiterläuft → `rangeChanged`, kein weiteres Speichern des Bands.
- [x] 9. `store` und `store forget`, danach Neustart mit Standardwerten. Startzustand wiederherstellen (`preset machine`, ±2 g, Lernzeit 1 h, `output usb`, `mode monitor`, SPI 5 MHz). `store forget` nicht ausgeführt, um die gespeicherten Einstellungen zu behalten.

- [x] **Test zuerst.** In `tests/setup_transaction_test.cpp` und `tests/setup_apply_test.cpp` parallele Änderungen mit gleicher `baseRev`, verlorene Antwort, Neustart nach jedem Speicherschritt, vollen Flash und defekte Datensätze simulieren. Es gilt stets vollständig der alte oder neue Stand. Genau eine konkurrierende Änderung gewinnt.
- [x] **Umsetzung.** Schreibzugriffe in `main/setup_service.cpp` serialisieren. `apply` prüft `deviceId`, erkennt Wiederholungen anhand gespeicherter `requestId` und Inhaltsprüfsumme vor dem Vergleich `baseRev == configRev` und validiert erneut. Letzte identische Anfrage erhält dasselbe Ergebnis, abweichender Inhalt mit gleicher ID einen Konflikt. Veraltete Anfragen erfordern erneutes Lesen. Identische Sollwerte lösen keinen Schreibvorgang aus.
- [x] In `main/node_store.cpp` verzögertes Einsammeln einzelner Einstellungen durch zwei versionierte NVS-Speicherplätze mit Länge, Prüfsumme, Revision und letztem Auftrag ersetzen. Inaktiven Platz schreiben, zurücklesen, prüfen und erst dann per dauerhaftem Auswahlvermerk freigeben. Bei unklarem Schreibausgang Auswahl erneut lesen. Erfolg erst nach bestätigter Speicherung melden. `main/main.cpp` sperrt Änderungen und Messstarts bis zum Abschluss der Wiederherstellung.
- [x] Bestehende `node/settings` v1 (USB als Standard) und v2 einschließlich lokaler Einstellungen vollständig prüfen und einmalig migrieren. Unlesbare oder neuere Formate diagnostizieren, automatische Löschung der NVS-Partition verhindern. `node/band` v1 separat auf Kompatibilität prüfen. Adaptives Band und künftig freigegebene Gesundreferenz unterscheiden. Bei geänderten Sensor-, Montage-, Messbereichs- oder Merkmalsdaten veraltete Lernstände auch nach Neustart sperren. Fehlende Herkunft kennzeichnen.
- [x] Gesamten Kandidaten an der spätesten erforderlichen Grenze aktivieren, etwa beim nächsten Fenster oder Messstart. Keinen automatischen Neustart auslösen. Erst nach geprüfter Hardwareübernahme als wirksam melden. Bei Fehler Messung mit gemischten Werten verhindern und Fehler samt ausstehendem Soll über `read` ausweisen.
- [x] **Verifikation.** Nach Antwortverlust und Neustart Soll, Ist, Revisionen und Bandgültigkeit am Gerät vergleichen. Im selben Startzyklus genau einen Schreibvorgang pro wirksamer Solländerung am logischen Schreibzähler nachweisen. **Danach committen** als `feat: persist and activate node profiles atomically`. Am Board bestanden ([Teil 1](../../validation/xyz-setup.md#f3-part-1-atomic-storage-of-the-settings), [Teil 2](../../validation/xyz-setup.md#f3-part-2-apply-and-activation)).

### F4 – Vorschau und autonome Aufnahme trennen

- [x] **Test zuerst.** In `tests/preview_session_test.cpp` Verbinden, Start, Doppelstart, Fremdstopp, Abbruch, Rückstau und Wiederverbinden aus Ruhe und während autonomer Erkennung durchspielen. Ohne Vorschau fließen im Setup keine Messdaten. Eine autonome Messung behält Samplefolge, Lernstand und offenes Ereignis.
- [x] **Umsetzung.** In `main/data_stream.cpp` und `main/xyz_capture.cpp` Aufnahmebesitz und Ausgabe getrennt führen. `preview.start` prüft Modus und verfügbare Daten, startet bei Bedarf eine eigene Aufnahme oder hängt sich an eine kompatible laufende an. Unvereinbare Wünsche mit `busy` ablehnen. `preview.stop` und Verbindungsende lösen nur die eigene Vorschau und beenden ausschließlich eine allein dafür gestartete Aufnahme.
- [x] Das einzelne Kommando- und Antwortfach in `main/data_stream.cpp` durch eine begrenzte Warteschlange mit eindeutiger Antwortzuordnung ersetzen. In `main/processing.cpp` und `main/monitor.cpp` Ausgabewarteschlangen auch ohne Empfänger bedienen oder deaktivieren. Verluste zählen. Autonomen Start nach Wiederherstellung ausdrücklich aktivierbar machen.
- [x] In `main/tcp_port.cpp` Port 5001 weiter rein lesend lassen. Im bisherigen TCP-Betrieb startet der erste Client die Aufnahme, Abbruch beendet sie, Wiederverbindung beginnt mit INFO und neuen Indizes. Bestehende USB-Automatik außerhalb des Setups erhalten.
- [ ] **Verifikation.** Mit `scripts/capture_xyz.py` Altbetrieb und am Board die autonome Erkennung mit Testereignis während Netzausfall prüfen. FIFO-, SPI- und Verlustzähler vergleichen. **Danach committen** als `feat: separate preview lifetime from acquisition`.

**Stand 18.12.2026.** Offline umgesetzt und geprüft, am Board offen ([Ergebnis](../../validation/xyz-setup.md#f4-preview-and-autonomous-capture)). Den Besitz entscheidet `main/acquisition.cpp` ohne ESP-IDF-Aufrufe (`classic`, `autonomous`, `preview`); `main/data_stream.cpp` führt die Entscheidungen aus, `main/xyz_capture.cpp` blieb unverändert. `preview.start` und `preview.stop` sind unterstützt, die Antworten nennen bei `busy` und `notOwner` Besitzer und nächste erlaubte Aktion. Die Aufnahmeepoche zählt Messstarts seit dem Boot; eine Vorschau und ein beigetretenes Programm beginnen nach INFO mit einem versionierten Start (STATUS-Flags 32). Das Kommandofach ist eine Warteschlange mit vier Plätzen und Antwort per Ticket. Ohne Empfänger leert die Datenaufgabe die Ausgabewarteschlangen; Vorschauverluste und Abbrüche wegen Stillstand zählen in `status.losses`. Die autonome Erkennung startet nur mit dem Shell-Befehl `acquisition start` und wird nicht gespeichert, nach einem Neustart ist sie aus. Offen: ein gespeicherter, ausdrücklich aktivierbarer autonomer Start nach der Wiederherstellung (neues Feld, Slot-Layout 4 mit Migration) und die Board-Prüfungen der Verifikation.

**Stand 18.12.2026, nach der Board-Prüfung von `00e62e7`.** Bestanden bis auf D1 (finaler STATUS eines beigetretenen Programms ohne erste Blockzeit und Wake-ups) und D2 (INFO einer Vorschau ging unter Windows verloren). Behoben und offline geprüft ([Ergebnis](../../validation/xyz-setup.md#f4-fixes-after-the-board-check)): der finale STATUS trägt die Summen der Aufnahme, `capture_xyz.py` erkennt den Beitritt; eine Vorschau gehört nur der Verbindung, die `PREVIEW <token>` aus der Antwort von `preview.start` sendet, und ihr erster Frame wartet 350 ms nach dem Öffnen; ein abgelehnter START gibt wieder nur ein ERROR; GSVmulti zählt in der Epoche; volle Warteschlange mit eigener Meldung. Der Datenstrom liegt jetzt in `main/raw_stream.cpp` und läuft im Host-Test. Die 65 KB PSRAM sind eine zusätzliche 64-KB-Code-Seite (XIP aus PSRAM), kein Puffer. Offen: Board-Nachprüfung der Fixes; die Setup-Seite muss beim Öffnen des Datenports künftig die Claim-Zeile senden (P1).

**Stand 18.12.2026, nach der Board-Prüfung von `696fcfb`.** D1 und D2 bestanden. Neuer Befund D3: eine Full-Rate-Vorschau aus dem Leerlauf verlor einen Block und endete nach 128 RAW-Frames, weil ihr erster Frame bis 350 ms nach dem Öffnen wartete, der Ring aber nur etwa 0,31 s fasst. Behoben und offline geprüft ([Ergebnis](../../validation/xyz-setup.md#f4-board-check-of-696fcfb)): die Vorschau sendet ab der Claim-Zeile, vor ihr weiterhin nichts. Offen: Board-Nachprüfung von D3 und D2.

**2026-12-18 closeout.** D2 and D3 passed on `708fb1b` with the USB and TCP capture regressions. A joined preview saw a complete event and left the autonomous capture running. Layout 4 loads layout 3 with autostart off. Opt-in, opt-out and a power cut during learning passed on the node. A review after the board checks made an enabled start wait for an initialising sensor and log a skipped start on UART0 (host test; on the board the restart with autostart on and off passed again). An event during Wi-Fi link loss remains open. See [F4 board re-check](../../validation/xyz-setup.md#f4-board-re-check-of-708fb1b) and [saved autonomous start](../../validation/xyz-setup.md#saved-autonomous-start).

## Einrichtung

### P1 – Gerät verbinden und Vorschau gezielt starten

**2026-12-18 USB preview.** The offline setup page selects the data port and sends `PREVIEW <token>` using the reservation reply. It verifies INFO, stream start, device and boot before showing frames. It shares the parser with XYZ Live. The simulated adapter and the two profiles on the physical board passed. Browser port selection, richer plots and Wi-Fi preview remain separate checks. Port selection needs a person at the chooser: follow the [browser check](../../validation/xyz-setup.md#browser-check-open-manual). See [P1 validation](../../validation/xyz-setup.md#p1-claimed-preview-on-the-setup-page).

- [ ] **Test zuerst.** In `tests/test_xyz_setup.mjs` USB und WLAN mit simuliertem Gerät durchspielen. Verbinden liest nur `describe`, `read` und `status`. Erst „Vorschau starten“ sendet `preview.start`. „Vorschau stoppen“ sendet `preview.stop`. Eine laufende autonome Erkennung bleibt aktiv. Bei fehlender Steuerfähigkeit bleibt Start gesperrt.
- [ ] **Umsetzung.** `tools/xyz-setup.html` als zweite Offline-Seite neben `tools/xyz-live.html` bereitstellen. `scripts/build_xyz_setup.py` setzt `tools/xyz-setup.template.html` mit markierten, gemeinsam genutzten Abschnitten aus XYZ Live zusammen. Frame-Auswertung (`ingest`, `onFrame`), Datenhaltung, Status und Plots (`drawTime`, `drawMonitorTrend`, `drawSpectrum`, `drawEvent`) von transportspezifischer Bedienung trennen. Die bisherige Start-/STOP-Logik bleibt in XYZ Live. Fehlende Abschnittsmarken müssen den Bau abbrechen.
- [ ] **Bedienung.** Kopfzeile mit Transport, Zielgerät, Sensorzustand, aktivem Profil samt Version, Messbereich, Datenqualität und Lernstatus. Gewünschten und bestätigten Vorschaumodus unterscheiden. Monitoring zeigt Fensterwerte, Lernband, Auslösegrund und Ereignisclip. Fortlaufende XYZ-Kurven und Spektrum nur mit passender Datenquelle anbieten. Lücken markieren. Bei Abbruch letzte Daten als veraltet kennzeichnen. Beim Gerätewechsel Puffer leeren.
- [ ] **Verifikation.** Beide Seiten offline mit denselben Testframes vergleichen. `node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup.mjs` ausführen und reproduzierbare Seitenerzeugung prüfen.
- [ ] **Commit nach bestandener Prüfung** – zweite Ansicht und gemeinsame Messdarstellung.

### P2 – Felder aus Gerätefähigkeiten ableiten und erklären

- [ ] **Test zuerst.** In `tests/test_xyz_setup.mjs` zwei Gerätebeschreibungen mit festen und wählbaren Parametern prüfen. Nur unterstützte Schreibfelder gelangen in `changes`. Unbekannter Sensor, fehlende Werte und unbestätigte Vorschläge erzeugen keine erfundenen Standardwerte.
- [ ] **Umsetzung.** In `tools/xyz-setup.template.html` pro Feld Schlüssel, Gruppe, Bezeichnung, Hilfe und Darstellung hinterlegen. Schreibrecht, Wertebereich, Einheit, Optionen und Wirksamkeit aus dem Gerätevertrag übernehmen. Einstieg mit Profil, Messbereich, Lernstatus und Testaufnahme. Expertenansicht für Schwellen, Filter, FFT, Zeiten und Rohdatenbudget.

| Herkunft | Beispiele | Bedienung |
|---|---|---|
| Gerät | Sensortypkennung, Bus, Firmware, aktive Rate, feste FFT, Fehlerzähler | Nur anzeigen, unbekannte Angaben offenlassen |
| Testlauf | Gemessene Rate, Spitzen, Streuung, dominante Achse, geschätzter Takt | Quelle und Messzeit zeigen, Kandidaten einzeln in den Entwurf übernehmen |
| Geräteoptionen | Profil, Bereich, Modus, wählbarer Ausgabeweg, Analyseverfahren | Nur gemeldete Alternativen anbieten |
| Monteur | Anlage, Messpunkt, Orientierung, Lagerbezeichnung, Lernzeit, Schwellen | Standortdaten getrennt halten, Grenzen und Einheiten am Feld zeigen |
| Katalog oder CAN Edge | Lagerordnungen, Drehzahl, Last | Externe Herkunft ausweisen, allgemeine Überwachung ohne Lagerdaten zulassen |

- [ ] **Hilfe und Verifikation.** Info-Schaltfläche erklärt Wirkung, Einheit, Auswahl und Abhängigkeiten bei Hover oder Fokus. Klick, Touch oder Enter hält sie offen. Außenklick, Schließen und Esc schließen sie. Tastaturfokus nach Esc prüfen. Im Browser ein bereits unterstütztes Feld allein durch seine Beschreibung ergänzen und testen.
- [ ] **Commit nach bestandener Prüfung** – Feldmatrix und Bedienhilfen.

### P3 – Profil übertragen, Unterschiede prüfen und Anwendung bestätigen

- [ ] **Test zuerst.** In `tests/test_xyz_setup.mjs` einen Export von Gerät A auf B importieren. Entwurf, Zugangsdaten, IDs, Standort, gelernte Bänder und Gesundreferenz fehlen im Export. Defektes JSON, unbekannte Formatversion, falscher Sensortyp und fehlende Fähigkeiten dürfen keine unbemerkte Teilübernahme bewirken. Import löst kein `apply` aus.
- [ ] **Umsetzung.** Profilformat in `docs/xyz-setup.md` festhalten. Nur frisch ausgelesene wirksame, freigegebene Parameter samt Einheiten, Profilname, Profilversion, Formatversion, Sensortyp und erforderlichen Fähigkeiten exportieren. In `tools/xyz-setup.template.html` Import und manuelle Einrichtung zum selben Entwurf führen. Je Feld Istwert, gespeicherten Wert soweit bekannt, Entwurf, Quelle, Konflikt und nötige Zuordnung zeigen. Übernehmen, korrigieren oder verwerfen lassen. Verbindungsänderungen separat mit möglichem Verbindungsverlust prüfen.
- [ ] **Prüfung und Bestätigung.** `validate` für die Änderungen am gewählten `deviceId` mit `baseRev` aus `configRev` ausführen. Antworten per `requestId` zuordnen. Jede Änderung entwertet die Prüfung. Erst nach ausdrücklicher Bestätigung des geprüften Unterschieds `apply` senden. Anschließend `read` und `status` abgleichen. Sofort wirksam, nächstes Fenster, nächster Messstart, abgelehnt und ungeklärt getrennt anzeigen.
- [ ] **Verifikation.** Zwischen Prüfung und Bestätigung per Shell ändern, Ziel wechseln oder Antwort verlieren. Keine veraltete Bestätigung oder blinde Wiederholung zulassen. Erneut lesen und Unterschiede prüfen.
- [ ] **Commit nach bestandener Prüfung** – Profiltransfer und Bestätigungsdialog.

### P4 – Konflikte erklären und Vor-Ort-Prüfung unterstützen

- [ ] **Test zuerst.** In `tests/test_xyz_setup.mjs` Fälle aus `main/monitor.cpp`, `main/shell_commands.cpp` und `main/node_store.cpp` abdecken. Die Beispiele gelten für den heutigen Stand. Maßgeblich bleiben Zielgerät und Firmwareprüfung.

| Fall | Erwartete Reaktion |
|---|---|
| Vorlauf 11 s bei maximal 10 s oder 6 g bei 2/4/8/16 g | Fehler sperrt Anwendung, gültige Auswahl zeigen |
| Nachlauf 10 s bei maximal 5 s Ereignisdauer | Warnung, Zeitlimit beendet Clip vor zehn ruhigen Fenstern. Maximum erhöhen oder Nachlauf kürzen |
| Rhythmus aktiv | Hinweis, Rhythmus ersetzt Peak- und Kurtosis-Auslösung, RMS bleibt aktiv. Normalen Hub bestätigen |
| Bereich wechselt von 2 auf 8 g | Nächsten Messstart anzeigen, bisheriges Band auf Gültigkeit prüfen und gegebenenfalls neu lernen |

- [ ] **Umsetzung.** In `tools/xyz-setup.template.html` Meldungen am Feld und in einer verlinkten Übersicht mit Folge und Abhilfe darstellen. Warnungen erlauben gültige Änderungen. Bei Sättigung oder Datenlücken Referenzprüfung zurückstellen. Testclip mit Vorlauf, Schwellen und Auslösegrund prüfen. Beobachtungsmodus nur bei verfügbarer Vergleichsauswertung anbieten. Gesunden Lauf am Montagepunkt separat bestätigen.
- [ ] **Systematische Diagnose.** In `docs/xyz-setup.md` je Sensor, Signalpfad, Merkmal und Detektor Regeln mit Quelle, Betriebszustand, Wirksamkeitszeitpunkt, Schweregrad und Grenztests führen. Bandbreite und Fensterauflösung, Puffer und Transportspitzen, mittleres Datenvolumen, Referenzgültigkeit sowie Fehlhinweise bei Lastwechseln mit Messläufen prüfen. Unsichere Befunde kennzeichnen.
- [ ] **Fehlersuche.** Bei fehlendem Clip Schritt für Schritt Sensorstatus, FIFO-/SPI-Fehler seit Testbeginn, Lernzustand, aktive Auslöser, Ereignisflags, Puffer und Übertragung prüfen. Je Schritt Soll, Ist und nächste Prüfung zeigen. Bei langsamem Verschleiß später feste Gesundreferenz, adaptives Band und Driftverlauf trennen. Bei Lagerverdacht Achse, Resonanzband, wiederkehrende Impulse und externe Drehzahl mit ihrer Herkunft anzeigen. Bei widersprüchlichen Daten bleibt die Ursache offen.
- [ ] **Verifikation.** Normalbetrieb, Lastwechsel, Teststoß und fehlerhafte Aufnahme wiedergeben. Erwartete Warnungen, Clipvollständigkeit und Freigabestatus prüfen. Lagerverdacht separat mit unabhängig bestätigten Fehlerfällen untersuchen.
- [ ] **Commit nach bestandener Prüfung** – Diagnosemeldungen und Vor-Ort-Prüfung.

### Ergänzungen zur Feldmatrix und Diagnose

**Automatik aus dem ESP.** Die Typkennung `WHO_AM_I = 0x7B` ist beim [IIS3DWB](../../../main/iis3dwb.cpp) kein individueller Gerätenachweis. Den konfigurierten Bus, die erfolgreiche Sensorantwort und die bekannte Anschlussbelegung getrennt ausweisen. Ein physisch getauschter baugleicher Sensor kann unbemerkt bleiben. Deshalb gibt es die Aktion „Sensor oder Montage geändert“, die den bisherigen Vergleich sperrt. Bei unklarer Achslage oder fehlendem Takt bleibt das Feld offen.

**Angaben zum Lager.** Hersteller, vollständige Bezeichnung, Innen- und Außendurchmesser und innere Lagergeometrie lassen sich aus den XYZ-Daten allein nicht zuverlässig bestimmen. Der Monteur kann Bezeichnung oder bekannte Fehlerordnungen eintragen. Das Panel darf passende Katalogdaten samt Quelle vorschlagen und bestätigen lassen. Die Abmessungen allein genügen für die Zuordnung eines Schadens nicht. Externe Last und Drehzahl werden ausschließlich in CAN Edge zugeordnet. Ein lokal geschätzter Takt bleibt auch nach Bestätigung als Schätzung gekennzeichnet.

**Wartbarkeit.** Das Panel legt Einheitenformat, Gruppen, Texte, Sichtbarkeit, Vorschläge und Beispiele in einer deklarativen Beschreibung ab. Ein generisches Feld kann bereits gemeldete Fähigkeiten anzeigen. Unbekannte Typen bleiben schreibgeschützt. Für eine andere Anordnung oder zusätzliche Erklärung eines unterstützten Parameters genügt eine Änderung der Panel-Quelle. Ein neuer Buszugriff, ein neuer Parameter mit Gerätewirkung oder ein neuer Algorithmus benötigt einen Firmware-Adapter samt verbindlicher Prüfung. Den Unterschied mit einem simulierten zweiten Sensortyp testen.

- [ ] Die Regelmatrix aus P4 in `tests/fixtures/xyz_setup_rules.json` mit stabilem Regelcode, Herkunft im Code oder Messbericht, Eingaben, erwarteter Reaktion und Abhilfe abbilden. Für jedes Zahlenfeld beide Grenzen sowie knapp darunter und darüber prüfen. Alle Gerätevorgaben vollständig testen. Für größere Kombinationen alle Wertepaare abdecken und kritische Dreiergruppen gezielt ergänzen.
- [ ] Kritische Gruppen sind Lernzeit × Horizont × festes Band, Spektrumausgabe × Banddetektor × Rechenlast, Vorlauf × Folgeereignis × stockender Empfänger sowie Messbereich × Sättigung × Referenzwechsel. Nicht unterstützte Kombinationen blockieren. Bei lediglich schlechter Auflösung, ungeprüfter Empfindlichkeit oder hohem Datenvolumen warnen und die nächste geeignete Prüfung anbieten.
- [ ] Den Vorschlag zum Messbereich aus Spitzen und Sättigungsanteil eines repräsentativen Laufs ableiten. Bei abgeschnittenen Spitzen keine tatsächliche Spitzenhöhe extrapolieren. Nach Bereichswechsel erneut messen. Den Vorschlag zum Clipintervall aus Datenbudget und gewünschter Beobachtungsdauer ableiten. Bei unbekannter Drehzahl keine Mindestzahl erfasster Umdrehungen versprechen.
- [ ] In P4 einen lokalen Abnahmebericht mit Zeitpunkt, Gerät, Montage, Soll/Ist, Referenzversion, Testfällen, festgestellten Lücken und offenen Warnungen exportieren. Bericht, Profildatei und Rohclips bleiben getrennt. Das Panel kennzeichnet Ergebnisse aus Live-Betrieb, Replay und simuliertem Entwurf jeweils eindeutig.

## Fehlererkennung

Der ESP bewertet ausschließlich seinen eigenen Sensor. D1–D4 müssen bei getrennter Verbindung funktionieren. Nur CAN Edge führt externe Messreihen zeitlich zusammen. Neue Verfahren laufen zunächst im Beobachtungsmodus. Das Panel zeigt den tatsächlichen Befund des Geräts samt Begründung und Grenzen der Aussage. Die genannten Schnittstellen und neuen Dateinamen sind Vorschläge.

### D1 – Merkmale, Detektoren und Sensorprofile trennen

- [ ] **Test zuerst.** In `tests/detection_contract_test.cpp` gespeicherte XYZ-Fenster und eine simulierte langsame Temperaturreihe einspeisen. Soll für XYZ sind unveränderte Ereignisse einschließlich Achse, Grund, Grenzen, Auslöseindex und Clipbereich. Temperatur erlaubt einen Trend in °C, verweigert aber eine Vibrationshüllkurve. Lücke und Sättigung dürfen nie als gesunder Zustand erscheinen.
- [ ] **Umsetzung.** Sensorzugriff in `main/iis3dwb.cpp` und `main/xyz_capture.cpp` belassen. In `main/detection.hpp` die Übergabe von `main/processing.cpp` an `main/monitor.cpp` als `FeatureWindow` mit Zeitbereich, Kanal, Merkmal, Wert, Einheit und Qualität definieren. `main/presets.cpp` prüft Sensorfähigkeiten, Abtastrate, Nutzband und Einheiten gegen die gewählten Verfahren. Neue Quellen erhalten eigene Adapter. Detektoren verarbeiten passende Merkmale mit begrenztem Speicher.
- [ ] **Verifikation.** `tests/test_events.py`, `tests/test_band_v2.py` und den Rhythmustest mit dem neuen Vertrag ausführen. 100-ms-Peak, 1-s-Fenster, optionale Abfallerkennung und bestätigter Hubrhythmus behalten die bisherigen Abhängigkeiten aus P4. Versionierten `Finding` für Panel, Shell und Speicherung prüfen, einschließlich Gerät, Messpunkt, Aufnahmeepoche, Fensterindex, Messzeit, Profil, Referenz, Messwert, wirksamer Schwelle, Richtung, Beginn/Ende, Grund, Qualität, Aussagesicherheit und optionaler Clip-ID.
- [ ] **Commit** für Merkmalsvertrag und Regressionstests erstellen.

### D2 – Schleichende Änderungen gegen eine feste Gesundreferenz erkennen

- [x] **Test zuerst.** In `tests/test_health_reference.py` Vergleichsfolgen aus `scripts/research/stage_c.py` auf `research/stage-c-prototype` (`5d3e0c3`) sichern. Ruhe, Sprung, langsame Rampe, Rückkehr und Neustart prüfen. Soll sind dieselben Hinweisfenster und Richtungen wie im Prototyp, eine unveränderte Referenz trotz nachlaufendem Alarmband und kein Drifturteil ohne Freigabe.
- [x] **Firmware-Modul.** [Das D2-Modul](../../firmware/health-trend.md) berechnet die feste Referenz aus einem geprüften Lauf mit Median, robuster Streuung und Quantilen. Der Trend beginnt nach Freigabe und meldet Anstieg und Abfall mit EWMA, getrennten CUSUMs, Mindestdauer und Rückkehrbedingung.
- [x] **Offline-Verifikation.** Python und C++ vergleichen Hinweisfenster und Trendzustand mit Stage C. Lücken, Übersteuerung und nicht endliche Werte sperren die Fortschreibung. Freigabe, abweichende Herkunft sowie Neustart mit Referenz allein und mit gespeichertem Trendzustand sind im Hosttest geprüft.
- [x] **Commit** für das eigenständige Modul und die Regressionstests erstellen.
- [ ] **Integration.** Für zunächst einen reproduzierbaren Betriebszustand je Achse RMS, Peak und Kurtosis eines geprüften gesunden Laufs erfassen. Median, robuste Streuung und Quantile erst nach ausdrücklicher Freigabe versioniert über `main/node_store.cpp` sichern. Fensterqualität, Referenzfreigabe und Hinweise über Monitor, Shell, STATUS und NVS anbinden. Schwellen, Mindestdauer und Rückkehrbedingung konfigurierbar machen. Einen optionalen Clip bei Hinweisbeginn separat prüfen. Stage A läuft parallel.
- [ ] **Board-Verifikation.** Nach Neustart kompatible Referenz laden und Trend neu einlaufen lassen. Änderungen an Sensor, Einbau, Bereich oder Merkmalsdefinition sperren betroffene Vergleiche bis zur erneuten Freigabe. Ungültige Fenster sperren Lernen und Trendfortschreibung. Lastwechsel und unbekannte Muster als unsicher markieren. Weitere Referenzen erst zulassen, wenn Pegel, Bandverhältnisse und stabile Spitzen die Muster in unabhängigen Läufen zuverlässig trennen.

### D3 – Frequenzbänder und regelmäßige XYZ-Kontrollclips bereitstellen

- [x] **Band values, test first.** The C++ host test checks all twelve values against the fixture from `scripts/research/band_energy.py`. It covers edge bins, Hann-windowed sine spectra, broadband noise power and silence.
- [x] **Band values, firmware and capture.** Independently of the spectrum interval, the opt-in build sends 1 s Welch RMS values on X, Y and Z for 10–200, 200–1,000, 1,000–2,400 and 2,400–4,500 Hz. See the [firmware configuration and frame](../../research/band-energy-shadow.md#firmware-implementation) and `capture_xyz.py`. Stage A makes all event and learning decisions.
- [x] **Commit** the firmware band values and host decoder.
- [x] **Band values, board check.** Compare full-rate and monitoring builds with the option off and on. Record CPU time per second, core 1 load, FIFO/SPI/tag errors, ring high-water mark, free heap and largest block. Compare all twelve values and segment counts in a full-rate recording with the Python reference. Passed on 2026-12-18 with `9378a7c` ([result](../../validation/xyz-setup.md#d3a-shadow-frequency-band-values)): +50 ms/s on core 1 (spectrum share 37 %, core 1 at 18–20 %), PSRAM −24 KB, internal heap unchanged, ring peak 3, error counters 0, `shadow_band_windows` 60 of 60, all values within 6·10⁻⁸ m/s² of the reference, +110.8 B/s.
- [ ] **Umsetzung Kontrollclips.** In `main/monitor.cpp` unabhängig von Alarmen zunächst alle zehn Minuten vier Sekunden XYZ bei 10 kHz anfordern. Länge bei verlässlich geschätztem Takt und ausreichendem Budget an die erforderliche Umdrehungszahl anpassen. Ereignisclips priorisieren, verschobene oder fehlende Kontrollclips kennzeichnen.
- [ ] **Verifikation.** 40.000 XYZ-Sätze pro vollständigem Standardclip und korrekte Zeitzuordnung bei Überschneidung prüfen. Blocklaufzeiten, FIFO-Fehler, Rückstau und freien Speicher erfassen. Pro Montagepunkt und Band gesunde Streuung separat bestimmen, dann D2 auf freigegebene Bänder anwenden. Resonanzen oberhalb des Nutzbands mit kurzen nativen Aufnahmen untersuchen.
- [ ] **Commit** für Kontrollclip-Anforderungen erstellen.

### D4 – Schwache periodische Schäden lokal untersuchen

- [x] **Replay, test first.** The 0.012 m/s² ramp raises the special 2400–3200 Hz score at 23 s and 102–108 Hz envelope score at 25 s while Stage A stays quiet. At 0.005 m/s² only the known narrow carrier band responds. At 0.002 m/s² and in the control all paths stay quiet. The broader D3 band stays quiet in these trials. Tests also cover an isolated impact, a gap and a speed change.
- [x] **Module.** One-axis band-pass, rectification, anti-alias filtering and decimation with bounded storage. Reports envelope peaks, spacing, strength, harmonics and persistence. Parallel narrow envelope bands can track weak lines. See the [signal path and limits](../../firmware/envelope.md).
- [x] **Offline verification.** Python and C++ compare envelope results, startup, aliasing and ambiguous harmonics. The module labels repetition and shaft speed as estimates and preserves ambiguous evidence. The firmware build compiles the module.
- [x] **Commit** the standalone analysis and regression cases.
- [ ] **Integration and board check.** Select an axis and carrier using independent calibration clips and confirm the proposed thresholds. Feed valid capture blocks, measure CPU/stack/memory and FIFO impact, and transmit the proposed notice with clip and quality. Confirm synchronized speed and bearing orders before assigning a fault hypothesis. Establish field sensitivity on independent data.

### D5 – Lokale Befunde auf CAN Edge mit Betriebsdaten vergleichen

- [ ] **Test zuerst.** Im CAN-Edge-Repository `tests/test_esp_context.py` mit identischen Befunden und zeitversetzten, veralteten, fehlenden oder anlagenfremden Drehzahl-, Last- und Positionsdaten anlegen. Soll sind unveränderte ESP-Befunde und ausschließlich zeitlich belastbare Zuordnungen zur richtigen Anlage.
- [ ] **Umsetzung.** Den aktuellen lesenden ESP-Eingang mit dem bisherigen Entwurf (`f2f06ba` im CAN-Edge-Repo) abgleichen. Baseline-v2-Kopf und Kanäle sowie neue Merkmale, Referenzversionen und Befunde zusammenführen. In `src/can_edge/esp_context.py` Messzeit und gemeinsame Zeitbasis mit dokumentierter Toleranz verwenden. Quelle, Alter, Zeitunsicherheit und fehlenden Kontext speichern. Sekundenwerte und Langzeittrends nach Anlage, Gerät und Aufnahmeepoche getrennt halten.
- [ ] **Verifikation.** In `src/can_edge/esp_diagnosis.py` Kontroll- und Ereignisclips auf weiteren Achsen und Bändern auswerten. Mit gemessener Drehzahl und bestätigten Lagerdaten Außenring-, Innenring-, Wälzkörper- und Käfigordnungen einschließlich Harmonischer prüfen. Bei Drehzahlwechseln pro Umdrehung vergleichen. Gleiche Läufe mit und ohne Kontext gegenüberstellen. Widersprüche und unsichere Synchronisation müssen im separaten Gateway-Befund sichtbar bleiben.
- [ ] **Commit** im CAN-Edge-Repository für Kontextzuordnung und Vergleichsdiagnose erstellen.

### Welche Aussagen die Erkennung tragen soll

| Beobachtung | ESP ohne Zusatzdaten | Mehrwert von CAN Edge und Aussagegrenze |
| --- | --- | --- |
| Einzelstoß, hoher Pegel, deutlicher Abfall | Stage A meldet Achse, Grenzwert, Verlauf und ggf. Clip | Betriebsdaten können einen geplanten Stopp erklären. Ein Pegelabfall allein beweist keinen Maschinenstillstand |
| Fehlender oder zusätzlicher Hub | Optionaler Rhythmusvergleich nach Bestätigung eines stabilen Takts | Betriebsphase hilft zwischen normaler Pause und Störung zu unterscheiden |
| Schleichender Anstieg oder Rückgang | D2 meldet länger anhaltende Abweichung gegenüber dem freigegebenen Zustand | Gleiche Last- und Drehzahlbereiche vergleichen. Geänderte Montage und Prozesswechsel als Alternativen prüfen |
| Neue Geräuschanteile, periodische Impulse | D3/D4 zeigen Band, Wiederholrate, Beständigkeit und Aussagequalität | Bestätigte Lagerdaten und synchronisierte Drehzahl stützen eine Schadenshypothese. Eine eindeutige Bauteilzuordnung kann trotzdem offenbleiben |
| Unwucht, Lockerung, Getriebe oder wechselnde Last | Auffällige Schwingung kann erfasst werden. Ursachen können ähnlich aussehen | Separate mechanische Modelle und Vergleichsfälle erforderlich. Keine allgemeine Zusage für Schadensart, Restlebensdauer oder sichere Abschaltung |
| Lücke, Sensorfehler, Übersteuerung oder unbekannter Betrieb | Qualitätsmeldung mit betroffenen Zeiträumen. Unbrauchbare Daten bleiben aus der Referenz ausgeschlossen | Datenquelle, Transport und Betriebswechsel unterscheiden. Eine fehlende Bewertung zählt nie als gesunder Zeitraum |

## Abnahme und Übergabe

Alle nachfolgenden Prüfungen sind geplant. Zu jedem Ergebnis gehören Softwarestand, Gerät, Parameter, Referenz, Datensatz, erwartetes und beobachtetes Verhalten sowie ein Link auf den Messbericht. Fehler bekommen einen reproduzierbaren Testfall.

### A1 – Einrichtung auf zwei Geräten reproduzieren

- [ ] Mit Gerät A über USB beginnen. Im zugelassenen Betriebszustand ein Profil einrichten, Testlauf auswerten, Referenz freigeben, Messung neu starten und das wirksame Profil exportieren. Auf Gerät B über WLAN importieren. Vor der Bestätigung dürfen weder Revision noch aktive Einstellungen wechseln. Danach müssen die übertragbaren Werte passen. B behält Identität, Kopplung und Netz. Seine Referenz ist separat zu prüfen.
- [ ] Den Ablauf mit vertauschten Transporten sowie über die Shell wiederholen. Einen unbekannten Sensor, falschen Import, eine veraltete Revision, einen Portkonflikt, fehlerhafte WLAN-Daten, Verlust der Antwort und einen Stromausfall am Prüfgerät während der Speicherung abdecken. Nach Wiederanlauf muss ein vollständiger gültiger Stand oder eine eindeutige Wiederherstellungsdiagnose vorliegen. Eine versehentliche Freigabe mit Werkseinstellungen ist ein Abbruchkriterium.
- [ ] Beobachtungsmodus, Lernfortschritt, widerrufene Referenz, Messneustart und tatsächliche Grenzlinien mit dem Geräteprotokoll vergleichen. Mit Tastatur, Maus und Touch prüfen. Einen alten Client mit alter Aufnahme und neuer Firmware im bisherigen Betriebsmodus testen. Alte Firmware ohne Einrichtungskanal muss im neuen Panel eindeutig als inkompatibel erkennbar sein.
- [ ] Ergebnis mit Vergleich der Profile und bereinigtem Abnahmebericht in `docs/validation/xyz-setup.md` festhalten und die automatisierbaren Fälle als Regressionen committen.

### A2 – Laufzeit, Speicher, Strom und Datenverluste getrennt messen

- [ ] Auf derselben Hardware nacheinander Erfassung allein, heutige Erkennung, D2, D3, D4 und die gesamte Kombination prüfen. Jeweils dieselbe Eingabefolge und dieselben Transportbedingungen verwenden. Rechenzeit pro Block, 1-s-Fenster und Bandberechnung als Median, 99. Perzentil und Maximum erfassen. Beide Kerne, Stackreserven, internen Heap-Tiefstand, größten freien Block, PSRAM, Flash, FIFO, SPI, Tags, Ringfüllstand und Verlustzähler in `docs/validation/xyz-resources.md` protokollieren. Die Differenz zur jeweiligen Kontrollmessung ist der Mehrbedarf.
- [ ] Am Versorgungseingang mit externer Messtechnik Spannung und Strom gemeinsam erfassen. Messgrenze einschließlich Sensor und gegebenenfalls Regler angeben. WLAN aus, eingebucht ohne Stream, Monitoring, Vollrate, Kopplung und Wiederverbindung vergleichen. Mittel- und Spitzenstrom, mittlere Leistung und Wh pro Betriebsstunde aus der Messreihe berichten. Ohne Messung bleibt der Verbrauch offen.
- [ ] Als Budgetbeispiel ergeben 4 s × 10.000 XYZ-Sätze/s × 6 Byte genau 240.000 Byte pro Kontrollclip. Alle 10 min sind das 34,56 MB pro Tag ohne Header. Das Panel addiert die gemessene Grunddatenrate, Ereignisclips, Protokollaufwand und Wiederholungen getrennt. Für längere Ausfälle mit realem Rückstau testen. Ein Vollratenpuffer für 30 s bei 195 KiB/s würde bereits rund 5,7 MiB erfordern.
- [ ] Je 1 h autonomes Monitoring über USB und TCP mit regelmäßigen Statusabfragen, Ereignissen, Kontrollclips und zeitweiser Vorschau prüfen. Einen separaten Störlauf mit 30 s Verbindungsunterbrechung, erneutem TLS-Aufbau, Gateway-Neustart und einem bekannten Ereignis im Ausfall durchführen. Lokale Epochen, Indizes, Lernstand und Ereignisse vergleichen. Auch Stopp/Start im selben Boot und erneute Zustellung nach verlorener Quittung testen.
- [ ] Die Freigabe der lokalen Überwachung verlangt null unerklärte Erfassungslücken, null FIFO-, SPI- und Tag-Fehler, keine verlorenen Testbefunde innerhalb des ausgewiesenen Puffers und erkennbare Verluste darüber hinaus. Blockierte Ausgaben dürfen die Messung nicht anhalten. Im Vergleichslauf ohne künstliche Störungen je 1 h USB- und WLAN-Vollrate separat prüfen. Nur bei durchgängiger Samplefolge ohne Abbruch als lückenlos freigeben. Bei erneutem WLAN-Fehler das Panel auf die belegten Modi hinweisen und Vollrate als experimentell kennzeichnen.
- [ ] Über mindestens 26 h den Übergang der kompakten Historie nach 1 h und das Herausfallen alter Werte nach 24 h mit Referenzrechnung vergleichen. Die Grenze bei sieben Tagen in beschleunigten Fensterfolgen testen. Für ein Profil mit sieben Tagen Lernzeit zusätzlich einen realen Lauf bis zur Scharfschaltung dokumentieren, bevor dieser Einsatz als langzeitgeprüft gilt. Prüfwerkzeuge und Messergebnisse committen.

### A3 – Nutzen belegen und Freigabe festhalten

- [ ] In `scripts/research/evaluate_xyz_setup.py` und `tests/test_xyz_setup_evaluation.py` die gleichen markierten Läufe stufenweise auswerten. Vergleichsgruppen sind Stage A, zusätzlich D2, zusätzlich D3, zusätzlich D4 sowie die Kombination mit D5. Für jede Gruppe die Gründe einzelner Treffer ausgeben. Parameter nur an Kalibrierläufen wählen. Für die Schlussprüfung andere Läufe und nach Möglichkeit andere Maschinen verwenden.
- [ ] Vor Auswertung mit dem Betreiber zulässige Fehlhinweise pro gesunder Betriebsstunde, maximal verpasste bestätigte Fehler, nötigen Warnvorlauf und Mindestabdeckung pro Betriebszustand festhalten. Zusammenhängende Hinweise als eine Episode zählen und die Zuordnung zum bestätigten Fehler vorab definieren. Unbekannte oder ungültige Phasen mit Dauer separat ausweisen. Ein verpasstes Ereignis hat keinen gemessenen Vorlauf.
- [ ] Normales Anfahren, Auslaufen, Lastwechsel, Montageänderung, Stöße, langsame Drift und bestätigte Lagerschäden getrennt betrachten. Mit einem bereits auffälligen Lernlauf die Grenzen der Kalibrierung dokumentieren. Ohne belastbare Fehlerfälle oder vereinbarte Zielwerte bleiben neue Schadensklassen im Beobachtungsmodus. Eine Freigabe erfolgt pro Montage und Betriebsbereich. Bestehende Alarmregeln bleiben bis dahin erhalten.
- [ ] Vor jeder Freigabe im Firmware-Repo die folgenden Prüfungen ausführen. Die neuen Testdateien und das neue Hosttest-Skript entstehen in den Aufgaben oben. Die Gateway-Tests laufen separat im CAN-Edge-Repo.

```powershell
python -B -m unittest discover -s tests -v
node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup_transport.mjs tests/test_xyz_setup.mjs
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

- [ ] In `docs/xyz-setup.md` die Schrittfolge für Monteure, Shell-Beispiele, Profilformat, Problembehebung und Rückkehr zur vorherigen Konfiguration zusammenführen. In `docs/validation/xyz-detection.md` die Freigabematrix mit den Zuständen „geprüft“, „nur Beobachtung“, „gesperrt“ und „offen“ veröffentlichen. Pro Eintrag Beleg, Grenzen und nächsten Prüfbedarf nennen. Testergebnisse, Anleitungen und Rückfallverfahren zusammen committen.

**Abschlusskriterium.** Ein Monteur kann einen zweiten Aufbau ohne Entwicklerhilfe einrichten, seine wirksamen Einstellungen nachweisen und vor Ort erkennen, ob der Knoten zuverlässig misst, noch lernt oder eine Meldung begründet hat. Für jeden freigegebenen Detektor ist nachvollziehbar, welche Fehlerfälle er im zulässigen Betrieb erkannt oder übersehen hat und was CAN Edge zusätzlich beiträgt.
