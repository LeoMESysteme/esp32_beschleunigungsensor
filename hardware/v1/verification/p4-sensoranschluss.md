# Gemeinsamer Sensoranschluss P4

Der Binder M8 ist im Gehäuse der Anschluss für den IIS3DWB oder eine analoge DMS-Vollbrücke. P4 bleibt an der geprüften Einbauposition. P1 dient der Drehzahlmessung, P2 der Batterie und P4 dem Sensor.

| M8 / P4 | Binder-Litze | IIS3DWB | DMS |
| --- | --- | --- | --- |
| 1 | braun | MOSI | +Ud |
| 2 | weiß | CS | −Ud |
| 3 | blau | SCK | frei |
| 4 | schwarz | GND | −Us |
| 5 | grau | MISO | frei |
| 6 | rosa | 3,3 V | +Us |

Die Bestückung legt den Modus fest. Die [Stückliste](../carrier/bom.csv) enthält die Spalten `Assembly` für SPI und `DMS assembly` für DMS. R36 und R40 dürfen nie zusammen bestückt werden. Für die DMS-Variante U8, D2, C8/C9 und R14/R15/R29/R30/R31/R36 weglassen. Dafür U12/U13, R12/R13, R40–R42, R44–R46 und C21–C26 bestücken. U12 arbeitet auf Kanal 1 mit Verstärkung 128 und 10 Messwerten pro Sekunde. R44 greift die Brückenspeisung auf SENSOR_6 ab, R45 liegt auf der gemeinsamen Massefläche. Es gibt keine getrennte Kelvin-Rückleitung bis zur Brücke. Spannungsabfall auf Kabel und Leiterplatte, Nullpunkt und nutzbaren Messbereich mit der vorgesehenen Brücke prüfen. ESD-Schutz und Störeinfluss für die DMS-Bestückung am Prototyp prüfen.

Bei SPI sind R15, R29 und R30 mit 82 Ω vorgesehen. R14 ist eine 0-Ω-Brücke. Der 33-Ω-Serienwiderstand für MISO gehört an den Ausgang des externen Sensors. Mit 1 MHz beginnen und 5 MHz am realen Kabel bei aktivem SD-Speicher prüfen.

Der [Prüfbericht](README.md) beschreibt den Prüfstand der Trägerplatine. Die Einbauprüfung nutzt vereinfachte Modelle für Steckverbinder und Kabel. Die Freigabe der 2,22-mm-Wand für die Binder-Buchse sowie die Montageprobe mit den realen Litzen bleiben offen.

## Mechanik mit quer gedrehtem P4

P4 sitzt mit 90° Drehung quer zur M8-Achse. Die Litzen fächern zwischen Buchse und Stecker auf. Die Litzenfarben und die Zuordnung M8 zu P4 bleiben kontaktgleich. Die PicoBlade-Hülsen benötigen passende vorkonfektionierte Litzen und versetzte, isolierte Verbindungen zum Binder-Kabelsatz.

Die beiden mittleren Positionen der Bearbeitungsskizze sind für P2 und P1 vorgesehen. Die Werte beziehen sich auf das Koordinatensystem der Layout-Studie. Die neue linke Platinenkante liegt bei x = 7,00 mm. Die Höhe z beginnt an der Auflage der Leiterplatte. Die Modellseite ist die Längswand y = 0. Die Wandseite ist vor der Bearbeitung auf der Zeichnung zu bestätigen.

| Durchführung | Lage x | Höhe z | Bohrung |
| --- | ---: | ---: | ---: |
| P2 Akku | 21,40 mm | 6,20 mm | Ø 4,90 mm |
| P1 Drehzahl | 33,10 mm | 6,20 mm | Ø 4,90 mm |

Von der neuen linken Platinenkante aus beträgt der Abstand zur P2-Bohrung 14,40 mm und zur P1-Bohrung 26,10 mm. Die Bohrungsmitten liegen 11,70 mm auseinander. Dargestellt sind Kabeldurchführungen mit einer angenommenen Kabelmantelgröße Ø 3 mm. Die Durchführungen bekommen zur Kabelgröße passende Tüllen und eine Zugentlastung. Das verwendete Gehäusemodell ist eine Einbauvorschau. Die Bearbeitungsskizze und die realen Kabel bleiben maßgeblich für die Fertigung.

Die beiden freien Ecken der Trägerplatine am USB-Ende sind mit R1,5 abgerundet. Die Säulenausschnitte sind Teil der Montagegeometrie. Siehe [Einbauprüfung](../fit.md).
