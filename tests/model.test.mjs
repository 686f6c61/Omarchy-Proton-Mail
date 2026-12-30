// Run with: node --test tests/*.test.mjs
import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync, readdirSync, existsSync } from "node:fs"
import vm from "node:vm"

const root = new URL("..", import.meta.url)
const read = (name) => readFileSync(new URL(name, root), "utf8")

// Model.js is a QML library; without its pragma line it is plain JavaScript.
const sandbox = {}
vm.runInNewContext(read("Model.js").replace(/^\.pragma.*$/m, ""), sandbox)
const Model = sandbox

const win = (appId, title) => ({ appId, title })
const plain = (value) => JSON.parse(JSON.stringify(value))

test("counts unread mail from the web app window", () => {
  const state = Model.scan([win("brave-mail.proton.me__-Default", "(3) Inbox | me@example.org | Proton Mail")])
  assert.deepEqual(plain(state), { open: true, unread: 3 })
})

test("an open inbox with nothing unread is open with zero", () => {
  const state = Model.scan([win("brave-mail.proton.me__-Default", "Inbox | me@example.org | Proton Mail")])
  assert.deepEqual(plain(state), { open: true, unread: 0 })
})

test("counts a regular browser tab showing Proton Mail", () => {
  const state = Model.scan([win("brave-browser", "(12) Inbox | me@example.org | Proton Mail - Brave")])
  assert.deepEqual(plain(state), { open: true, unread: 12 })
})

test("a page that only mentions Proton Mail is not mail", () => {
  for (const title of [
    "Proton Mail review (2024): is it worth it? - Brave",
    "(2024) Proton Mail vs Gmail - Brave",
    "How to export from Proton Mail | Some Blog - Brave",
  ]) {
    assert.deepEqual(plain(Model.scan([win("brave-browser", title)])), { open: false, unread: 0 }, title)
  }
})

test("parentheses later in the title are never a count", () => {
  const state = Model.scan([win("brave-mail.proton.me__-Default", "Budget (2024) final | me@example.org | Proton Mail")])
  assert.deepEqual(plain(state), { open: true, unread: 0 })
})

test("the highest count of several windows wins, other windows are ignored", () => {
  const state = Model.scan([
    win("foot", "(99) not mail"),
    win("brave-mail.proton.me__-Default", "(2) Inbox | a@example.org | Proton Mail"),
    win("Proton Mail", "(7) Inbox | b@example.org | Proton Mail"),
  ])
  assert.deepEqual(plain(state), { open: true, unread: 7 })
})

test("scan survives missing and malformed windows", () => {
  assert.deepEqual(plain(Model.scan(undefined)), { open: false, unread: 0 })
  assert.deepEqual(plain(Model.scan([null, {}, win(undefined, undefined), win(7, 9)])), { open: false, unread: 0 })
})

test("parseRecent keeps the exact row shape and the limit", () => {
  const raw = JSON.stringify({
    open: true, loggedIn: true,
    messages: [
      { sender: "Ada", subject: "Hello", time: "18:42", unread: true, extra: "dropped" },
      { sender: "Grace", subject: "Re: hi", time: "Dec 17", unread: false },
      { sender: "Third", subject: "cut by the limit", time: "", unread: false },
    ],
  })
  const reply = plain(Model.parseRecent(raw, 2))
  assert.deepEqual(reply, {
    open: true, loggedIn: true,
    messages: [
      { sender: "Ada", subject: "Hello", time: "18:42", unread: true },
      { sender: "Grace", subject: "Re: hi", time: "Dec 17", unread: false },
    ],
  })
})

test("parseRecent passes markup through as inert, single-line, capped text", () => {
  const markup = '<img src="https://example.invalid/t.png"><b>Mallory</b>'
  const raw = JSON.stringify({
    open: true, loggedIn: true,
    messages: [{ sender: markup, subject: "line one\nline two\t" + "x".repeat(500), time: {}, unread: "yes" }],
  })
  const [row] = plain(Model.parseRecent(raw, 5)).messages
  assert.equal(row.sender, markup)
  assert.ok(!row.subject.includes("\n"))
  assert.equal(row.subject.length, 160)
  assert.equal(typeof row.time, "string")
  assert.equal(row.unread, false)
})

