# SchnellVPN — Google Play listing (Deutsch)

## App-Name
SchnellVPN

## Kurzbeschreibung (max. 80 Zeichen)
Schneller, sicherer Open-Source-Xray-VPN-Client mit VLESS Reality, VMess & Trojan.

## Vollständige Beschreibung
SchnellVPN ist ein kostenloser, quelloffener VPN-Client auf Basis von Xray-core. Unterstützt werden VLESS (Reality, WebSocket, gRPC, XHTTP), VMess, Trojan und Shadowsocks, direkte Konfig-Links und QR-Import.

Funktionen:
• Echte Verbindungsprüfung — „Verbunden“ erscheint erst nach einer erfolgreichen Anfrage durch den Tunnel
• Mr. Network (🧑‍💻) — die einzige Smart-Option (standardmäßig aktiv): misst alle Server und verbindet den schnellsten; bei einem Abbruch wird automatisch auf den besten Ersatzserver umgeschaltet und gemeldet
• Trader — wenn Herr Netzwerk aus ist: verbindet nur mit dem selbst gewählten Server, wechselt nie automatisch und verbindet nach einem Internetabbruch oder IP-Wechsel nur denselben Server erneut; der eingebaute Kill Switch hält das Internet blockiert, bis sich die Konfiguration wieder verbindet
• Erkennung des nationalen Netzes — zeigt Status und Hinweise; Herr Netzwerk bevorzugt bei Bedarf kompatible Konfigurationen (XHTTP/CDN, Relay/Domain-Fronting), findet zuerst einen funktionierenden Weg und wählt dann die Konfiguration
• Mehrere unabhängige Profile mit eigenen Servern
• Split Tunneling — Apps wählen, die das VPN umgehen
• Hotspot-Freigabe über einen lokalen Proxy (ohne Root)
• Auto-Verbindung beim Start und Trennen bei Bildschirmsperre
• Offline-QR-Scan (ohne Google Play Services)
• Oberfläche auf Persisch, Englisch und Deutsch, dunkles und helles Design

Datenschutz:
Kein Konto, keine E-Mail, keine Werbung, kein Analytics. Die App sammelt keine Surfhistorie, DNS-Abfragen oder Tunnel-Daten. Jede Installation sendet eine zufällige Installations-ID, Plattform, Version und Sprache an den Hinweis-Server des Projekts; ist er nicht erreichbar, funktioniert die App normal weiter. Vollständige Richtlinie: https://a-z-exe.github.io/SchnellVPN/privacy.html

SchnellVPN ist Open Source unter der MIT-Lizenz. Die Play-Version aktualisiert sich über Google Play und verkauft keine Abos innerhalb der App.

## Neuerungen (1.8.8)
• Windows-Verbindung mit XHTTP+XMUX- und Reality-Konfigurationen bei starker Filterung behoben: blockierte ausländische Prüfungen verhindern den Verbindungsaufbau nicht mehr, und „Verbunden“ erscheint erst nach echtem Datenfluss
• Robustes DNS-Bootstrap und zuverlässiger Start, zwischengespeicherte Abos/Hinweise und parallele Prüfungen für schnelleres Verbinden
• Neuinstallation des aktualisierten Builds über den Update-Hinweis möglich; alle Verbesserungen aus 1.8.7 bleiben erhalten (Schneedesign bis 31. Januar, Nationales Netz, Trader-Kill-Switch)

## Neuerungen (1.8.7)
• Neujahrsdesign mit sanftem Schneefall in der App und einem Neujahrsgruß (pausiert im Hintergrund, nahezu kein Leerlaufverbrauch)
• Die Offline-Notfallkonfiguration wurde entfernt; bei erkannter Filterung sucht die App zuerst über einen echten Verbindungstest einen funktionierenden Weg ins internationale Internet und wählt erst dann die Konfiguration
• Stärkerer Herr-Netzwerk-Start: kompatible Ausgänge (XHTTP/CDN, Reality, Domain-Fronting) werden zuerst mit geprüftem Datenfluss getestet, bevor „Verbunden“ erscheint
• Beibehalten: „Trader“ mit Kill Switch, Hinweise zum nationalen Netz, einheitliche Protokolle und nahezu null CPU/Akku im Leerlauf

