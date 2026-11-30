# Änderungen

Neue Einträge oben. Die Überschrift `## <Version>` muss zu `version` in
`custom_components/hmrest/manifest.json` passen – der Abschnitt wird beim Release automatisch als Beschreibung übernommen.

## 1.3.3
- Thermostate nutzen ab Home Assistant 2026.11 die neuen Eigenschaften `native_current_temperature`,
  `native_target_temperature` und `native_temperature_unit`. Die Warnung „provides the deprecated …“ im Log
  verschwindet; ältere HA-Versionen nutzen weiter die bisherigen Namen.

## 1.3.2
- Einheiten aus der CCU werden bereinigt: Manche Geräte liefern HTML-Entities wie `&#176;C` statt `°C`.
  Diese Temperatursensoren bekommen jetzt die richtige Einheit und Geräteklasse; die Warnung
  „is using native unit of measurement '&#176;C' which is not a valid unit“ verschwindet.

## 1.3.1
- CCU-Sicherung: Zielordner frei wählbar – in den Optionen (`Ordner für CCU-Sicherungen`) oder je Aufruf
  über `folder` in `hmrest.create_ccu_backup`, z. B. `backup/CCU`. Angabe relativ zu `/config`
  (auch `/config/backup/CCU`), der Ordner muss innerhalb von `/config` liegen.

## 1.3.0
*CCU-Sicherung benötigt HM-REST ≥ 1.8.0 (RaspberryMatic/OpenCCU), alles andere läuft weiter mit ≥ 1.6.0.*
- **CCU-Sicherung aus Home Assistant:** Button „CCU-Sicherung erstellen“, Sensor „Letzte CCU-Sicherung“ und
  Aktion `hmrest.create_ccu_backup` (Gerät „CCU“). Die `.sbk`-Dateien landen unter `/config/ccu_backups/<ccu>/`
  und sind damit Teil der HA-Sicherung; ältere werden nach der eingestellten Anzahl gelöscht (Standard 7).
- Event `hmrest_ccu_backup` nach jeder Sicherung (Erfolg oder Fehler), z. B. für Telegram-Meldungen.
- Enthält auch die Änderung aus 1.2.1: Text-Systemvariablen mit mehr als 255 Zeichen stehen vollständig im
  Attribut `volltext` (Zustand bleibt gekürzt, `gekuerzt: true`).

## 1.2.0
*Benötigt HM-REST ≥ 1.6.0.*
- Aktionen `hmrest.set_week_program` und `hmrest.get_week_program` für Wochenprogramme von Heizungsthermostaten.
- Ein einzelner Wert, an dem eine Entität scheitert, bricht den Event-Stream nicht mehr ab
  (Ursache der Meldung „Event-Stream unterbrochen: could not convert string to float").

## 1.1.0
- Systemvariablen der CCU als Schalter, Zahlen-, Auswahl- und Textfelder (Abfrage alle 30 s, einstellbar).

## 1.0.0
- Erste Version: alle Geräte per REST, Live-Werte per Server-Sent Events, Entity-IDs mit `homematic_`.
