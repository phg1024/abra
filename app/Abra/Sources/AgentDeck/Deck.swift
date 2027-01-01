import Foundation

/*
 agentdeck: tracks Claude Code and Codex sessions from their hooks and lets the Abra keypad answer their permission
 requests and questions. Runs inside Abra.app (and headless as `abrad`, for the tests) on 127.0.0.1:$AGENTDECK_PORT
 (default 47823).

 HTTP (all requests need the header X-Agentdeck-Token: <~/.config/agentdeck/token>):
   POST /event     a hook's JSON (agentdeck-hook adds "_env", "_agent", "_ask"). For PermissionRequest, and for
                   AskUserQuestion's PreToolUse with "_ask", the reply is held until a key decides it, the session
                   moves on, or WAIT_S (Codex: CODEX_WAIT_S) passes; the reply body is what the hook prints.
   GET  /state     sessions, slots and pending requests. With X-Agentdeck-Controller: 1 the caller counts as an
                   attached keypad: PermissionRequest only waits while one polled in the last ATTACH_S seconds.
   POST /key       {"action": "approve"|"deny", "session": id, "rid": request id}, {"action": "answer", ..., "pick":
                   [[i, ...], ...]}, {"action": "pass", ...}  or  {"action": "seen", "session": id}
   GET  /keymap    what each key does (keys in matrix order, press / hold for the knob), the key count, the actions
   POST /keymap    {"keys": [...]} (an action from KEY_ACTIONS or "key:<combo>" per key, as many as the keypad has
                   keys); with "reset": true as well, back to the defaults. Saved in keymap.json and sent to the
                   keypad at once (the Abra app). docs/KEYMAP.md
   GET  /look      the keypad's colours and brightness (~/.config/agentdeck/look.json over DEFAULT_LOOK)
   POST /look      change some of them ({"led": {...}, "scr": {...}, "idle": min, "lang": "zh"|"en"|"system"}, see
                   DEFAULT_LOOK) or {"reset": true}; saved and sent to the keypad at once
   POST /demo      {"what": a colour's name in DEFAULT_LOOK["led"], "ms": 5000}: the keypad shows it on its keys
   POST /fill      {"rgb": [r, g, b], "ms": 60000}: the whole screen one colour (a fit check)

 USB keypad (firmware/agentkeypad): the daemon watches $AGENTDECK_SERIAL (default /dev/cu.usbmodem*), never writes
 to a port until it has heard {"t":"hello","app":"agentkeypad"} there, then sends one JSON line per change
 ({"t":"state",...}, or {"t":"hb"} each second) and takes {"t":"act","a":...,"slot":n,"rid":...,"pick":...} back
 (docs/PROTOCOL.md has every message). While the keypad
 talks (a line at least every KEYPAD_ALIVE_S) it counts as an attached controller. Key meanings come from
 ~/.config/agentdeck/keymap.json (default DEFAULT_KEYMAP below) and are sent to the keypad on connect, with the look.

 Fail-safe: no keypad attached, a CLI session (its own dialog only shows after the hook returns), or a timeout ->
 the hook prints nothing and the agent's normal permission dialog decides. Only an explicit key press with the
 matching request id ever answers "allow".
*/

/// Settings from the environment (the tests run their own daemon with these).
public struct DeckConfig {
    public var port: Int
    public var conf: String                 // ~/.config/agentdeck: token, look.json, keymap.json
    public var waitS: Double                // the hook's own timeout is 120 s
    // Codex (user, 12-27): wait for the keypad this long, then hand the request back to Codex's own approval prompt
    // (it shows only after the hook returns, in the CLI and the desktop app alike)
    public var codexWaitS: Double
    public var codexHome: String
    public var serialGlob: String
    public var desktopSessions: String      // the Claude desktop app's per-session files (AGENTDECK_DESKTOP_SESSIONS: tests)
    public var systemLang: String?          // AGENTDECK_SYSTEM_LANG: stands in for the Mac's language (tests)
    public var testChoices: Bool            // AGENTDECK_TEST_CHOICES=1: stands in for a keypad that shows choices

    public static func fromEnvironment(_ env: [String: String] = ProcessInfo.processInfo.environment) -> DeckConfig {
        let home = NSHomeDirectory()
        return DeckConfig(
            port: Int(env["AGENTDECK_PORT"] ?? "") ?? 47823,
            conf: env["AGENTDECK_DIR"] ?? home + "/.config/agentdeck",
            waitS: Double(env["AGENTDECK_WAIT_S"] ?? "") ?? 110,
            codexWaitS: Double(env["AGENTDECK_CODEX_WAIT_S"] ?? "") ?? 20,
            codexHome: env["CODEX_HOME"] ?? home + "/.codex",
            serialGlob: env["AGENTDECK_SERIAL"] ?? "/dev/cu.usbmodem*",
            desktopSessions: env["AGENTDECK_DESKTOP_SESSIONS"] ?? home + "/Library/Application Support/Claude/claude-code-sessions",
            systemLang: env["AGENTDECK_SYSTEM_LANG"],
            testChoices: env["AGENTDECK_TEST_CHOICES"] == "1")
    }
}

let ATTACH_S = 5.0
let SLOTS = 16              // two pages of eight on the keypad (user, 12-28)
let STALE_S = 6.0 * 3600
let KEEP_S = 600.0          // a session used on the keypad this recently never gives up its key
let SEED_N = SLOTS          // desktop sessions listed before they send a hook: all the keypad holds (two pages)
let KEYPAD_ALIVE_S = 4.0
let VSYS_LOW_MV = 4500      // the keypad reads about 5.0 V on VSYS from a Mac port (2026-11-29); below this, a wiring fault?
let LINE_MAX = 20000        // bytes of one state line; the keypad drops lines over 24 KB
let TEXT_BUDGET = 4800      // characters of message / request text in one state line, shared by the shown sessions
let MIN_SHOWN_S = 0.5       // a keypad approve/deny needs the request to have been on screen this long
let NKEYS = 10

// The key map (docs/KEYMAP.md): one action per key, in the board's matrix order. Most actions run on the keypad:
// slot1..slot8, next, and the USB-keyboard keys talk (holds right Control: dictation), enter, esc, backspace and
// key:<combo>. What comes back here as an act: answer and pass (a request's choices, from the number keys, approve,
// deny, enter, esc), seen, and focus. "none" does nothing.
// The v1 keypad's 10 keys, in the enclosure's reading order: sessions 1 2 3 / 4 5 6 / 说话 (2u), 批准, 拒绝, 回车
let DEFAULT_KEYMAP: JSON = ["keys": ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "talk", "approve", "deny", "enter"],
                            "press": "nextperm", "hold": "nextpage"]   // knob: short press (v2: open / back), long press = next page (user, 12-28)
