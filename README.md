# PPC Smartmeter HAN für Home Assistant

![PPC Smartmeter HAN Icon](custom_components/ppc_smartmeter_han/brand/icon.png)

Eine lokale, inoffizielle Home-Assistant-Integration zum Auslesen des HAN-Dienstes
eines Smart-Meter-Gateways von **PPC (Power Plus Communications AG)**. Sie ist
nicht mit PPC verbunden oder von PPC unterstützt.

Die Integration ist auf die unten beschriebene Weboberfläche zugeschnitten.
Ob sie mit anderen Gerätemodellen oder Firmware-Versionen funktioniert, hängt
von deren HAN-Oberfläche und den zurückgegebenen Daten ab.

## Voraussetzungen

- Home Assistant mit Netzwerkzugriff auf den HAN-Dienst des Gateways.
- Benutzername und Passwort für den HAN-Dienst.
- Ein Gateway, das den HTTPS-Endpunkt `/cgi-bin/hanservice.cgi`, HTTP Digest
  Authentication und die unten beschriebenen Formularfelder bereitstellt.
- Die automatisierten Tests laufen derzeit mit Home Assistant 2026.12.4.

## Installation und Einrichtung

<!-- ha-marketplace:exclude-start -->
### Über Marketplace oder HACS

[![Repository in Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=maheis&repository=ppc_smartmeter_han&category=integration)

1. Über den Button das Repository in Marketplace oder HACS öffnen. Solange es
   nicht im öffentlichen Katalog enthalten ist, als benutzerdefiniertes
   Repository der Kategorie **Integration** hinzufügen.
2. **PPC Smartmeter HAN** installieren und gegebenenfalls Home Assistant neu
   starten.

### Manuell

1. Den Ordner `custom_components/ppc_smartmeter_han` aus diesem Repository nach
   `config/custom_components/ppc_smartmeter_han` kopieren. Der Ordner `brand`
   enthält das Integrations-Icon.
2. Home Assistant neu starten.
<!-- ha-marketplace:exclude-end -->

### Einrichtung

[![PPC Smartmeter HAN in Home Assistant einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ppc_smartmeter_han)

1. Nach der Installation den Button verwenden oder unter **Einstellungen →
   Geräte & Dienste → Integration hinzufügen** nach **PPC Smartmeter HAN**
   suchen.
2. Die IP-Adresse oder den Hostnamen ohne `https://`, den Benutzernamen und das
   Passwort eingeben. Als Host ist `192.168.1.200` vorbelegt und kann geändert
   werden.
3. Bei Bedarf die TLS-Zertifikatsprüfung aktivieren und die Einrichtung
   abschließen.

Das Abfrageintervall beträgt standardmäßig **5 Minuten**, auch für bereits
eingerichtete Gateways. Es lässt sich unter **Einstellungen → Geräte & Dienste →
PPC Smartmeter HAN → Konfigurieren** auf 1 bis 1440 Minuten ändern. Nach einer
Änderung wird die Integration neu geladen und sofort abgefragt.

Lokale Icons für benutzerdefinierte Integrationen werden ab Home Assistant
2026.3 unterstützt. Nach einer Änderung des Icons kann ein Neuladen des Browsers
wegen des Caches nötig sein.

### Sicherheit

Die Verbindung verwendet HTTPS und HTTP Digest Authentication. Die
Zertifikatsprüfung ist **standardmäßig ausgeschaltet**. Dadurch wird die
Identität des Gateways nicht überprüft; dies erleichtert zwar die Verbindung
mit selbstsignierten Zertifikaten, schützt aber nicht zuverlässig vor einem
Angreifer, der sich als Gateway ausgibt. Nach Möglichkeit ein vertrauenswürdiges
Zertifikat verwenden und die Prüfung aktivieren. Zugangsdaten und Tokens nicht
in Logs oder Screenshots veröffentlichen.

Wenn das Gateway eine Abfrage mit HTTP 401 ablehnt, stoppt die regelmäßige
Abfrage und Home Assistant fordert zur erneuten Eingabe des Passworts auf.
Nach erfolgreicher Anmeldung wird die bestehende Integration neu geladen;
Zähler und Einstellungen bleiben erhalten.

## Was die Integration macht

Bei der Einrichtung prüft sie zunächst mit einer HTTPS-GET-Anfrage, ob der
HAN-Dienst erreichbar ist und keinen HTTP-Fehler zurückgibt. Die eigentlichen
Messdaten werden anschließend bei der ersten Aktualisierung und danach im
konfigurierten Intervall gelesen:

1. Die Integration ruft den HAN-Dienst ab und liest ein Formular-Token aus der
   HTML-Antwort.
2. Sie sendet das Token mit `action=meterform` und liest die erste Zähler-ID aus
   dem Auswahlfeld.
3. Mit `action=showMeterProfile` ruft sie das Profil dieses Zählers ab.
4. Sie liest den ersten passenden Wert und Zeitstempel sowie, falls vorhanden,
   Status und OBIS-Kennung aus dem HTML. Der Wert wird als Zahl interpretiert.

Die Anfragen eines Abrufs verwenden dieselbe Sitzung für Cookies und haben
jeweils ein Timeout von 30 Sekunden. HTTP-, Verbindungs- und Auslesefehler
werden protokolliert.

## Sensor und Einschränkungen

Die Integration erstellt einen Sensor **Zählerstand** mit der Einheit `kWh`,
der Geräteklasse `energy` und der Zustandsklasse `total_increasing`. Er hat
die Attribute `meter_timestamp`, `meter_id`, `status` und `obis`; die letzten
beiden können leer sein.

Die Integration wählt derzeit weder einen Zähler noch eine OBIS-Kennung gezielt
aus. Sie verwendet die erste Zähleroption und das erste HTML-Element mit der
jeweiligen ID und nimmt an, dass der gelesene Wert ein fortlaufender
Energiezähler in kWh ist. Vor der Verwendung, insbesondere im Energie-Dashboard,
Wert, Einheit und OBIS-Kennung mit der Gateway-Oberfläche vergleichen.
Änderungen an deren HTML-Struktur oder Zahlenformat können das Auslesen
verhindern oder zu einem falschen Wert führen.

## Fehlersuche

- Ist das Gateway von Home Assistant aus erreichbar? Host, Zugangsdaten und
  Einstellung der Zertifikatsprüfung kontrollieren.
- Bei einem Fehler während der Einrichtung das vollständige
  Home-Assistant-Core-Protokoll zum Zeitpunkt des Fehlers prüfen. Neben
  `ppc_smartmeter_han` können auch Einträge unter `aiohttp.server` relevant sein.
- Falls die Einrichtung gelingt, aber der Sensor keine Daten liefert, im
  Protokoll nach `HAN poll failed` suchen. Fehlende Token, Zähler-IDs oder
  HTML-Elemente können auf eine abweichende Oberfläche hinweisen.

## Entwicklung und Tests

Die Tests benötigen Python 3.14 und können in einer virtuellen Umgebung mit
`python -m pip install -r requirements_test.txt` und `python -m pytest` gestartet
werden. Sie verwenden ein simuliertes Gateway.

GitHub Actions führen außerdem Marketplace- und hassfest-Validierungen aus.

## Lizenz

Der Quellcode steht unter der [MIT-Lizenz](LICENSE).