## Neuerungen (1.8.6)
• „Klare Internetverbindung“ heißt jetzt „Trader“, mit Kill Switch: Fällt das Protokoll aus, bleibt das Internet blockiert, bis sich die Konfiguration wieder verbindet, damit die echte IP nie offenliegt
• Automatische Erkennung des nationalen Netzes mit Status und Hinweisen; Herr Netzwerk bevorzugt kompatible Konfigurationen (XHTTP/CDN, Relay/Domain-Fronting)
• Einheitliche Protokollansicht für Reality, XHTTP/CDN und Hysteria2; automatische Protokollauswahl nur in Herr Netzwerk
• Beibehalten: Geschwindigkeitstest, Moment-Animationen und nahezu null CPU/Akku im Leerlauf

## Neuerungen (1.8.5)
• Smart Connect vollständig in Mr. Network zusammengeführt: eine Option (standardmäßig aktiv) misst alle Server und verbindet den schnellsten; bei einem Abbruch wird automatisch auf den besten Ersatzserver umgeschaltet und gemeldet. Nutzer mit aktiver Smart Connect behalten dasselbe Verhalten
• Symbol für Mr. Network (🧑‍💻) in den Kopfzeilen von Start- und Serverseite; der Akzentring leuchtet, solange Mr. Network aktiviert ist
• Moment-Animationen: Der Verbindungsring dreht sich nur beim Verbinden und pulsiert kurz beim Trennen — ein ruhiger Bildschirm kostet ~0% CPU/Akku
• Beibehalten: Geschwindigkeitsoptimierung (direkte iranische/lokale Websites), Geschwindigkeitstest und alle Sicherheitsverbesserungen aus 1.8.4

## Neuerungen (1.8.4)
• Geschwindigkeitsoptimierung (standardmäßig aktiv): iranische Websites und lokale Netzwerke laufen direkt ohne Umweg über das VPN – Seiten laden schneller und mehr VPN-Bandbreite bleibt frei
• Neue Schaltfläche „Geschwindigkeitstest“: misst den echten Ping, wählt und empfiehlt den besten Server und zeigt die ungefähre Download-Geschwindigkeit
• Leichter und schneller: dauerhafte Hintergrund-/Ring-Animationen entfernt, die CPU/GPU im Leerlauf beschäftigten – deutlich weniger Akkuverbrauch
• Sicherheitshärtung: gespeicherte Profile/Abo-Links werden verschlüsselt (DPAPI/authentifizierte Verschlüsselung auf dem Desktop, Android-Keystore AES-GCM unter Android)
• Updates erfordern einen vertrauenswürdigen HTTPS-GitHub-Link und eine gültige SHA-256-Prüfsumme
• Android-Verschlüsselung nutzt jetzt schnelles Keystore-umhülltes AES-GCM (behebt Verzögerungen beim Aktualisieren/Pingen) und HTTP-Abo-Links funktionieren wieder
• In-App-Abo-Kauf auf dem Desktop behoben: Billing-Worker-Anfragen senden jetzt den SchnellVPN-User-Agent, sodass Tarifabruf und Rechnungserstellung nicht mehr mit HTTP 403 fehlschlagen
• Windows-In-App-Update behoben: wählt jetzt die portable App statt des NSIS-Setup-Installers
• Xray-26.12-Start behoben: Windows/Linux-Konfigs nutzen jetzt das neue flache Outbound-Format (VLESS, VMess, Trojan, Shadowsocks)
• Genauere Verbrauchsanzeige (hev-Zähler mit Xray-Statistik-Fallback)
• Echte Latenzmessung (Real Delay) für Serverauswahl und Verbindung statt TCP-Ping
• Info-Kontoeinträge (info.*) werden nie gepingt oder verbunden und bleiben nach Abo-Aktualisierung erhalten
• Neuer Windows-Installer (Setup.exe) mit Verknüpfungen und Deinstallation; schließt vor dem Update alte laufende Kopien
• In-App-Update-Installation unter Windows behoben (Helfer beendete sich still)
• Falsche ~4-ms-Latenz nach dem Verbinden behoben und sofortige Live-Neumessung

## Kategorie
Tools

## Kontakt
E-Mail: amirHosseinzarei.org@gmail.com
Website: https://a-z-exe.github.io/SchnellVPN/
Datenschutz: https://a-z-exe.github.io/SchnellVPN/privacy.html
Quellcode: https://github.com/A-z-exe/SchnellVPN
