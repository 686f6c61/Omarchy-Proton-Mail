# Omarchy Proton Mail

**English** | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Italiano](README.it.md) | [中文](README.zh.md)

An [Omarchy](https://omarchy.org) shell plugin that shows your **unread Proton
Mail count in the bar**, raises a **desktop notification** when new mail
arrives and, if you turn it on, lists your **most recent messages** in a panel.

No browser extension, no Proton Mail Bridge. Works with free and paid Proton
accounts. Tested on Omarchy 4.6.

![Panel with recent messages](preview.png)

![New-mail notification](docs/notification.png)

## Install

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

That is all: the plugin is self-contained in its own folder
(`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`), nothing is
copied elsewhere and no other configuration is touched. No administrator
rights are needed.

Click the widget and choose **Open Proton Mail**. It opens as a web app
window with its own browser profile, so you sign in once, separately from
your main browser.

### Dependencies

Everything except the browser ships with Omarchy:

- A Chromium-based browser (Brave, Chrome, Chromium, Edge, Vivaldi, Opera or
  Helium) to open the web app. Your default browser is used when it is one of
  these.
- `python3` (standard library only), `jq` and `hyprctl`.

### Optional: an app launcher entry

The widget is enough to open Proton Mail. If you also want it in the app
launcher (SUPER + SPACE), create the entry yourself:

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

Append ` --messages` inside the last quoted argument if you use the message
list (see below).

## Usage

- **Left or right click**: open the panel. It shows the state, a row that
  opens or focuses Proton Mail, and the two switches.
- **Middle click**: open or focus Proton Mail directly. An existing window is
  focused, never duplicated.
- **Keyboard**, with the panel open: Up/Down to move, Enter to activate,
  Escape to close.
- Clicking a notification focuses Proton Mail too.

![Widget states: not open, open, unread, more than 99](docs/states.png)

| Widget               | Meaning                          |
|----------------------|----------------------------------|
| 󰇯 dimmed             | Proton Mail is not open          |
| 󰇯 normal             | Open, nothing unread             |
| 󰇮 N (highlighted)    | N unread messages                |
| 󰇮 99+ (highlighted)  | More than 99 unread              |

On a vertical bar the widget shows the glyph alone; the highlight and the
tooltip carry the count.

The widget follows Omarchy's language (Setup > Region > Language) live. It
ships English, Español, Français, Deutsch, Italiano and 简体中文; every other
language falls back to English. Translations are plain JSON files in `i18n/`,
and new ones are welcome.

## How it works

**Unread count.** Proton Mail puts it in the page title —
`(3) Inbox | you@example.org | Proton Mail` — and the compositor already
reports window titles to the shell. The widget reads them from there: there is
no polling, no timer and no helper process while it sits in the bar. Any
window counts: the web app, a regular browser tab showing Proton Mail, or
Proton's desktop app if its title carries the count.

**Notifications.** When the count goes up, one notification is sent. Opening
Proton Mail with mail already waiting is not announced.

**Recent messages (optional, off by default).** Switch on *List recent
messages* in the panel, then close Proton Mail and open it again from the
widget. In this mode the web app is started by `bin/omarchy-protonmail-broker`
with `--remote-debugging-pipe`: the browser speaks the DevTools protocol over
two pipes inherited from the broker, so **there is no debug port**, fixed or
random, for anything else to connect to. The broker:

- serves one read-only request on a unix socket in your runtime directory
  (`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`, mode 0600 in a 0700
  directory, peers checked with `SO_PEERCRED`): sender, subject, time and
  unread flag of the latest rows, truncated. No message bodies, no cookies, no
  way to run anything in the page;
- is asked for those rows by `bin/omarchy-protonmail-recent`, which the
  widget runs only when the panel opens or the count changes;
- forwards links you click in a message to your default browser, so they open
  in your main profile. It does this only when the browser itself reports
  that a click opened the link, once per tab and at most five times in ten
  seconds. Tabs opened by anything else - a script, an extension - are left
  where they are, and windows that navigate are never touched, so signing in
  through an identity provider works.

Every process running as your user is inside this boundary — that is how a
Linux desktop works — which is why the feature is something you opt into
rather than the default. With the switch off, none of this runs: Proton Mail
is a plain web app window and the plugin only reads its title.

Mail content is written by whoever sends it. It is length-capped at three
layers (broker, client, widget) and only ever drawn as plain text.

## Settings

The two switches in the panel are saved as you click them. Everything can
also be set from the terminal, live:

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "My mail"
omarchy bar set io.github.686f6c61.proton-mail browser helium
omarchy bar set io.github.686f6c61.proton-mail focusOnLinkOpen true
```

- `notify` (default `true`): desktop notification when the count goes up.
- `showMessages` (default `false`): list recent messages, as described above.
- `recentCount` (1–20, default 5): how many messages to list.
- `nickname` (default empty): text for the panel header when nothing is
  unread, instead of "All caught up".
- `browser` (`"default"` or `"helium"`, default `"default"`): pin Proton Mail
  and clicked links to Helium without changing your system default browser.
- `focusOnLinkOpen` (default `false`): in Hyprland, focus the browser window
  (never Proton Mail itself) after a clicked link opens.

Running `bin/omarchy-protonmail-focus-or-launch --auto` reads `showMessages`,
`browser` and `focusOnLinkOpen` from `shell.json`, or you can pass
`--browser helium --focus-on-link-open` directly.

## Troubleshooting

- **The panel says to close Proton Mail and open it from here**: the open
  window was not started in message-list mode. Close it and use the widget.
- **The panel asks you to sign in**: sign in inside the Proton Mail window;
  its profile has its own session.
- **Count stays at zero**: the count is read from the `(N)` at the start of
  the window title. Check the title with `hyprctl clients -j | jq '.[].title'`.
- **The list is empty while signed in**: Proton changed its page. Open an
  issue; the selectors live in `bin/omarchy-protonmail-broker`.
- **The panel looks unchanged after `omarchy plugin update`**: the shell can
  keep the previous version of a plugin loaded. Run `omarchy restart shell`.
- **Nothing opens**: no Chromium-based browser was found. Install one with
  `omarchy install browser chromium`.

## Upgrading from 1.x

Version 2 has a new plugin ID and no longer uses `install.sh`. Remove the old
copy first; your Proton Mail session is kept.

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

Then install as above. The `language` and `intervalSec` settings are gone:
the widget follows Omarchy's language and no longer polls.

## Remove

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

To also delete the Proton Mail browser profile (your session) and the
optional launcher entry:

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## Development

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## License

[MIT](LICENSE) © 686f6c61 <github@00b.tech>. Proton Mail is a trademark of Proton AG; this
project is not affiliated with or endorsed by Proton.
