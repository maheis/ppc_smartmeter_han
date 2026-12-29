# Smartmeter HAN für Home Assistant

![Smartmeter HAN Icon](https://raw.githubusercontent.com/maheis/smartmeter_han/main/brand/icon.png)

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

## Installation und Einrichtung

[![Smartmeter HAN in Home Assistant einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=maheis&repository=smartmeter_han&category=integration)

Der Button startet die Einrichtung in Home Assistant.

## Installation über HACS

1. HACS öffnen und auf **Integrationen** gehen.
2. Nach **Smartmeter HAN** suchen und installieren.
3. Home Assistant neu starten.

## Manuelle Installation und Einrichtung

1. Den gesamten Ordner `smartmeter_han` nach
   `config/custom_components/smartmeter_han` kopieren. Der Ordner `brand`
   enthält das Integrations-Icon.
2. Home Assistant neu starten.
3. Den Button unten verwenden oder unter **Einstellungen → Geräte & Dienste →
   Integration hinzufügen** nach **Smartmeter HAN** suchen.
4. Die IP-Adresse oder den Hostnamen ohne `https://`, den Benutzernamen und das
   Passwort eingeben. Als Host ist `192.168.1.200` vorbelegt und kann geändert
   werden.
5. Bei Bedarf die SSL-Zertifikatsprüfung aktivieren und die Einrichtung
   abschließen.



### Sicherheit

Die Verbindung verwendet HTTPS und HTTP Digest Authentication. Die
Zertifikatsprüfung ist **standardmäßig ausgeschaltet**. Dadurch wird die
Identität des Gateways nicht überprüft; dies erleichtert zwar die Verbindung
mit selbstsignierten Zertifikaten, schützt aber nicht zuverlässig vor einem
Angreifer, der sich als Gateway ausgibt. Nach Möglichkeit ein vertrauenswürdiges
Zertifikat verwenden und die Prüfung aktivieren. Zugangsdaten und Tokens nicht
in Logs oder Screenshots veröffentlichen.

## Was die Integration macht

Bei der Einrichtung prüft sie zunächst mit einer HTTPS-GET-Anfrage, ob der
HAN-Dienst erreichbar ist und keinen HTTP-Fehler zurückgibt. Die eigentlichen
Messdaten werden anschließend bei der ersten Aktualisierung und danach alle
15 Minuten gelesen:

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
  `smartmeter_han` können auch Einträge unter `aiohttp.server` relevant sein.
- Falls die Einrichtung gelingt, aber der Sensor keine Daten liefert, im
  Protokoll nach `HAN poll failed` suchen. Fehlende Token, Zähler-IDs oder
  HTML-Elemente können auf eine abweichende Oberfläche hinweisen.
