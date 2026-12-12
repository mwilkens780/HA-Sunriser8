# SunRiser 8 für Home Assistant

Integration für den LED-Controller **SunRiser 8** von LEDaquaristik. Sie spricht das Gerät lokal im Netz an
(MessagePack über HTTP), ohne Cloud. Gegenstück zum IP-Symcon-Modul
[IPSymcon-Sunriser8](https://github.com/mwilkens780/IPSymcon-Sunriser8).

## Installation

1. Im Marketplace (bzw. HACS) dieses Repository als benutzerdefinierte Quelle vom Typ *Integration* hinzufügen:
   `https://github.com/mwilkens780/HA-Sunriser8`
2. „SunRiser 8“ installieren und Home Assistant neu starten.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → SunRiser 8*, Adresse (z. B. `192.168.6.138`),
   Port (80) und Anzahl der genutzten Kanäle eintragen.

## Entitäten

| Entität | Typ | Inhalt |
|---|---|---|
| Kanal *n* Helligkeit | Sensor (%) | aktuelle Helligkeit je Kanal; Attribute `pwm`, `pwm_max`, `color`, `rgb_color` |
| Wassertemperatur | Sensor (°C) | erster Temperatursensor (Reihenfolge wie in der Weboberfläche), weitere als „Temperatur …“ |
| Wartung | Schalter | Wartungsmodus: alle LEDs auf den Wartungswert, bis wieder ausgeschaltet |
| Gewitter, Mond, Wolken, Regen | Schalter | Effekte des Wetterprofils, das der erste Kanal mit Profil nutzt; ohne zugewiesenes Profil nicht verfügbar |
| Kanal *n* Wetterprofil | Auswahl (Konfiguration) | Wetterprofil je Kanal |

Kanalnamen kommen aus der Weboberfläche des SunRiser; ohne Namen wird die Farbe angezeigt, z. B. „Kanal 1 (5500K)“.

## Verhalten gegenüber dem Gerät

Der Webserver des SunRiser verkraftet wenig Last. Die Integration

- fragt `GET /state` alle 30 s ab,
- liest die Konfiguration (`POST /`) nur alle 15 min und nach eigenen Änderungen,
- stellt alle Anfragen nacheinander (nie parallel),
- schreibt Konfiguration (`PUT /`, das Gerät speichert dann auf SD) nur bei echten Änderungen.

Fällt das Gerät zeitweise aus dem Netz, werden die Entitäten „nicht verfügbar“ und kommen von selbst zurück.

## API-Referenz

[LEDaquaristik/sunriser](https://github.com/LEDaquaristik/sunriser): `SUNRISER8_API_DE.md`, `SunRiser8_Config_keys.md`.
