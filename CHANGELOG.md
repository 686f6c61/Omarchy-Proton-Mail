# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `browser` setting (`--browser`): optionally pin Proton Mail and clicked
  `http(s)` links to `"helium"` without touching `PATH`, `XDG_*`, `BROWSER`,
  or the system default browser. Defaults to `"default"`.
- Direct forwarding to a pinned browser via `setsid -f <binary> -- <url>`,
  refusing non-`http(s)` URLs and refusing to fall back to a different browser.
- `focusOnLinkOpen` setting (`--focus-on-link-open`): in Hyprland, focus a
  matching non-`mail.proton` window of the target browser after forwarding a
  link, using `hl.dsp.focus` with a legacy `focuswindow` fallback.
- `--auto` flag on `bin/omarchy-protonmail-focus-or-launch` to read
  `showMessages`, `browser` and `focusOnLinkOpen` from `shell.json`.

## [2.0.4] - 2026-12-21

Fix for the finding of the marketplace review of 2.0.3, in the broker.

### Fixed

- **A released window takes its opener's clicks with it.** When 2.0.3 left
  an ambiguous group of windows in the web app, the clicks it had weighed
  them against stayed on record for up to ten seconds, so a window that
  came later from the same page could still be bound to one of them. Now,
  whenever a new window leaves the broker without being forwarded -
  released as unbound, never naming its URL, over the cap, rate limited or
  gone before it was decided - every window-open on record from its opener
  is retired, clicks and scripted opens alike. A later window can only be
  bound to a click the browser reports after that.

### Changed

- A link clicked again right after its first window was left in the web
  app is now forwarded; before, the stale record of the first click made
  the second one ambiguous for ten seconds.
- A click whose window has not appeared yet is retired too if another
  window of the same page is released in the meantime. That link then
  opens in the web app.

## [2.0.3] - 2026-12-20

Fix for the finding of the marketplace review of 2.0.2, in the broker.

### Fixed

- **A click is bound to the window it opened.** 2.0.2 paired a click with a
  new tab by opener alone, so with two tabs from the same page it could
  forward the clicked link and close the other tab. The browser now hands
  every new window to the broker paused, with its opener, and the broker
  intercepts its first request, which names the URL the window was opened
  for before anything is sent. A window is forwarded and closed only when
  that request is the link of exactly one window-open of its opener, that
  one was a click, and no other new window of that opener asks for the same
  link. When the pairing is not unique nothing is opened and every window
  involved is left to load in the web app.
- A forwarded link is no longer requested by the web app first: its window
  is closed while its request is still held.

### Changed

- The link compared is the one the browser reports for the click; the
  request may differ from it only the way browsers rewrite links (http
  upgraded to https, tracking parameters dropped). A link the browser
  rewrites further stays in the web app.
- The broker waits on the DevTools pipe when idle, so a new window is dealt
  with as it appears rather than at the next sweep.

## [2.0.2] - 2026-12-20

Fixes for the two findings of the marketplace review of 2.0.1. Both are in
the broker, which only runs with "List recent messages" switched on.

### Fixed

- **A browser that stops responding can no longer hold the broker.** The
  write to the DevTools pipe was a blocking call made before the deadline of
  the call began, so a browser that stopped reading could block it for good.
  The pipe is now written without blocking, under the same deadline as the
  rest of the call; a message the deadline cuts in half is completed ahead
  of the next one, so the stream stays framed.
- **Requests nobody waits for are not run, and cannot pile up.** A request
  whose client timed out used to stay in an unbounded queue and was still
  run. The queue is now bounded (a full queue answers `busy`), a request
  carries one deadline for all of its DevTools calls, and a request whose
  client gave up is cancelled and skipped. The link sweep runs between
  requests instead of only when the queue is empty, and has its own time
  budget.
- **A link is forwarded only on a click, once.** The broker used to send any
  tab on a non-Proton host to the default browser, whatever had opened it,
  and did so again on every sweep while closing the tab failed. It now
  forwards only when the browser reports the window was opened by a user
  gesture (`Page.windowOpen` with `userGesture`), from a page that is on a
  Proton host; it opens the URL that was clicked; each tab is judged once,
  so a tab that will not close is never opened twice; and launches are
  limited to five in ten seconds.