// The v2 board (hello "keys": 15), in matrix order: 1 2 3 4 Esc / 5 6 7 8 删除(Backspace) / 批准 拒绝 空格 / 说话 (2u) 回车
// (the third key of row 3 was 下一个 until 12-28: Space is more use, user). esc is a USB Escape key on the keypad
// itself, like talk and enter.
let DEFAULT_KEYS: [Int: JSON] = [10: DEFAULT_KEYMAP["keys"],
                                 15: ["slot1", "slot2", "slot3", "slot4", "esc", "slot5", "slot6", "slot7", "slot8", "backspace",
                                      "approve", "deny", "key:space", "talk", "enter"]]

// The keypad's look (user, 2026-11-29: changed from a settings app, no flashing): LED colours as [r, g, b], their
// brightness [selected session key, other session keys, every other key] out of 255, a per-key trim (r, g, b out of
// 255, for an LED that is off-tint), and the screen's state colours (v1 only; v2 keeps its own). The LED defaults are
// also the firmware's own (0.68+).
let DEFAULT_LOOK: JSON = [
    // 12-28: the light language (docs/visual-language.md)
    "led": ["perm": [255, 150, 0], "work": [0, 110, 255], "done": [140, 40, 255], "read": [30, 8, 60],
            "err": [255, 50, 0], "idle": [18, 18, 18], "approve": [40, 200, 75], "deny": [220, 45, 40],
            "talk": [40, 0, 60], "talkOn": [170, 0, 255], "enter": [3, 37, 48], "enterOn": [0, 182, 203],
            "other": [10, 10, 14], "offline": [40, 0, 60], "esc": [150, 150, 150], "backspace": [255, 0, 110],
            "lv": [128, 25, 160],
            "trim": .array(Array(repeating: [255, 255, 255], count: NKEYS)),   // 12-27: no per-key trim
            "keys": []],   // per key (matrix order) its own colour [r, g, b] or null (the Abra app, 12-27)
    "scr": ["perm": [255, 140, 0], "work": [60, 130, 255], "done": [40, 200, 90], "err": [240, 60, 60],
            "idle": [120, 120, 120]],
    "idle": 15,         // minutes untouched before the keypad's idle mode (LEDs off, screen dim); 0 = never
    "lang": "system",   // the keypad's words (12-29): "zh", "en", or "system" (the Mac's first language); names stay
]                       // as the agents give them
let LANGS = ["system", "zh", "en"]

// what a key can do (GET /keymap lists them for the Abra app): the keypad's own actions, or "key:<combo>", any USB key
// with up to 3 modifiers (firmware 0.59+): key:backspace, key:cmd+z, key:cmd+shift+4, key:f5, key:a
let KEY_ACTIONS = ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "slot7", "slot8", "approve", "deny", "next",
                   "talk", "enter", "esc", "backspace", "seen", "none"]
let KEY_NAMES: Set<String> = Set(["backspace", "tab", "return", "enter", "esc", "escape", "space", "delete", "insert", "up",
                                  "down", "left", "right", "home", "end", "pageup", "pagedown"] + (1...20).map { "f\($0)" })
let KEY_MODS: Set<String> = ["cmd", "command", "gui", "ctrl", "control", "alt", "opt", "option", "shift", "rctrl"]

/// an action the keypad knows, or a "key:<combo>" it can send (the firmware's parseCustom)
func validAction(_ a: JSON) -> Bool {
    guard let s = a.str else { return false }
    if KEY_ACTIONS.contains(s) { return true }
    guard s.hasPrefix("key:"), cpCount(s) <= 40 else { return false }
    var rest = Array(s.unicodeScalars.dropFirst(4))
    var mods: [String] = []
    while rest.count > 1, let i = rest[1...].firstIndex(of: "+") {
        mods.append(String(String.UnicodeScalarView(rest[..<i])).lowercased())
        rest = Array(rest[(i + 1)...])
    }
    let key = String(String.UnicodeScalarView(rest)).lowercased()
    let ku = Array(key.unicodeScalars)
    return mods.count <= 3 && mods.allSatisfy { KEY_MODS.contains($0) }
        && ((ku.count == 1 && ku[0].value > 32 && ku[0].value < 127) || KEY_NAMES.contains(key))
}

func byte(_ v: JSON) throws -> JSON {
    guard let i = v.int, (0...255).contains(i) else { throw DeckError.value("not 0..255: \(v.pyRepr)") }
    return .int(i)
}

func rgb(_ v: JSON) throws -> JSON {
    guard let xs = v.arr, xs.count == 3 else { throw DeckError.value("not [r, g, b]: \(v.pyRepr)") }
    return .array(try xs.map(byte))
}

/// base with what change names replaced; DeckError.value for a name or value that does not fit DEFAULT_LOOK
func mergeLook(_ base: JSON, _ change: JSON) throws -> JSON {
    guard change.obj != nil else { throw DeckError.value("not an object") }
    var out = base
    if change.has("lang") {
        guard let l = change["lang"].str, LANGS.contains(l) else { throw DeckError.value("lang: system, zh or en") }
        out["lang"] = .string(l)
    }
    if change.has("idle") {
        guard let v = change["idle"].int, (0...240).contains(v) else { throw DeckError.value("idle: minutes, 0..240") }
        out["idle"] = .int(v)
    }
    for part in ["led", "scr"] {
        let ch = change[part]
        if !ch.truthy { continue }
        guard let items = ch.obj else { throw DeckError.value("\(part): not an object") }
        var o = out[part]
        for k in items.keys.sorted() {
            let v = items[k]!
            guard DEFAULT_LOOK[part].has(k) else { throw DeckError.value("unknown \(part).\(k)") }
            switch k {
            case "lv":
                guard let xs = v.arr, xs.count == 3 else { throw DeckError.value("lv: [selected, others, keys]") }
                o[k] = .array(try xs.map(byte))
            case "keys":
                guard let xs = v.arr, xs.count <= 32 else { throw DeckError.value("keys: up to 32 entries, [r, g, b] or null") }
                o[k] = .array(try xs.map { $0.isNull ? .null : try rgb($0) })
            case "trim":
                guard let xs = v.arr, xs.count == NKEYS else { throw DeckError.value("trim: \(NKEYS) [r, g, b]") }
                o[k] = .array(try xs.map(rgb))
            default:
                o[k] = try rgb(v)
            }
        }
        out[part] = o
    }
    return out
}

