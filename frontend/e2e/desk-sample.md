# Switch-Migration Beispiel AG

Termin mit **Beispiel AG** am *Donnerstag*. Der Hostname sw_core_01 bleibt, `sw_access_12` wird ersetzt. ~~VLAN 30 entfällt.~~

## Vorbereitung

- [x] Konfiguration von sw_core sichern
- [ ] Wartungsfenster bestätigen ⭐
- [ ] Ersatzgerät staging
  - [ ] Firmware prüfen
  - [x] Seriennummer notieren
    - Ablage im Ordner **Staging**
- [ ] Ein längerer Punkt, der über mehrere Zeilen läuft, damit der Einzug der Folgezeilen sichtbar wird: Uplink Gi1/0/1 nach sw_core umstecken, LLDP prüfen und danach die Portbeschreibung anpassen

### Ablauf

1. Alte Uplinks dokumentieren
2. Geräte tauschen
   - Rack A zuerst
   - Rack B danach
10. Abnahme

* Stern als Marker
+ Plus als Marker

```text
interface GigabitEthernet1/0/1
 description ** kein Fett ** sw_core_01
 switchport mode trunk
   - [ ] keine Aufgabe, nur Code
```

| Gerät     | Adresse      | Status    |
|-----------|--------------|-----------|
| sw_core   | 192.0.2.10   | **aktiv** |
| sw_dist_2 | 192.0.2.11   | geplant   |

> Rückfrage an den Kunden: Wer hat den Schlüssel zum Serverraum?
> Antwort folgt per Mail.

---

Siehe [Herstellerdoku](https://example.com/doku), [Task Lieferfrist](desk:3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f) oder https://example.com/direkt.

Nicht geladen und nicht klickbar:

![Fremdes Bild](https://example.com/extern.png)
[Skript](javascript:alert(1))
<img src="https://example.com/html.png" onerror="alert(1)">

Letzte Zeile mit Leerzeichen am Ende  
und ohne weiteren Inhalt.