### Changed

- Tabs the broker has no click for - opened by a script, an extension or a
  restored session - are left in the web app. Before, they were moved to the
  default browser.
- The broker reads one request line from a client for at most 2 seconds
  (was 15).

## [2.0.1] - 2026-12-19

### Added

- The tests run in CI on every push and pull request
  (`.github/workflows/test.yml`).

### Changed

- The documented test command names the test files
  (`node --test tests/*.test.mjs`), since not every Node version accepts a
  directory.

## [2.0.0] - 2026-12-19

Rewrite for current Omarchy (4.5/4.6, Qt 6.12) and the plugin guidelines. The
plugin ID changes, so this is a fresh install: see "Upgrading from 1.x" in the
README.

### Changed

- **New plugin ID `io.github.686f6c61.proton-mail`.** The marketplace retired
  the old `686f6c61.proton-mail` listing and retired IDs cannot be reused.
- **Installs with `omarchy plugin add`.** The plugin is self-contained in its
  folder: helpers and assets are resolved relative to it, and `install.sh` is
  gone. Nothing is copied to `~/.local/share` any more except the browser
  profile the web app creates, and no configuration is edited on install.
- **No polling.** The unread count is read from the window titles the shell
  already receives from the compositor, replacing a `hyprctl` + `jq` process
  every 5 seconds. `omarchy-protonmail-unread` and the `intervalSec` setting
  are removed.
- **The message list is opt-in.** A new `showMessages` setting (off by
  default, with a switch in the panel) decides whether Proton Mail is opened
  through the broker. With it off the web app is a plain window with no
  DevTools channel of any kind.
- **Translations follow Omarchy's language live**, from `i18n/*.json` through
  `Commons.Translations`, with real plural forms and localized digits. The
  `language` setting is removed.
- The panel is built lazily, has keyboard navigation and shows sender and
  subject on separate lines. Its two settings are slim rows with a bare
  switch, as in the built-in panels, and "Pause notifications" becomes a
  positive "Notify about new mail".
- Opening Proton Mail with mail already waiting no longer raises a
  notification; only an increase while it is open does.
- Diagnostics from the helpers are in English.

### Fixed

- Colors resolve again on Qt 6.12: `Color` is qualified as `Commons.Color`
  (the unqualified name is shadowed by Qt's own type and evaluated to
  `undefined`).
- A page that merely mentions Proton Mail in its title, such as "Proton Mail
  review (2024)", is no longer counted as 2024 unread messages. Only titles
  that end in "Proton Mail" match, and only a count at the very start of the
  title is read.
- The web app opens when Omarchy's default browser entry is its own wrapper
  (`omarchy-browser.desktop`); the browser is now resolved the way
  `omarchy-launch-webapp` does it. A missing Chromium-based browser is
  reported instead of failing silently.
- The broker no longer closes the app's own window when a sign-in flow takes
  it to an identity provider on another host; only additional tabs are
  forwarded to the default browser.
- Forwarded links no longer leave zombie `xdg-open` processes behind.
- Every text element is drawn as plain text, including the header that shows
  the `nickname` setting.
- The widget handles a vertical bar (glyph only; the count is in the tooltip).

### Removed

- `install.sh`, `bin/omarchy-protonmail-unread`, the `language` and
  `intervalSec` settings, and the old `screenshots/` folder.

### Verified

On Omarchy 4.6.1 with Brave: the count against a signed-in mailbox, one
notification per increase, the message list against a signed-in mailbox (all
fields filled with the current Proton page), both launch modes, and the
absence of any TCP debug listener.

### Added

- `preview.png` in the repository root for the marketplace listing, and
  `docs/states.png` and `docs/notification.png` for the README.
- Tests for the count, the reply normalization (including markup-shaped
  input), the broker's host allowlist and tab sweep, the catalogs and the
  repository rules, run in CI.
- `license` in the manifest.

## [1.1.5] - 2026-08-30

Fourth marketplace review round: cross-uid path in the client and an honest
authorization boundary.