/// the keypad's answer: one list of option indexes per question, at least one each (one unless multi-select)
func validPick(_ pick: JSON, _ prompt: JSON) -> Bool {
    let qs = prompt["qs"].arr ?? []
    guard let picks = pick.arr, picks.count == qs.count else { return false }
    for (got, q) in zip(picks, qs) {
        guard let g = got.arr, !g.isEmpty, g.count == 1 || q["m"].truthy else { return false }
        let n = q["o"].arr?.count ?? 0
        if g.contains(where: { $0.int == nil || !(0..<n).contains($0.int!) }) { return false }
    }
    return true
}

func summarize(_ tool: String, _ inp: JSON) -> String {
    let s: String
    switch tool {
    case "Bash": s = inp["command"].s
    case "Edit", "Write", "Read", "NotebookEdit": s = inp["file_path"].s
    case "WebFetch": s = inp["url"].s
    default: s = pyDumps(inp.isNull ? [:] : inp)
    }
    return pre(s, 400)
}

/// json.dumps(x, ensure_ascii=False) (", " and ": " between items), for showing a tool's input
func pyDumps(_ v: JSON) -> String {
    switch v {
    case let .array(xs): return "[" + xs.map(pyDumps).joined(separator: ", ") + "]"
    case let .object(d): return "{" + d.keys.sorted().map { JSON.string($0).text + ": " + pyDumps(d[$0]!) }.joined(separator: ", ") + "}"
    default: return v.text
    }
}

/// What the desktop app's post-turn summary says of the latest turn: (state "ask" | "done", msg), or nil when there
/// is none for that turn. blocked = it waits for the user's decision; completed / review_ready = done.
func turnSummary(_ d: JSON) -> (state: String, msg: String)? {
    let sm = d["postTurnSummary"]
    if !sm.truthy || d["postTurnSummaryFor"] != d["lastAssistantUuid"] { return nil }
    let report = d["lastTurnReport"].s.replacingOccurrences(of: " \u{23ce} ", with: "\n")
    let head = [sm["needs_action"], sm["status_detail"]].filter(\.truthy).map(\.pyStr).joined(separator: "\n")
    let msg = head + (report.isEmpty ? "" : "\n\n" + report)
    return (sm["status_category"] == "blocked" ? "ask" : "done", msg)
}

public final class Deck: @unchecked Sendable {
    public let cfg: DeckConfig
    let lock = NSRecursiveLock()
    var sessions: [String: Session] = [:]
    var sessionOrder: [String] = []           // the order sessions came in (Python's dict order)
    var lastController = 0.0
    var keypad: JSON = ["port": nil, "fw": nil, "since": nil, "last_rx": 0.0]
    var outbox: [JSON] = []                   // lines for the keypad from other threads (look changes, demos)
    var tokenValue = ""
    private var titles: [String: (String?, Double)] = [:]
    private var codexNames: (mtime: Double, names: [String: String]) = (0, [:])
    private var codexRollouts: [String: String] = [:]
    private var seededAt = 0.0
    private var macLangCache: (at: Double, v: String) = (0, "en")
    private var server: HTTPServer?

    public init(_ cfg: DeckConfig = .fromEnvironment()) {
        self.cfg = cfg
    }

    var codexIndex: String { cfg.codexHome + "/session_index.jsonl" }

    func locked<T>(_ f: () throws -> T) rethrows -> T {
        lock.lock()
        defer { lock.unlock() }
        return try f()
    }

    // MARK: sessions in order

    var allSessions: [Session] { sessionOrder.compactMap { sessions[$0] } }

    func add(_ s: Session) {
        if sessions[s.id] == nil { sessionOrder.append(s.id) }
        sessions[s.id] = s
    }

    @discardableResult
    func remove(_ id: String) -> Session? {
        guard let s = sessions.removeValue(forKey: id) else { return nil }
        sessionOrder.removeAll { $0 == id }
        return s
    }

    // MARK: language

    /// the Mac's first preferred language, "zh" or "en" (AGENTDECK_SYSTEM_LANG overrides it, for the tests)
    public func macLang() -> String {
        if let e = cfg.systemLang, e == "zh" || e == "en" { return e }
        return locked {
            if now() - macLangCache.at > 60 {
                if let out = runCapture("/usr/bin/defaults", ["read", "-g", "AppleLanguages"], timeout: 3) {
                    let first = out.split(whereSeparator: \.isNewline).map(String.init)
                        .first { !$0.trimmingCharacters(in: CharacterSet(charactersIn: " \",()")).isEmpty }
                        .map { $0.trimmingCharacters(in: CharacterSet(charactersIn: " \",")) } ?? "en"
                    macLangCache.v = first.lowercased().hasPrefix("zh") ? "zh" : "en"
                }
                macLangCache.at = now()
            }
            return macLangCache.v
        }
    }

    /// the keypad's language now, zh or en
    public func uiLang() -> String {
        let v = look()["lang"].s
        return v == "zh" || v == "en" ? v : macLang()
    }

    func L(_ zh: String, _ en: String) -> String { uiLang() == "en" ? en : zh }

    // MARK: files

