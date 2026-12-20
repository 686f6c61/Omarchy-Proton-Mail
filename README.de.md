# Omarchy Proton Mail

[English](README.md) | [Español](README.es.md) | [Français](README.fr.md) | **Deutsch** | [Italiano](README.it.md) | [中文](README.zh.md)

Ein Plugin für die [Omarchy](https://omarchy.org)-Shell, das die **Anzahl
ungelesener Proton-Mail-Nachrichten in der Leiste** anzeigt, bei neuer Post
eine **Desktop-Benachrichtigung** sendet und, wenn du es einschaltest, deine
**neuesten Nachrichten** in einem Panel auflistet.

Keine Browser-Erweiterung, keine Proton Mail Bridge. Funktioniert mit
kostenlosen und bezahlten Proton-Konten. Getestet unter Omarchy 4.6.

![Panel mit den neuesten Nachrichten](preview.png)

![Benachrichtigung über neue Post](docs/notification.png)

## Installation

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

Das ist alles: Das Plugin liegt vollständig in seinem eigenen Ordner
(`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`), nichts wird
anderswohin kopiert und keine andere Konfiguration wird angefasst.
Administratorrechte sind nicht nötig.

Klicke auf das Widget und wähle **Proton Mail öffnen**. Es öffnet sich als
Web-App-Fenster mit eigenem Browserprofil; du meldest dich einmal an, getrennt
von deinem Hauptbrowser.

### Abhängigkeiten

Alles außer dem Browser bringt Omarchy mit:

- Ein Chromium-basierter Browser (Brave, Chrome, Chromium, Edge, Vivaldi,
  Opera oder Helium) zum Öffnen der Web-App. Dein Standardbrowser wird
  verwendet, wenn er dazugehört.
- `python3` (nur Standardbibliothek), `jq` und `hyprctl`.

### Optional: ein Eintrag im App-Starter

Das Widget reicht aus, um Proton Mail zu öffnen. Wenn du es zusätzlich im
App-Starter (SUPER + LEERTASTE) haben möchtest, lege den Eintrag selbst an:

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

Hänge ` --messages` innerhalb des letzten Arguments in Anführungszeichen an,
wenn du die Nachrichtenliste nutzt (siehe unten).

## Bedienung

- **Links- oder Rechtsklick**: öffnet das Panel. Es zeigt den Zustand, eine
  Zeile, die Proton Mail öffnet oder in den Vordergrund holt, und die beiden
  Schalter.
- **Mittelklick**: öffnet oder fokussiert Proton Mail direkt. Ein vorhandenes
  Fenster wird fokussiert, nie dupliziert.
- **Tastatur**, bei geöffnetem Panel: Hoch/Runter zum Bewegen, Eingabe zum
  Auslösen, Escape zum Schließen.
- Ein Klick auf eine Benachrichtigung fokussiert Proton Mail ebenfalls.

![Zustände des Widgets: geschlossen, geöffnet, ungelesen, mehr als 99](docs/states.png)

| Widget                  | Bedeutung                        |
|-------------------------|----------------------------------|
| 󰇯 abgeblendet           | Proton Mail ist nicht geöffnet   |
| 󰇯 normal                | Geöffnet, nichts ungelesen       |
| 󰇮 N (hervorgehoben)     | N ungelesene Nachrichten         |
| 󰇮 99+ (hervorgehoben)   | Mehr als 99 ungelesen            |

In einer vertikalen Leiste zeigt das Widget nur das Symbol; Hervorhebung und
Tooltip tragen die Anzahl.

Das Widget folgt live der Sprache von Omarchy (Setup > Region > Language). Es
enthält English, Español, Français, Deutsch, Italiano und 简体中文; alle
anderen Sprachen fallen auf Englisch zurück. Übersetzungen sind einfache
JSON-Dateien in `i18n/`, neue sind willkommen.

## Funktionsweise

**Ungelesen-Zähler.** Proton Mail schreibt ihn in den Seitentitel —
`(3) Inbox | du@example.org | Proton Mail` —, und der Compositor meldet
Fenstertitel ohnehin an die Shell. Das Widget liest sie von dort: kein
Polling, kein Timer und kein Hilfsprozess, solange es in der Leiste sitzt.
Jedes Fenster zählt: die Web-App, ein normaler Browser-Tab mit Proton Mail
oder Protons Desktop-App, sofern ihr Titel den Zähler enthält.

**Benachrichtigungen.** Steigt der Zähler, wird eine Benachrichtigung
gesendet. Das Öffnen von Proton Mail mit bereits wartender Post wird nicht
gemeldet.

**Neueste Nachrichten (optional, standardmäßig aus).** Schalte im Panel
*Aktuelle Nachrichten anzeigen* ein, schließe Proton Mail und öffne es erneut
über das Widget. In diesem Modus startet `bin/omarchy-protonmail-broker` die
Web-App mit `--remote-debugging-pipe`: Der Browser spricht das
DevTools-Protokoll über zwei vom Broker geerbte Pipes, es gibt also **keinen
Debug-Port**, weder fest noch zufällig, mit dem sich etwas anderes verbinden
könnte. Der Broker:

- beantwortet genau eine Nur-Lese-Anfrage auf einem Unix-Socket in deinem
  Laufzeitverzeichnis (`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`,
  Modus 0600 in einem 0700-Verzeichnis, Gegenstelle per `SO_PEERCRED`
  geprüft): Absender, Betreff, Zeit und Ungelesen-Markierung der neuesten
  Zeilen, gekürzt. Keine Nachrichtentexte, keine Cookies, keine Möglichkeit,
  etwas in der Seite auszuführen;
- erhält diese Anfrage von `bin/omarchy-protonmail-recent`, das das Widget nur
  ausführt, wenn das Panel geöffnet wird oder sich der Zähler ändert;
- leitet Links, die du in einer Nachricht anklickst, an deinen Standardbrowser
  weiter, damit sie in deinem Hauptprofil aufgehen. Das geschieht nur, wenn
  der Browser selbst meldet, dass ein Klick den Link geöffnet hat, einmal pro
  Tab und höchstens fünfmal in zehn Sekunden. Tabs, die etwas anderes öffnet
  (ein Skript, eine Erweiterung), bleiben, wo sie sind, und Fenster, die
  navigieren, werden nie angefasst, die Anmeldung über einen
  Identitätsanbieter funktioniert also.

Jeder Prozess, der unter deinem Benutzer läuft, befindet sich innerhalb dieser
Grenze — so funktioniert ein Linux-Desktop —, und deshalb ist die Funktion
etwas, das du bewusst einschaltest, und nicht der Standard. Ist der Schalter
aus, läuft nichts davon: Proton Mail ist ein gewöhnliches Web-App-Fenster, und
das Plugin liest nur dessen Titel.

Der Inhalt einer Mail stammt vom Absender. Er wird auf drei Ebenen (Broker,
Client, Widget) in der Länge begrenzt und ausschließlich als reiner Text
dargestellt.

## Einstellungen

Die beiden Schalter im Panel werden beim Klick gespeichert. Alles lässt sich
auch im Terminal setzen, live:

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "Meine Post"
```

- `notify` (Standard `true`): Benachrichtigung, wenn der Zähler steigt.
- `showMessages` (Standard `false`): neueste Nachrichten auflisten, wie oben
  beschrieben.
- `recentCount` (1–20, Standard 5): wie viele Nachrichten aufgelistet werden.
- `nickname` (Standard leer): Text der Panel-Kopfzeile, wenn nichts ungelesen
  ist, anstelle von „Alles erledigt“.

## Fehlerbehebung

- **Das Panel bittet, Proton Mail zu schließen und von hier zu öffnen**: Das
  offene Fenster wurde nicht im Listenmodus gestartet. Schließe es und nutze
  das Widget.
- **Das Panel bittet um Anmeldung**: Melde dich im Proton-Mail-Fenster an;
  sein Profil hat eine eigene Sitzung.
- **Der Zähler bleibt bei null**: Er wird aus dem `(N)` am Anfang des
  Fenstertitels gelesen. Prüfe ihn mit `hyprctl clients -j | jq '.[].title'`.
- **Die Liste ist trotz Anmeldung leer**: Proton hat seine Seite geändert.
  Eröffne ein Issue; die Selektoren stehen in `bin/omarchy-protonmail-broker`.
- **Das Panel sieht nach `omarchy plugin update` unverändert aus**: Die Shell
  kann die vorherige Version eines Plugins geladen halten. Führe
  `omarchy restart shell` aus.
- **Es öffnet sich nichts**: Es wurde kein Chromium-basierter Browser
  gefunden. Installiere einen mit `omarchy install browser chromium`.

## Aktualisierung von 1.x

Version 2 hat eine neue Plugin-ID und verwendet `install.sh` nicht mehr.
Entferne zuerst die alte Kopie; deine Proton-Mail-Sitzung bleibt erhalten.

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

Installiere danach wie oben beschrieben. Die Einstellungen `language` und
`intervalSec` entfallen: Das Widget folgt der Sprache von Omarchy und pollt
nicht mehr.

## Entfernen

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

Um auch das Browserprofil von Proton Mail (deine Sitzung) und den optionalen
Starter-Eintrag zu löschen:

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## Entwicklung

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## Lizenz

[MIT](LICENSE) © 686f6c61 <github@00b.tech>. Proton Mail ist eine Marke der
Proton AG; dieses Projekt steht in keiner Verbindung zu Proton und wird nicht
von Proton unterstützt.