### Security

- `omarchy-protonmail-recent` no longer falls back to `/tmp` when
  `XDG_RUNTIME_DIR` is unset: it refuses to run (exit 1), mirroring the
  broker. The predictable runtime path under a world-writable directory —
  where a different local user could pre-create the directory and serve
  arbitrary JSON — is gone from both halves of the pair, not just one.
- `omarchy-protonmail-recent` now connects to the broker socket the same way
  the broker creates it: relative to a directory descriptor opened with
  `O_NOFOLLOW`, after validating ownership and `0700` mode of
  `XDG_RUNTIME_DIR` and the broker subdirectory, and the socket type and
  ownership (stat with `follow_symlinks=False`). The connect path is
  `/proc/self/fd/<dirfd>/broker.sock`, so nothing on disk is re-resolved at
  connect time.
- `omarchy-protonmail-broker`: the `/proc/<pid>/exe` + `argv[1]` peer
  checks were removed. They were not an authorization boundary — any
  same-uid process can execute the real client script and satisfy them by
  construction — and they introduced a pid-reuse window between `accept()`
  and the `/proc` reads. The boundary is now stated as what it is:
  `SO_PEERCRED` (peer uid equals the broker's euid), captured atomically at
  accept time, over a `0600` socket inside a `0700` per-user runtime
  directory. Every same-uid process is inside that boundary by
  construction (it can ptrace the broker and reach its CDP pipe fds), so no
  handshake can exclude it; the API therefore grants nothing beyond
  same-uid reach — read-only `recent`, size- and row-capped replies, and
  every dangerous capability (JavaScript execution, session cookies, full
  mailbox access) stays inside the broker process. The broker and client
  docstrings state this residual explicitly.

## [1.1.4] - 2026-08-28

Third marketplace review round: hardening of the broker's local boundary.

### Security

- Broker API is now read-only (`recent` only; the `selftest` diagnostic was
  removed) and client authorization goes beyond `SO_PEERCRED`: the peer
  process must be the Python interpreter running exactly this plugin's
  installed client script. The broker docstring states the residual same-uid
  exposure honestly (truncated metadata of the last N messages; no bodies,
  no session, no JS execution).
- The broker refuses to start without a trusted per-user `XDG_RUNTIME_DIR`
  (no `/tmp` fallback) and creates/opens its subdirectory, lock and socket
  relative to a validated directory descriptor with `O_NOFOLLOW`.
- `hyprctl clients -j` output is capped at 256 KiB on the producer side (and
  time-bounded) in both `omarchy-protonmail-unread` and
  `omarchy-protonmail-focus-or-launch`.
- `omarchy-protonmail-recent` caps broker replies at 64 KiB and normalizes
  the exact schema, record count and field lengths before QML parses them.

## [1.1.2] - 2026-08-28

Rework of the DevTools access after the second marketplace review round: a
random port is still an unauthenticated port, so the debug endpoint is gone
entirely.

### Security

- **No TCP debug port at all.** The webapp now launches with
  `--remote-debugging-pipe`: the browser speaks CDP over file descriptors
  inherited from its launcher, so no process — not even one running as the
  same user — can connect to the authenticated mailbox session.
- New `omarchy-protonmail-broker`: the sole CDP client. It launches the
  browser, serves a narrowly scoped API on a unix socket
  (`recent` truncated metadata only; per-client `SO_PEERCRED` uid check) and
  forwards external tabs to the default browser itself.
- `omarchy-protonmail-recent` is now a thin broker client with the same
  output contract; `omarchy-protonmail-linkguard` was removed (its job lives
  in the broker's sweep).
- The launcher, widget and notification now focus-or-launch through
  `omarchy-protonmail-focus-or-launch`.

### Fixed

- Window focusing on newer Hyprland versions that dispatch through
  `hl.dsp.focus(...)` (legacy `focuswindow address:` syntax is kept as a
  fallback).

## [1.1.1] - 2026-08-28

Security hardening after the Omarchy marketplace review.

### Security

- No more fixed, unauthenticated DevTools port: the webapp now launches with
  `--remote-debugging-port=0`, so Chromium picks a random ephemeral port that
  helpers discover through the `DevToolsActivePort` file inside the
  0700-permission profile directory.
- WebSocket client hardened: exact loopback hosts only, and hard caps on
  frame (1 MiB) and reassembled message (4 MiB) sizes, enforced before any
  allocation or accumulation.
- Mailbox sender/subject/time text forced to `Text.PlainText` in the dropdown
  so crafted messages can never be parsed as rich text.
- Installer no longer downloads mutable remote assets: the Proton Mail PNG
  and SVG ship vendored (and reviewed) in the repo under `assets/`.
- External-link guard now allowlists exact parsed hostnames
  (`proton.me`, `protonmail.com`, `protonvpn.com` and their subdomains)
  instead of substring matching, and helper processes run with timeouts and
  intrinsically bounded output.

## [1.1.0] - 2026-08-28

### Added

- External links clicked inside the Proton Mail webapp now open in the default
  browser (main profile, with your cookies and logins) instead of the webapp's
  dedicated profile: `omarchy-protonmail-linkguard` watches the CDP target
  list, forwards non-Proton tabs to `xdg-open` and closes them in the webapp.
  The widget spawns the guard when Proton Mail is open; a file lock keeps a
  single instance and the guard self-exits when the webapp closes.
- Proton Mail logo (SVG, downloaded by the installer) in front of the dropdown
  header text.
- "Pause notifications" switch at the bottom of the dropdown: flips the
  `notify` setting live and persists it to `shell.json`.

## [1.0.0] - 2026-08-27

First public release.

### Added

- Bar widget (top-right, always visible) with the unread Proton Mail count,
  derived from the `(N)` page title via `hyprctl clients` — works with the
  bundled webapp and with any regular browser tab showing Proton Mail. Open
  envelope icon when there is no unread mail, closed envelope + counter when
  there is (capped at `99+`).
- Dropdown panel below the bar listing the most recent messages, one per line
  (`time · sender — subject`, unread in bold), read from the inbox over the
  Chrome DevTools Protocol against a dedicated browser profile.
- Desktop notification when the unread count goes up (fixed replacement id,
  no stacked toasts). Clicking it focuses the Proton Mail window.
- Click behavior that always focuses the existing Proton Mail window — on any
  workspace — instead of opening duplicates (widget, dropdown rows and
  notification).
- "Proton Mail" webapp launcher created with `omarchy webapp install`, using
  a dedicated browser profile with a local DevTools port (`127.0.0.1:9229`).
- `install.sh` one-step installer (icon, webapp, counter scripts, shell
  plugin, bar registration with `shell.json` backup) and README uninstall
  steps.

### Configuration

All settings apply live (no shell restart) via
`omarchy bar set 686f6c61.proton-mail <key> <value>`, from the shell settings
UI, or inline in `~/.config/omarchy/shell.json`:

- `intervalSec` (2–60, default 5): unread-count poll interval.
- `recentCount` (0–20, default 5): messages listed in the dropdown; `0`
  disables the dropdown and turns the widget into a pure notifier whose click
  focuses Proton Mail.
- `notify` (default true): desktop notification when the count goes up.
- `nickname` (default empty): custom text for the dropdown header when there
  is no unread mail.
- `language` (`en`/`es`/`fr`/`de`/`it`/`zh`, default `en`): widget, dropdown
  and notification language.

### Languages

- Widget UI in **English by default**, with Español, Français, Deutsch,
  Italiano and 中文 available through the `language` setting. Translations
  live in a single dictionary in `Panel.qml`, easy to extend.
- Documentation (`README`) available in all six languages.

[2.0.4]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v2.0.4
[2.0.3]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v2.0.3
[2.0.2]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v2.0.2
[2.0.1]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v2.0.1
[2.0.0]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v2.0.0
[1.1.5]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.1.5
[1.1.4]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.1.4
[1.1.2]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.1.2
[1.1.1]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.1.1
[1.1.0]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.1.0
[1.0.0]: https://github.com/686f6c61/Omarchy-Proton-Mail/releases/tag/v1.0.0