    /// the shared secret every request carries (made on first run, 0600 in a 0700 folder)
    public func token() throws -> String {
        try FileManager.default.createDirectory(atPath: cfg.conf, withIntermediateDirectories: true)
        chmod(cfg.conf, 0o700)
        let f = cfg.conf + "/token"
        if !fileExists(f) {
            let fd = open(f, O_WRONLY | O_CREAT | O_EXCL, 0o600)
            if fd >= 0 {
                let t = randomHex(16)
                _ = t.withCString { write(fd, $0, strlen($0)) }
                close(fd)
            }
        }
        guard let d = readFile(f) else { throw DeckError.os("can't read \(f)") }
        return String(decoding: d, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    // MARK: Codex

    /// who answers this Codex thread's approval requests: "user", or Codex's own auto-review (12-29: with
    /// approvals_reviewer = auto_review / guardian_subagent, Codex still runs the PermissionRequest hook, then its
    /// reviewer decides and the user is never asked; the keypad showed those as waiting for the user). Read from the
    /// thread's last thread_settings_applied in its rollout (~/.codex/sessions, read-only), else config.toml, else user.
    func codexReviewer(_ sid: String) -> String {
        let home = cfg.codexHome
        var path = codexRollouts[sid]
        if path == nil || !fileExists(path!) {
            path = globPaths(home + "/sessions/*/*/*/rollout-*-\(sid).jsonl").first
            if let p = path { codexRollouts[sid] = p }
        }
        if let p = path, let fh = FileHandle(forReadingAtPath: p) {
            defer { try? fh.close() }
            let size = (try? fh.seekToEnd()) ?? 0
            try? fh.seek(toOffset: size > 4 << 20 ? size - (4 << 20) : 0)
            let tail = String(decoding: fh.readDataToEndOfFile(), as: UTF8.self)
            for line in tail.split(separator: "\n").reversed() where line.contains("\"thread_settings_applied\"") {
                guard let r = JSON.parse(String(line)), r["payload"]["thread_settings"].obj != nil else { continue }
                let v = r["payload"]["thread_settings"]["approvals_reviewer"]
                if v.truthy { return v.pyStr }
            }
        }
        if let d = readFile(home + "/config.toml") {
            let text = String(decoding: d, as: UTF8.self)
            let re = try! NSRegularExpression(pattern: #"^\s*approvals_reviewer\s*=\s*"([^"]+)""#, options: [.anchorsMatchLines])
            if let m = re.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
               let r = Range(m.range(at: 1), in: text) {
                return String(text[r])
            }
        }
        return "user"
    }

    /// the name Codex gives a thread (~/.codex/session_index.jsonl: one {"id", "thread_name"} per line, read-only;
    /// re-read when it changes)
    func codexTitle(_ sid: String) -> String? {
        if let mt = mtime(codexIndex), mt != codexNames.mtime, let d = readFile(codexIndex) {
            var names: [String: String] = [:]
            for line in String(decoding: d, as: UTF8.self).split(separator: "\n") {
                guard let j = JSON.parse(String(line)), let id = j["id"].str, !id.isEmpty,
                      let n = j["thread_name"].str, !n.isEmpty else { continue }
                names[id] = n
            }
            codexNames = (mt, names)
        }
        return codexNames.names[sid]
    }

    /// what the keypad calls a session; Codex's start with "Cx " (user, 12-27)
    func sessionName(_ s: Session) -> String {
        func first(_ xs: [String?]) -> String { xs.compactMap { $0 }.first { !$0.isEmpty } ?? "" }
        if s.agent == "codex" {
            return "Cx " + first([codexTitle(s.id), baseName(s.cwd), s.prompt, pre(s.id, 8)])
        }
        return first([desktopTitle(s.hostId), baseName(s.cwd), pre(s.id, 8)])
    }

    /// Title the desktop app shows for this session (read-only, cached 30 s).
    func desktopTitle(_ hostId: String) -> String? {
        guard hostId.hasPrefix("local_") else { return nil }
        if let hit = titles[hostId], now() - hit.1 < 30 { return hit.0 }
        var title: String?
        for p in globPaths(cfg.desktopSessions + "/*/*/\(hostId).json") {
            if let d = readFile(p), let j = JSON.parse(d) {
                title = j["title"].str.flatMap { $0.isEmpty ? nil : $0 }
            }
        }
        titles[hostId] = (title, now())
        return title
    }

    // MARK: the desktop app's sessions

    /// List the desktop app's open sessions before they send a hook (user, 2026-11-29: after a daemon restart, or
    /// with hooks just installed, only sessions that had done something showed). Reads the app's per-session files
    /// (read-only): the SEED_N most recently active ones that are not archived, however long ago (the sidebar keeps
    /// idle sessions open for days). One found this way shows its title, folder and last reply, as idle (done if it
    /// has a reply); its first hook event takes over. One that drops out of the SEED_N leaves again unless it has sent
    /// hooks. Throttled to every 30 s.
    func seedFromDesktop() {
        let due: Bool = locked {
            if now() - seededAt < 30 { return false }
            seededAt = now()
            return true
        }
        if !due { return }
        var found: [(active: Double, cli: String, d: JSON)] = []
        var byCli: [String: JSON] = [:]
        for p in globPaths(cfg.desktopSessions + "/*/*/local_*.json") {
            guard let data = readFile(p), let d = JSON.parse(data) else { continue }
            let cli = d["cliSessionId"]
            let active = (d["lastActivityAt"].num ?? 0) / 1000
            if let c = cli.str, !c.isEmpty, !d["isArchived"].truthy {
                found.append((active, c, d))
                byCli[c] = d
            }
        }
        // most recent first get the free slots (a stable sort, like Python's sorted(reverse=True))
        found = Array(found.enumerated().sorted { a, b in
            a.element.active != b.element.active ? a.element.active > b.element.active : a.offset < b.offset
        }.map(\.element).prefix(SEED_N))
        let keep = Set(found.map(\.cli))
        locked {
            for x in allSessions {
                guard let d = byCli[x.id] else { continue }
                // read in the app: it focused this session after the turn ended, and not just because the keypad
                // opened it there (open_in_app) a moment before
                let seenAt = (d["lastFocusedAt"].num ?? 0) / 1000
                if seenAt > x.since + 1 && seenAt > x.openedByKeypad + 10 {
                    x.step("seen")
                }
                // the app's summary of a finished turn says whether it waits for the user (user, 2026-11-29: Book
                // Writer asked for a decision but showed idle). A hook-driven session takes it once the app has
                // written it for that turn; its next hook moves it on.
                if !x.seeded && x.pending == nil && [Phase.idle, Phase.doneUnread, Phase.doneRead].contains(x.phase) {
                    if let v = turnSummary(d), v.state == "ask", (d["lastTurnEdgeAt"].num ?? 0) / 1000 >= x.since - 5 {
                        x.blocked = v.msg
                        x.step("asked")
                    }
                }
            }
            for x in allSessions where x.seeded && !keep.contains(x.id) && x.pending == nil {
                remove(x.id)
            }
            for f in found {
                var cur = sessions[f.cli]
                if let c = cur, !c.seeded { continue }           // it has sent hooks: those are the truth
                if cur == nil {
                    let n = Session(id: f.cli, slot: freeSlot(), phase: Phase.idle, since: f.active)
                    n.hostId = f.d["sessionId"].s
                    n.entrypoint = "claude-desktop"
                    n.cwd = f.d["cwd"].s
                    n.seeded = true
                    add(n)
                    cur = n
                }
                let s = cur!
                s.lastSeen = now()       // listed now: not stale
                s.active = f.active
                let turn = f.d["lastTurnEdgeAt"].num ?? 0
                if s.turn == turn && s.summaryFor == f.d["postTurnSummaryFor"] {
                    continue             // the same turn as last time: its phase stands (seen stays seen)
                }
                s.turn = turn
                s.summaryFor = f.d["postTurnSummaryFor"]
                let report = f.d["lastTurnReport"].s
                let v = turnSummary(f.d) ?? (report.isEmpty ? "idle" : "done", report.replacingOccurrences(of: " \u{23ce} ", with: "\n"))
                s.lastMsg = pre(v.msg, 2000)
                s.blocked = v.state == "ask" ? v.msg : nil
                // done and not looked at since: the app focused it last before the turn ended
                let read = (f.d["lastFocusedAt"].num ?? 0) >= turn
                let ph = v.state == "ask" ? Phase.asked : v.state == "idle" ? Phase.idle : read ? Phase.doneRead : Phase.doneUnread
                s.setPhase(ph, turn / 1000 != 0 ? turn / 1000 : f.active)
            }
        }
    }

    func freeSlot() -> Int? {
        let used = Set(sessions.values.compactMap(\.slot))
        return (1...SLOTS).first { !used.contains($0) }
    }

    /// when a session last did something, or was last used on the keypad
    func recency(_ s: Session) -> Double { max(s.active, s.usedOnKeypad) }

    /// A key for s (lock held). With all SLOTS taken it takes the key of the session the keypad can best do without
    /// (user, 12-30: 21 sessions, and two that were running had no key while day-old read ones kept theirs): one
    /// that is read or idle, has nothing pending and was not used on the keypad in the last KEEP_S, the longest
    /// quiet first. Waiting, unread and running sessions never lose their key. A read or idle s takes a key only
    /// from one that has been quiet for longer. The session that loses its key stays known and gets one again the
    /// same way when it next does something.
    func claimSlot(_ s: Session) {
        if s.slot != nil { return }
        if let f = freeSlot() {
            s.slot = f
            return
        }
        let t = now()
        let quiet: Set<String> = [Phase.doneRead, Phase.errorSeen, Phase.idle]
        let spare = allSessions.filter {
            $0.slot != nil && $0.pending == nil && quiet.contains($0.phase) && t - $0.usedOnKeypad > KEEP_S
        }
        guard let v = spare.min(by: { recency($0) < recency($1) }) else { return }
        if quiet.contains(s.phase) && s.pending == nil && recency(s) <= recency(v) { return }
        s.slot = v.slot
        v.slot = nil
        log("slot", s.slot ?? 0, "to", pre(s.id, 8), s.phase, "from", pre(v.id, 8), v.phase)
    }

    /// Keys for the sessions that have none, the ones that matter most first (lock held).
    func fillSlots() {
        let waiting = allSessions.filter { $0.slot == nil }.sorted { a, b in
            Phase.less((a.phase, a.since, a.active, nil), (b.phase, b.since, b.active, nil))
        }
        for s in waiting { claimSlot(s) }
    }

    /// Find or create the session for a hook event (lock held).
    func touch(_ ev: JSON) -> Session {
        let sid = ev["session_id"].truthy ? ev["session_id"].pyStr : "?"
        let env = ev["_env"]
        let s: Session
        if let x = sessions[sid] {
            s = x
        } else {
            s = Session(id: sid, slot: nil, phase: Phase.idle, since: now())
            s.hostId = env["CLAUDE_CODE_HOST_SESSION_ID"].s
            s.entrypoint = env["CLAUDE_CODE_ENTRYPOINT"].s
            s.cwd = ev["cwd"].s
            s.agent = ev["_agent"].str.flatMap { $0.isEmpty ? nil : $0 } ?? "claude"
            add(s)
        }
        s.lastSeen = now()
        s.active = s.lastSeen
        s.seeded = false
        claimSlot(s)                // no key only when every other session is waiting, unread, running or in use
        if let c = ev["cwd"].str, !c.isEmpty { s.cwd = c }
        return s
    }

    func release(_ s: Session, _ decision: Decision = .none) {
        if let p = s.pending {
            p.decision = decision
            p.set()
            s.pending = nil
        }
    }

    func controllerAttached() -> Bool {
        let t = now()
        return t - lastController < ATTACH_S || (keypad["port"].truthy && t - (keypad["last_rx"].num ?? 0) < KEYPAD_ALIVE_S)
    }

    // MARK: requests

    /// the "always allow" choice in words: the rules a permission suggestion adds
    func ruleText(_ sugg: JSON) -> String {
        let rules = (sugg["rules"].arr ?? []).map { r in
            r["toolName"].s + (r["ruleContent"].truthy ? "(\(r["ruleContent"].pyStr))" : "")
        }.joined(separator: ", ")
        return pre(L("以后 \(rules) 不再问", "Don't ask again for \(rules)"), 100)
    }

    /// A permission request's choices for the keypad (user, 2026-12-26: agents offer choices, not just yes / no):
    /// allow once, allow always (only when Claude Code suggests a rule to add: some requests, file edits among them,
    /// have none), deny. The keypad adds its own last choice, answering in Claude Code (deny and explain).
    func permPrompt(_ ev: JSON) -> (q: JSON, acts: [String], sugg: JSON) {
        let sugg = (ev["permission_suggestions"].arr ?? []).first { x in
            x.obj != nil && x["type"] == "addRules" && x["behavior"] == "allow"
        } ?? .null
        var opts: [JSON] = [[.string(L("允许", "Allow")), .string(L("只这一次", "Just this once"))]]
        var acts = ["allow"]
        if !sugg.isNull {
            opts.append([.string(L("总是允许", "Always allow")), .string(ruleText(sugg))])
            acts.append("always")
        }
        opts.append([.string(L("拒绝", "Deny")), ""])
        acts.append("deny")
        let q: JSON = ["k": "perm", "qs": [["h": .string(ev["tool_name"].s), "q": "", "m": 0, "o": .array(opts)]]]
        return (q, acts, sugg)
    }

    /// AskUserQuestion's questions (1-4, each with 2-4 options, some multi-select) for the keypad
    func askPrompt(_ inp: JSON) -> JSON {
        var qs: [JSON] = []
        for q in inp["questions"].arr ?? [] where q.obj != nil && q["question"].truthy && q["options"].truthy {
            let opts = (q["options"].arr ?? []).filter { $0.obj != nil }.prefix(8).map { o -> JSON in
                [.string(pre(o.has("label") ? o["label"].pyStr : "", 60)),
                 .string(pre(o.has("description") ? o["description"].pyStr : "", 160))]
            }
            qs.append(["h": .string(pre(q.has("header") ? q["header"].pyStr : "", 24)),
                       "q": .string(pre(q["question"].pyStr, 300)),
                       "m": .int(q["multiSelect"].truthy ? 1 : 0), "o": .array(Array(opts))])
        }
        return qs.isEmpty ? .null : ["k": "ask", "qs": .array(qs)]
    }

    /// the hook's reply for a request the keypad answered (nil: the agent asks in its own dialog)
    func answerOutput(_ p: Pending) -> JSON? {
        if p.kind == "ask" {
            guard case let .pick(pick) = p.decision else { return nil }
            var answers: [String: JSON] = [:]
            for (got, q) in zip(pick.arr ?? [], p.q["qs"].arr ?? []) {
                let labels = (got.arr ?? []).map { q["o"][$0.int ?? 0][0] }
                answers[q["q"].s] = q["m"].truthy ? .array(labels) : labels[0]
            }
            return ["hookSpecificOutput": ["hookEventName": "PreToolUse", "permissionDecision": "allow",
                                           "updatedInput": p.input.merging(["answers": .object(answers)])]]
        }
        var d: String
        switch p.decision {
        case .none: return nil
        case let .act(a): d = a
        case let .pick(pick):
            let i = pick[0][0].int ?? 0
            d = p.acts.indices.contains(i) ? p.acts[i] : ""
        }
        switch d {
        case "approve", "allow":
            return ["hookSpecificOutput": ["hookEventName": "PermissionRequest", "decision": ["behavior": "allow"]]]
        case "always":
            return ["hookSpecificOutput": ["hookEventName": "PermissionRequest",
                                           "decision": ["behavior": "allow", "updatedPermissions": [p.sugg]]]]
        case "deny":
            return ["hookSpecificOutput": ["hookEventName": "PermissionRequest",
                                           "decision": ["behavior": "deny",
                                                        "message": "The user denied this on the agent keypad."]]]
        default:
            return nil
        }
    }

    /// a keypad that can answer an agent's question is attached: firmware 0.47 or later (it shows the choices).
    /// AGENTDECK_TEST_CHOICES=1 (tests/test_flow.py only) stands in for one.
    func keypadAnswersChoices() -> Bool {
        if cfg.testChoices { return true }
        let fwText = keypad["fw"].truthy ? keypad["fw"].pyStr : "0"
        let parts = fwText.split(separator: ".", omittingEmptySubsequences: false).map { Int($0) }
        if parts.contains(where: { $0 == nil }) { return false }
        let fw = parts.map { $0! }
        return keypad["port"].truthy && now() - (keypad["last_rx"].num ?? 0) < KEYPAD_ALIVE_S
            && !fw.lexicographicallyPrecedes([0, 47])
    }

    public func handleEvent(_ ev: JSON) -> JSON? {
        let name = ev["hook_event_name"].s
        if ev["_agent"] == "codex" {      // Codex is new (12-27): log its events
            log("codex", name, pre(ev["session_id"].truthy ? ev["session_id"].pyStr : "?", 8), ev["tool_name"].s)
        }
        lock.lock()
        var p: Pending?
        var s: Session!
        do {
            defer { lock.unlock() }
            if name == "SessionEnd" {
                if let x = remove(ev["session_id"].pyStr) { release(x) }
                return nil
            }
            s = touch(ev)
            if name == "PreToolUse" && ev["_ask"].truthy {
                // AskUserQuestion, from the hook's synchronous PreToolUse entry (agentdeck-hook --ask): the keypad can
                // answer it. Claude Code shows its own question only after this returns, so the keypad's "answer in
                // Claude Code" choice (and Esc) lets it go at once.
                release(s)
                let inp = ev["tool_input"].truthy ? ev["tool_input"] : [:]
                let q = askPrompt(inp)
                let ok = !q.isNull && keypadAnswersChoices() && s.entrypoint == "claude-desktop" && s.slot != nil
                let summary = (q["qs"].arr ?? []).map { $0["q"].s }.joined(separator: "\n")
                s.pending = Pending(rid: randomHex(4), tool: "AskUserQuestion", kind: "ask", q: q, input: inp,
                                    summary: pre(summary, 400), waiting: ok, wait: cfg.waitS)
                s.step(ok ? "request_held" : "request_app")
                p = s.pending
            } else if ["UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "SubagentStart"].contains(name) {
                if name == "UserPromptSubmit" && s.prompt.isEmpty {
                    let text = ev["prompt"].s.trimmingCharacters(in: .whitespacesAndNewlines)
                    s.prompt = pre(text.split(whereSeparator: \.isNewline).first.map(String.init) ?? "", 40)
                }
                if name == "PreToolUse" && s.pending != nil {
                    // another tool while a request waits: still waiting
                } else {
                    release(s)           // the dialog was answered elsewhere: stop waiting
                    s.step(name == "UserPromptSubmit" ? "prompt" : "tool")
                }
            } else if name == "PermissionRequest" && s.agent == "codex" && codexReviewer(s.id) != "user" {
                // Codex's auto-review answers this one, not the user: the session just keeps working (12-29)
                log("codex", "auto-review", pre(s.id, 8), ev["tool_name"].s)
                release(s)
                s.step("tool")
                return nil               // nothing to hold: the hook prints nothing and Codex goes on
            } else if name == "PermissionRequest" {
                release(s)
                // a question or a plan has its own dialog (AskUserQuestion is answered through PreToolUse): not here
                let tool = ev["tool_name"].s
                let own = tool == "AskUserQuestion" || tool == "ExitPlanMode"
                let codex = s.agent == "codex"
                // a session with no slot (all SLOTS taken, none to spare) is not on the keypad: never held for it
                // (12-28 audit: it waited the full wait for nothing)
                let ok = controllerAttached() && (s.entrypoint == "claude-desktop" || codex) && !own && s.slot != nil
                let pp = permPrompt(ev)
                s.pending = Pending(rid: randomHex(4), tool: tool, kind: "perm", q: own ? .null : pp.q, acts: pp.acts,
                                    sugg: pp.sugg, summary: summarize(tool, ev["tool_input"]), waiting: ok,
                                    wait: codex ? cfg.codexWaitS : cfg.waitS)
                s.step(ok ? "request_held" : "request_app")
                p = s.pending
            } else if name == "Interrupt" {       // Codex: the user stopped the turn
                release(s)
                s.step("interrupted")
            } else if name == "Notification" {
                let nt = ev["notification_type"].s
                if nt == "permission_prompt" {
                    s.step("dialog_shown")
                } else if nt == "idle_prompt" {
                    s.step("went_quiet")
                }
            } else if name == "Stop" {
                release(s)
                s.lastMsg = pre(ev["last_assistant_message"].s, 2000)
                s.step("reply")
            } else if name == "StopFailure" {
                release(s)
                let m = ev["last_assistant_message"].truthy ? ev["last_assistant_message"] : ev["error"]
                s.lastMsg = pre(m.truthy ? m.pyStr : "", 2000)
                s.step("failed")
            } else if name == "SessionStart" {
                s.step("started")
            }
        }
        guard let p, p.waiting else { return nil }
        p.waitFor(p.wait)
        return locked {
            let mine = s.pending === p
            if mine { s.pending = nil }
            let out = answerOutput(p)
            if mine {                    // still this request: answered on the keypad, or back to the app's dialog
                s.step(out != nil ? "answered" : "handed_back")
            }
            return out
        }
    }

    public func handleKey(_ k: JSON) -> JSON {
        locked {
            guard let s = sessions[k["session"].pyStr] else { return ["ok": false, "error": "no such session"] }
            let act = k["action"].s
            if act == "seen" {
                s.step("seen")
                return ["ok": true]
            }
            let p = s.pending
            if ["approve", "deny", "answer", "pass"].contains(act) {
                guard let p, k["rid"] == .string(p.rid) else {
                    return ["ok": false, "error": "that request is no longer pending"]
                }
                guard p.waiting else {
                    return ["ok": false, "error": "this request is not waiting for the keypad; answer it in Claude Code"]
                }
                if act == "answer" {
                    guard !p.q.isNull, validPick(k["pick"], p.q) else { return ["ok": false, "error": "not a valid answer"] }
                    p.decision = .pick(k["pick"])
                } else {
                    p.decision = .act(act)
                }
                p.set()
                return ["ok": true]
            }
            return ["ok": false, "error": "unknown action"]
        }
    }

    // MARK: state

    public func snapshot() -> JSON {
        seedFromDesktop()
        let t = now()
        return locked {
            for s in allSessions where t - s.lastSeen > STALE_S {
                release(s)
                remove(s.id)
            }
            fillSlots()
            var out: [(Session, JSON)] = []
            for s in allSessions {
                let v = Phase.view[s.phase]!
                var pend: JSON = .null
                if let p = s.pending {
                    pend = ["rid": .string(p.rid), "tool": .string(p.tool), "summary": .string(p.summary),
                            "at": .double(p.at), "waiting": .bool(p.waiting), "q": p.q]
                }
                out.append((s, ["id": .string(s.id), "slot": JSON(s.slot), "state": .string(v.state),
                                "phase": .string(s.phase), "since": .double(s.since), "active": .double(s.active),
                                "name": .string(sessionName(s)), "agent": .string(s.agent), "cwd": .string(s.cwd),
                                "prompt": .string(s.prompt), "last_msg": .string(s.lastMsg), "unread": .bool(v.unread),
                                "entrypoint": .string(s.entrypoint), "blocked": JSON(s.blocked), "pending": pend]))
            }
            // stable: sessions without a slot keep their order at the end
            out = out.enumerated().sorted { a, b in
                let ka = (a.element.0.slot == nil ? 1 : 0, a.element.0.slot ?? 0)
                let kb = (b.element.0.slot == nil ? 1 : 0, b.element.0.slot ?? 0)
                return ka != kb ? ka < kb : a.offset < b.offset
            }.map(\.element)
            // "order": the session's place on the keypad (0 = key 1 of page 1), none off the keypad; the app's dots
            // follow it
            let ranked = out.indices.filter { out[$0].0.slot != nil }.sorted { Phase.less(out[$0].0.key, out[$1].0.key) }
            for (i, idx) in ranked.enumerated() { out[idx].1["order"] = .int(i) }
            var kp: [String: JSON] = [:]
            for k in ["port", "fw", "hw", "touch", "fonts", "since", "up", "heap", "vsys", "als", "mic", "amb", "mn", "mms", "mlv", "mus",
                      "musx", "mdr"] {
                kp[k] = keypad[k]
            }
            return ["now": .double(t), "sessions": .array(out.map(\.1)), "keypad": .object(kp)]
        }
    }

    /// What the keypad shows: up to SLOTS sessions in priority order (key k = the k-th), short fields (the keypad
    /// parses this on a small heap). "n" is the session's slot, its id on the keypad.
    func keypadState() -> JSON {
        let shown = (snapshot()["sessions"].arr ?? []).filter { !$0["slot"].isNull }.sorted { a, b in
            Phase.less((a["phase"].s, a["since"].num ?? 0, a["active"].num ?? 0, a["slot"].int),
                       (b["phase"].s, b["since"].num ?? 0, b["active"].num ?? 0, b["slot"].int))
        }
        // the keypad scrolls long text, but its serial line buffer is 24 KB and its heap small: the sessions share
        // TEXT_BUDGET characters (a Chinese one is 3 bytes), each getting between 160 and 900
        var each = max(160, min(900, TEXT_BUDGET / max(1, shown.count)))
        var plen = 160
        while true {
            var out: [JSON] = []
            for s in shown {
                let p = s["pending"]
                var e: JSON = ["n": s["slot"], "st": s["state"], "name": .string(pre(s["name"].s, 28)),
                               "u": .int(s["unread"].truthy ? 1 : 0), "rid": .string(p["rid"].s),
                               "w": .int(p["waiting"].truthy ? 1 : 0), "tool": .string(p["tool"].s),
                               "sum": .string(pre(p["summary"].s, each)),
                               "msg": .string(pre(s["blocked"].truthy ? s["blocked"].s : s["last_msg"].s, each)),
                               "p": .string(pre(s["prompt"].s, plen))]
                if p["waiting"].truthy && p["q"].truthy {
                    e["q"] = p["q"]          // the choices: the keypad shows them on keys 1-4
                }
                out.append(e)
            }
            let st: JSON = ["t": "state", "s": .array(out)]
            // 16 sessions of Chinese text can pass the keypad's 24 KB line buffer: shorten until the line fits in 20 KB
            if each <= 60 || st.data().count <= LINE_MAX { return st }
            each = each * 3 / 4
            plen = max(40, plen * 3 / 4)
        }
    }

    // MARK: keymap and look

    /// the keymap for a keypad with nkeys keys (its hello says how many); keymap.json's keys only if they fit it
    func keymap(_ nkeys: Int = NKEYS) -> JSON {
        let base = DEFAULT_KEYMAP.merging(["keys": DEFAULT_KEYS[nkeys] ?? DEFAULT_KEYMAP["keys"]])
        guard let d = readFile(cfg.conf + "/keymap.json"), var user = JSON.parse(d), user.obj != nil else { return base }
        if (user["keys"].arr?.count ?? 0) != nkeys, case var .object(o) = user {
            o.removeValue(forKey: "keys")
            user = .object(o)
        }
        return base.merging(user)
    }

    /// POST /keymap {"keys": [one action per key, matrix order]}: saved in keymap.json, sent to the keypad at once
    func setKeymap(_ change: JSON) throws -> JSON {
        let nkeys = locked { keypad["nkeys"].int } ?? NKEYS
        guard let keys = change["keys"].arr, keys.count == nkeys else {
            throw DeckError.value("keys: \(nkeys) actions (the attached keypad has \(nkeys) keys)")
        }
        if let bad = keys.first(where: { !validAction($0) }) { throw DeckError.value("unknown action \(bad.pyRepr)") }
        var user: [String: JSON] = readFile(cfg.conf + "/keymap.json").flatMap { JSON.parse($0)?.obj } ?? [:]
        if change["reset"].truthy {
            user.removeValue(forKey: "keys")
        } else {
            user["keys"] = .array(keys)
        }
        try writeAtomic(cfg.conf + "/keymap.json", JSON.object(user).data(pretty: true))
        let km = keymap(nkeys)
        locked { outbox.append(km.merging(["t": "keymap"])) }
        return km.merging(["nkeys": .int(nkeys), "actions": JSON(KEY_ACTIONS)])
    }

    public func look() -> JSON {
        let f = cfg.conf + "/look.json"
        guard let d = readFile(f) else { return DEFAULT_LOOK }
        guard let j = JSON.parse(d) else {
            log("look.json ignored: not JSON")
            return DEFAULT_LOOK
        }
        do {
            return try mergeLook(DEFAULT_LOOK, j)
        } catch {
            log("look.json ignored:", "\(error)")
            return DEFAULT_LOOK
        }
    }

    /// look() for a keypad with nkeys keys: the per-key trim only fits the keypad it was set on
    func keypadLook(_ nkeys: Int) -> JSON {
        var lk = look()
        lk["lang"] = .string(uiLang())   // the keypad gets "zh" or "en", never "system"
        if nkeys != NKEYS, case var .object(led) = lk["led"] {
            led.removeValue(forKey: "trim")
            lk["led"] = .object(led)
        }
        return lk
    }

    func setLook(_ change: JSON) throws -> JSON {
        var new: JSON
        if change["reset"].truthy {      // colours back to the defaults; the language is not a colour: kept
            new = DEFAULT_LOOK
            new["lang"] = look()["lang"].truthy ? look()["lang"] : "system"
        } else {
            new = try mergeLook(look(), change)
        }
        try writeAtomic(cfg.conf + "/look.json", new.data(pretty: true))
        let l = new["lang"].s
        let lang = l == "zh" || l == "en" ? l : uiLang()
        locked { outbox.append(new.merging(["lang": .string(lang), "t": "cfg"])) }
        return new
    }

    // MARK: HTTP

    /// one request: (status, body or nil for an empty body)
    public func route(method: String, path: String, headers: [String: String], body: Data) -> (Int, JSON?) {
        let tok = headers["x-agentdeck-token"] ?? ""
        guard constantTimeEqual(tok, tokenValue) else { return (403, ["error": "bad token"]) }
        if method == "GET" {
            if path.hasPrefix("/state") {
                if headers["x-agentdeck-controller"] == "1" { locked { lastController = now() } }
                return (200, snapshot())
            } else if path.hasPrefix("/look") {
                return (200, look())
            } else if path.hasPrefix("/keymap") {
                let (nk, connected) = locked { (keypad["nkeys"].int ?? NKEYS, keypad["port"].truthy) }
                return (200, keymap(nk).merging(["nkeys": .int(nk), "actions": JSON(KEY_ACTIONS), "connected": .bool(connected)]))
            }
            return (404, ["error": "not found"])
        }
        guard method == "POST" else { return (501, ["error": "unsupported method"]) }
        let data: JSON
        if body.isEmpty {
            data = [:]
        } else {
            guard let d = JSON.parse(body), d.obj != nil else { return (400, ["error": "bad json"]) }
            data = d
        }
        do {
            if path.hasPrefix("/event") {
                return (200, handleEvent(data))
            } else if path.hasPrefix("/key") && !path.hasPrefix("/keymap") {
                return (200, handleKey(data))
            } else if path.hasPrefix("/keymap") {
                return (200, try setKeymap(data))
            } else if path.hasPrefix("/look") {
                return (200, try setLook(data))
            } else if path.hasPrefix("/fill") {
                // screen fit check: the whole screen one colour for ms (the lit area's edges against the deck's window)
                let src = data["rgb"].truthy ? (data["rgb"].arr ?? []) : [255, 255, 255]
                let rgb = src.prefix(3).map { JSON.int(Int(min(max($0.num ?? 0, 0), 255))) }
                let ms = Int(min(max(data["ms"].num ?? 60000, 500), 600000))
                let kp: Bool = locked {
                    outbox.append(["t": "fill", "rgb": .array(Array(rgb)), "ms": .int(ms)])
                    return keypad["port"].truthy
                }
                return (200, ["ok": true, "keypad": .bool(kp)])
            } else if path.hasPrefix("/demo") {
                let what = data["what"].s
                guard DEFAULT_LOOK["led"].has(what), what != "lv", what != "trim" else {
                    return (400, ["error": .string("unknown colour \(JSON.string(what).pyRepr)")])
                }
                let ms = Int(min(max(data["ms"].num ?? 5000, 500), 30000))
                let kp: Bool = locked {
                    outbox.append(["t": "demo", "what": .string(what), "ms": .int(ms)])
                    return keypad["port"].truthy
                }
                return (200, ["ok": true, "keypad": .bool(kp)])
            }
        } catch {
            return (400, ["error": .string("\(error)")])
        }
        return (404, ["error": "not found"])
    }

    /// Start the HTTP server and the keypad loop. Throws when the port is taken (another daemon runs).
    public func start() throws {
        tokenValue = try token()
        let srv = HTTPServer(port: cfg.port) { [unowned self] req in
            let (code, obj) = self.route(method: req.method, path: req.path, headers: req.headers, body: req.body)
            return (code, obj.map { $0.data() } ?? Data())
        }
        try srv.start()
        server = srv
        let t = Thread { [unowned self] in self.keypadLoop() }
        t.name = "agentdeck keypad"
        t.start()
        log("agentdeck on 127.0.0.1:\(cfg.port)")
    }
}

func constantTimeEqual(_ a: String, _ b: String) -> Bool {
    let x = Array(a.utf8), y = Array(b.utf8)
    var diff = UInt8(x.count == y.count ? 0 : 1)
    for i in 0..<min(x.count, y.count) { diff |= x[i] ^ y[i] }
    return diff == 0 && !y.isEmpty
}
