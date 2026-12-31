import Foundation

// ---------- session state machine (user, 12-28) ----------
// Every session is in exactly one phase. Events (hooks, the keypad, the desktop app's files, timeouts) move it only
// through TRANSITIONS; an event a phase has no entry for changes nothing. The keypad's order and colours come from
// the phase alone (RANK, VIEW). docs/session-states.md has the diagram.
public enum Phase {
    public static let idle = "idle", working = "working"                  // nothing yet / interrupted; a turn running
    public static let waitKeypad = "wait_keypad", waitApp = "wait_app"    // a request the keypad holds; one in the app's
    public static let asked = "asked"                                     // dialog (not held, handed back, a terminal); asked in words
    public static let error = "error", errorSeen = "error_seen"
    public static let doneUnread = "done_unread", doneRead = "done_read"
    public static let all = [idle, working, waitKeypad, waitApp, asked, error, errorSeen, doneUnread, doneRead]
    static let any = "*"

    public static let transitions: [String: [String: String]] = [
        "started": [any: idle],                     // SessionStart
        "prompt": [any: working],                   // UserPromptSubmit
        "tool": [any: working],                     // Pre/PostToolUse, SubagentStart: it is running (a dialog answered
        //                                             elsewhere ends here too)
        "request_held": [any: waitKeypad],          // a permission or question the keypad can answer
        "request_app": [any: waitApp],              // one only the app can answer
        "dialog_shown": [idle: waitApp, working: waitApp, doneUnread: waitApp, doneRead: waitApp],
        "handed_back": [waitKeypad: waitApp],       // no key within the wait, or "answer it in the app"
        "answered": [waitKeypad: working, waitApp: working],
        "reply": [any: doneUnread],                 // Stop
        "went_quiet": [working: doneUnread],        // idle_prompt with no Stop seen
        "asked": [idle: asked, doneUnread: asked, doneRead: asked],   // the app's summary: waits for you
        "failed": [any: error],                     // StopFailure
        "interrupted": [any: idle],                 // Codex: the turn was stopped
        "seen": [doneUnread: doneRead, error: errorSeen],   // looked at on the keypad or in the app
    ]
    /// events that count even when they land on the phase the session is already in
    static let restarts: Set<String> = ["reply", "failed", "request_held", "request_app"]

    /// keypad order (user, 12-28): what waits for you first (oldest first), then errors, new results, read results,
    /// running, idle; inside those, the most recently active first
    public static let rank: [String: Int] = [waitKeypad: 0, waitApp: 1, asked: 1, error: 2, doneUnread: 3, doneRead: 4,
                                             errorSeen: 4, working: 5, idle: 6]
    /// what the keypad and the app are told: (state, unread); every waiting phase is "perm" (amber)
    public static let view: [String: (state: String, unread: Bool)] = [
        idle: ("idle", false), working: ("work", false), waitKeypad: ("perm", false), waitApp: ("perm", false),
        asked: ("perm", false), error: ("err", true), errorSeen: ("err", false), doneUnread: ("done", true),
        doneRead: ("done", false)]

    /// where event takes a session in phase, or nil when it changes nothing
    public static func target(_ phase: String, _ event: String) -> String? {
        guard let t = transitions[event] else { return nil }
        guard let to = t[phase] ?? t[any] else { return nil }
        if to == phase && !restarts.contains(event) { return nil }
        return to
    }

    /// the keypad's order: (rank, oldest first while waiting else most recently active first, slot)
    public static func less(_ a: (phase: String, since: Double, active: Double, slot: Int?),
                            _ b: (phase: String, since: Double, active: Double, slot: Int?)) -> Bool {
        let ra = rank[a.phase] ?? 9, rb = rank[b.phase] ?? 9
        if ra != rb { return ra < rb }
        let ka = ra <= 1 ? a.since : -a.active, kb = rb <= 1 ? b.since : -b.active
        if ka != kb { return ka < kb }
        return (a.slot ?? Int.max) < (b.slot ?? Int.max)
    }
}

/// What a request waits for: a key on the keypad, or nothing (handed back to the app's own dialog).
enum Decision {
    case none
    case act(String)       // approve / deny / pass
    case pick(JSON)        // the chosen options, one list per question
}

/// A permission request or a question the hook is holding open.
final class Pending {
    let rid: String
    let tool: String
    let kind: String       // "perm" or "ask"
    let q: JSON            // the choices the keypad shows, or null
    let input: JSON        // AskUserQuestion's tool_input
    let acts: [String]     // what each permission choice means
    let sugg: JSON         // the rule "always allow" adds
    let summary: String
    let at: Double
    let waiting: Bool
    let wait: Double
    var decision: Decision = .none
    private let cond = NSCondition()
    private var fired = false

    init(rid: String, tool: String, kind: String, q: JSON, input: JSON = .null, acts: [String] = [], sugg: JSON = .null,
         summary: String, waiting: Bool, wait: Double) {
        self.rid = rid; self.tool = tool; self.kind = kind; self.q = q; self.input = input; self.acts = acts
        self.sugg = sugg; self.summary = summary; self.at = now(); self.waiting = waiting; self.wait = wait
    }

    func set() {
        cond.lock()
        fired = true
        cond.broadcast()
        cond.unlock()
    }

    func waitFor(_ seconds: Double) {
        let deadline = Date(timeIntervalSinceNow: seconds)
        cond.lock()
        while !fired && cond.wait(until: deadline) {}
        cond.unlock()
    }
}

/// One agent session (Claude Code or Codex) as the keypad tracks it.
public final class Session {
    public let id: String
    public var slot: Int?
    public var phase: String
    public var since: Double
    var pending: Pending?
    public var prompt = ""
    public var lastMsg = ""
    public var blocked: String?
    public var hostId = ""
    public var entrypoint = ""
    public var cwd = ""
    public var agent = "claude"
    public var lastSeen = 0.0
    public var active = 0.0
    public var seeded = false
    var openedByKeypad = 0.0
    var usedOnKeypad = 0.0     // the last key, knob press or answer for it on the keypad
    var turn: Double?          // a seeded session: the desktop app's last turn it was read at
    var summaryFor: JSON = .null

    public init(id: String, slot: Int?, phase: String = Phase.idle, since: Double = 0, active: Double = 0) {
        self.id = id; self.slot = slot; self.phase = phase; self.since = since; self.active = active
    }

    /// Apply one event (deck lock held). True when its phase changed.
    @discardableResult
    public func step(_ event: String) -> Bool {
        guard let to = Phase.target(phase, event) else { return false }
        if phase == Phase.asked && to != Phase.asked { blocked = nil }
        phase = to
        since = now()
        return true
    }

    /// A phase as read from the desktop app's files (a session that has sent no hooks yet).
    func setPhase(_ ph: String, _ at: Double = 0) {
        if phase != ph {
            phase = ph
            since = at != 0 ? at : now()
        }
    }

    var key: (phase: String, since: Double, active: Double, slot: Int?) { (phase, since, active, slot) }
}
