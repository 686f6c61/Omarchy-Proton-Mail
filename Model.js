.pragma library

// Pure helpers for the Proton Mail widget. No QML types, so the same file is
// exercised by tests/model.test.mjs under Node.

var MAX_MESSAGES = 20
var FIELD_LIMITS = { sender: 80, subject: 160, time: 40 }

function text(value) {
  return value === undefined || value === null ? "" : String(value)
}

// A window that belongs to Proton Mail by its application id: the web app
// (class "brave-mail.proton.me__-Default" and the like) or Proton's own
// desktop client.
function isMailApp(appId) {
  var id = text(appId).toLowerCase()
  return id.indexOf("mail.proton") !== -1 || id === "proton mail" || id === "proton-mail"
}

// A regular browser tab showing Proton Mail. Proton titles its pages
// "(3) Inbox | user@example.org | Proton Mail", and browsers append their own
// name. "Proton Mail" has to be the last segment of the page title: a page
// that merely mentions it ("Proton Mail review (2024) - Brave") is not mail.
function isMailTitle(title) {
  return /(?:^|\| )Proton Mail(?: [-–—] [^|]{1,40})?$/.test(text(title))
}

// The unread count Proton puts at the very start of the title. Anchored, so
// parentheses further in (a subject, a year) are never read as a count.
function unreadFromTitle(title) {
  var match = /^\((\d{1,5})\+?\)\s/.exec(text(title))
  return match ? parseInt(match[1], 10) : 0
}

// windows: [{ appId, title }]. Several Proton Mail windows may be open; the
// highest count wins.
function scan(windows) {
  var state = { open: false, unread: 0 }
  var list = Array.isArray(windows) ? windows : []
  for (var i = 0; i < list.length; i++) {
    var win = list[i] || {}
    if (!isMailApp(win.appId) && !isMailTitle(win.title)) continue
    state.open = true
    state.unread = Math.max(state.unread, unreadFromTitle(win.title))
  }
  return state
}

function clip(value, limit) {
  return text(value).replace(/\s+/g, " ").trim().slice(0, limit)
}

// The reply of bin/omarchy-protonmail-recent, reduced to the exact shape the
// panel draws. Mailbox content is written by whoever sends the mail, so every
// field is coerced, flattened to one line and length-capped here as well.
function parseRecent(raw, limit) {
  var empty = { open: false, loggedIn: false, messages: [] }
  var parsed
  try {
    parsed = JSON.parse(text(raw))
  } catch (e) {
    return empty
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return empty
  var cap = Math.max(0, Math.min(MAX_MESSAGES, parseInt(limit, 10) || 0))
  var rows = Array.isArray(parsed.messages) ? parsed.messages : []
  var messages = []
  for (var i = 0; i < rows.length && messages.length < cap; i++) {
    var row = rows[i]
    if (!row || typeof row !== "object") continue
    messages.push({
      sender: clip(row.sender, FIELD_LIMITS.sender),
      subject: clip(row.subject, FIELD_LIMITS.subject),
      time: clip(row.time, FIELD_LIMITS.time),
      unread: row.unread === true
    })
  }
  return { open: parsed.open === true, loggedIn: parsed.loggedIn === true, messages: messages }
}

// shell.json may hold a setting as a string ("false"), so plain coercion
// would read it as enabled.
function settingBool(value, fallback) {
  if (value === true || value === "true" || value === 1 || value === "1") return true
  if (value === false || value === "false" || value === 0 || value === "0") return false
  return fallback === true
}

function settingInt(value, fallback, min, max) {
  var n = parseInt(value, 10)
  if (isNaN(n)) n = fallback
  return Math.max(min, Math.min(max, n))
}

function settingBrowser(value) {
  var b = text(value).trim().toLowerCase()
  return b === "helium" ? "helium" : "default"
}

// A file:// URL from Qt.resolvedUrl() as a plain filesystem path.
function localPath(url) {
  var path = text(url).replace(/^file:\/\//, "")
  try {
    return decodeURIComponent(path)
  } catch (e) {
    return path
  }
}