test("parseRecent answers empty for anything that is not the expected reply", () => {
  const empty = { open: false, loggedIn: false, messages: [] }
  for (const raw of ["", "not json", "[]", "null", "42", '{"messages":"nope"}']) {
    assert.deepEqual(plain(Model.parseRecent(raw, 5)), empty, raw)
  }
  assert.equal(Model.parseRecent(JSON.stringify({ messages: new Array(100).fill({ sender: "a" }) }), 999).messages.length, 20)
})

test("settings stored as strings are read as what they mean", () => {
  assert.equal(Model.settingBool("false", true), false)
  assert.equal(Model.settingBool("true", false), true)
  assert.equal(Model.settingBool(undefined, true), true)
  assert.equal(Model.settingInt("7", 5, 1, 20), 7)
  assert.equal(Model.settingInt("nope", 5, 1, 20), 5)
  assert.equal(Model.settingInt(500, 5, 1, 20), 20)
  assert.equal(Model.settingBrowser("helium"), "helium")
  assert.equal(Model.settingBrowser("  HELIUM "), "helium")
  assert.equal(Model.settingBrowser("default"), "default")
  assert.equal(Model.settingBrowser("firefox"), "default")
  assert.equal(Model.settingBrowser(undefined), "default")
})

test("localPath turns a file URL into a path", () => {
  assert.equal(Model.localPath("file:///home/a%20b/plugin/bin/x"), "/home/a b/plugin/bin/x")
})

// --- repository rules the marketplace and the plugin guide check -------------

const manifest = JSON.parse(read("manifest.json"))
const qmlFiles = readdirSync(root).filter((name) => name.endsWith(".qml"))

test("manifest is complete and points at files that exist", () => {
  for (const key of ["id", "name", "version", "author", "description", "license"]) assert.ok(manifest[key], key)
  assert.equal(manifest.id, manifest.id.toLowerCase())
  assert.ok(existsSync(new URL(manifest.entryPoints.barWidget, root)))
  assert.ok(read(manifest.entryPoints.barWidget).includes(`moduleName: "${manifest.id}"`))
  assert.ok(read("CHANGELOG.md").includes(`## [${manifest.version}]`))
})

test("a root preview image exists", () => {
  assert.ok(readdirSync(root).some((name) => /^preview\.(png|jpe?g|webp|avif|gif)$/i.test(name)))
})

test("QML qualifies Color and draws every Text as plain text", () => {
  for (const name of qmlFiles) {
    const source = read(name)
    assert.ok(!/(?<![.\w])Color\./.test(source), `${name}: unqualified Color`)
    for (const match of source.matchAll(/\bText\s*\{([^}]*)/g)) {
      assert.ok(/textFormat:\s*Text\.PlainText/.test(match[1]), `${name}: Text without PlainText`)
    }
    assert.ok(/\bvertical\b/.test(source), `${name}: no vertical bar handling`)
  }
})

test("every catalog has exactly the English keys, with plural forms", () => {
  const english = JSON.parse(read("i18n/en.json"))
  const keys = Object.keys(english).sort()
  for (const key of new Set([...read(manifest.entryPoints.barWidget).matchAll(/strings\.tn?\("([^"]+)"/g)].map((m) => m[1]))) {
    assert.ok(key in english, `missing English string: ${key}`)
  }
  for (const name of readdirSync(new URL("i18n/", root))) {
    const catalog = JSON.parse(read(`i18n/${name}`))
    assert.deepEqual(Object.keys(catalog).sort(), keys, name)
    for (const [key, value] of Object.entries(catalog)) {
      if (typeof english[key] === "object") {
        assert.equal(typeof value.other, "string", `${name}: ${key}.other`)
        for (const form of Object.values(value)) assert.ok(form.includes("%1"), `${name}: ${key} placeholder`)
      } else {
        assert.equal(typeof value, "string", `${name}: ${key}`)
      }
    }
  }
})
