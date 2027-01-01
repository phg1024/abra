import Foundation

/// The keypad's USB serial port: raw, 115200 baud (never 1200: that rate puts the board into its bootloader), one
/// JSON object per line both ways.
final class SerialPort {
    let fd: Int32
    private var buf: [UInt8] = []

    init(_ path: String) throws {
        fd = open(path, O_RDWR | O_NOCTTY | O_NONBLOCK)
        guard fd >= 0 else { throw DeckError.os(String(cString: strerror(errno))) }
        var t = termios()
        guard tcgetattr(fd, &t) == 0 else {
            close(fd)
            throw DeckError.os("not a serial port")
        }
        cfmakeraw(&t)
        t.c_cflag |= tcflag_t(CLOCAL | CREAD)
        cfsetispeed(&t, speed_t(B115200))
        cfsetospeed(&t, speed_t(B115200))
        guard tcsetattr(fd, TCSANOW, &t) == 0 else {
            close(fd)
            throw DeckError.os("not a serial port")
        }
    }

    /// JSON objects from the lines that arrive within `wait` seconds (bad lines are dropped).
    func read(_ wait: Double) throws -> [JSON] {
        var pfd = pollfd(fd: fd, events: Int16(POLLIN), revents: 0)
        if poll(&pfd, 1, Int32(wait * 1000)) > 0 {
            if pfd.revents & Int16(POLLHUP | POLLERR | POLLNVAL) != 0 && pfd.revents & Int16(POLLIN) == 0 {
                throw DeckError.os("port closed")
            }
            var tmp = [UInt8](repeating: 0, count: 4096)
            let n = Darwin.read(fd, &tmp, tmp.count)
            if n == 0 { throw DeckError.os("port closed") }
            if n < 0 {
                if errno != EAGAIN && errno != EINTR { throw DeckError.os(String(cString: strerror(errno))) }
            } else {
                buf.append(contentsOf: tmp[0..<n])
                if buf.count > 65536 { buf.removeFirst(buf.count - 65536) }
            }
        }
        var out: [JSON] = []
        while let i = buf.firstIndex(of: 10) {
            let line = Data(buf[..<i])
            buf.removeFirst(i + 1)
            if let m = JSON.parse(line), m.obj != nil { out.append(m) }
        }
        return out
    }

    func send(_ obj: JSON) throws {
        let data = [UInt8](obj.data()) + [10]
        let total = data.count
        var off = 0
        while off < data.count {
            var pfd = pollfd(fd: fd, events: Int16(POLLOUT), revents: 0)
            guard poll(&pfd, 1, 1000) > 0 else { throw DeckError.os("write timeout") }
            let n = data.withUnsafeBytes { write(fd, $0.baseAddress! + off, total - off) }
            if n < 0 {
                if errno == EAGAIN || errno == EINTR { continue }
                throw DeckError.os(String(cString: strerror(errno)))
            }
            off += n
        }
    }

    deinit { close(fd) }
}

extension Deck {
    /// show this session in its desktop app: Claude's by its claude:// link, Codex's thread by codex://threads/<id>
    /// (the Codex app's own link, 12-27). False when there is none to show.
    func openInApp(_ s: Session) -> Bool {
        let url: String
        if s.agent == "codex" {
            url = "codex://threads/\(s.id)"
        } else if s.hostId.hasPrefix("local_") {
            url = "claude://claude.ai/epitaxy/\(s.hostId)"
        } else {
            return false
        }
        locked { s.openedByKeypad = now() }     // the app's focus that follows is ours, not the user reading it there
        spawn("/usr/bin/open", [url])
        return true
    }

    func keypadAct(_ m: JSON) -> JSON {
        let a = m["a"], rid: JSON = m.has("rid") ? m["rid"] : ""
        let slot = m["slot"].int
        let (s, tooSoon): (Session?, Bool) = locked {
            let s = allSessions.first { $0.slot == slot }
            let p = s?.pending
            return (s, p.map { now() - $0.at < MIN_SHOWN_S } ?? false)
        }
        guard let s else { return ["ok": false, "error": "empty slot"] }
        locked { s.usedOnKeypad = now() }       // in use on the keypad: it keeps its key (claimSlot)
        switch a.str {
        case "approve", "deny", "answer":
            if tooSoon { return ["ok": false, "error": "too soon: look at the request first"] }
            return handleKey(["action": a, "session": .string(s.id), "rid": rid, "pick": m["pick"]])
        case "pass":                 // answer it in Claude Code: let its dialog show, and open the session there
            let res = handleKey(["action": "pass", "session": .string(s.id), "rid": rid])
            if res["ok"].truthy { _ = openInApp(s) }
            return res
        case "seen":
            return handleKey(["action": "seen", "session": .string(s.id)])
        case "focus":                // the keypad picked this session by hand: show it in the desktop app too
            return openInApp(s) ? ["ok": true] : ["ok": false, "error": "not a desktop session"]
        default:
            return ["ok": false, "error": .string("\(a.pyStr): not implemented yet")]
        }
    }

    /// Talk to one keypad until it goes quiet or the port goes away. False if `path` is not a keypad.
    func serveKeypad(_ path: String) throws -> Bool {
        let port = try SerialPort(path)
        defer {
            locked {
                if keypad["port"] == .string(path) {
                    for k in ["port", "fw", "hw", "touch", "since", "vsys", "vsys_min"] { keypad[k] = .null }
                }
            }
        }
        let deadline = now() + 3
        var hello: JSON?
        while now() < deadline && hello == nil {
            hello = try port.read(0.2).first { $0["t"] == "hello" && $0["app"] == "agentkeypad" }
        }
        guard let hello else { return false }
        let nkeys = hello["keys"].int ?? NKEYS
        locked {
            keypad["port"] = .string(path)
            keypad["fw"] = hello["fw"]
            keypad["hw"] = hello["hw"]           // firmware 0.73+: which board it was built for (v2, v2.1)
            keypad["touch"] = hello["touch"]     // v2.1: ok / none
            keypad["fonts"] = hello["fonts"]
            keypad["since"] = .double(now())
            keypad["last_rx"] = .double(now())
            keypad["nkeys"] = .int(nkeys)
        }
        if hello["boot"].truthy {
            let ops: [Int: String] = [1: "key", 2: "knob", 3: "press", 4: "hold", 5: "tap", 6: "swipe", 7: "talk", 8: "enter", 9: "scroll"]
            let op = hello["op"].int.flatMap { ops[$0] } ?? hello["op"].pyStr
            log("keypad rebooted by its", hello["boot"], "- loop step when it stopped:", hello["crumb"],
                "(1 serial in, 2 hello/hb, 3 keys, 4 LEDs, 5 touch, 6 screen); last local op:", op,
                hello["opv"], "at", hello["opago"], "ms after boot")
        }
        Log.shared.write(["keypad connected", path, "fw", hello["fw"]]
                         + (hello["hw"].truthy ? ["hw", hello["hw"]] : []) + ["keys", nkeys]
                         + (hello["fonts"].truthy ? ["fonts", hello["fonts"]] : [])
                         + (hello["touch"].truthy ? ["touch", hello["touch"]] : []))
        try port.send(keymap(nkeys).merging(["t": "keymap"]))
        try port.send(keypadLook(nkeys).merging(["t": "cfg"]))
        locked { outbox.removeAll() }
        var lastRx = now(), lastTx = 0.0
        var lastLine: Data?
        // a long-lived thread has no autorelease pool that drains on its own: without one per pass, every JSON
        // line Foundation builds here (about 20 a second) stays in memory (12-29: 2.8 GB after 77 minutes)
        while true {
            let quiet: Bool = try autoreleasepool {
            let msgs = try port.read(0.15)
            let t = now()
            if !msgs.isEmpty {
                lastRx = t
                locked { keypad["last_rx"] = .double(t) }
            }
            if t - lastRx > KEYPAD_ALIVE_S {
                log("keypad went quiet")
                return true
            }
            for m in msgs {
                let hb = m["t"] == "hb"
                if hb && m.has("vs") && (m.has("up") ? m["up"].num ?? 0 : 99) >= 30 {   // not while it starts up
                    // VSYS (USB 5 V less a diode): a sag means something draws more current than it should
                    let vs = m["vs"].num ?? 0
                    let warn: Bool = locked {
                        keypad["vsys"] = m["vs"]
                        keypad["vsys_min"] = .double(min(keypad["vsys_min"].num ?? vs, vs))
                        if vs < Double(VSYS_LOW_MV) && t - (keypad["vsys_warned"].num ?? 0) > 60 {
                            keypad["vsys_warned"] = .double(t)
                            return true
                        }
                        return false
                    }
                    if warn {
                        log(String(format: "keypad VSYS low: %.2f V (under %.1f V: check the wiring for a short, feel for anything warm)",
                                   vs / 1000, Double(VSYS_LOW_MV) / 1000))
                    }
                }
                if hb && m.has("als") {       // v2: the light sensor (0..4095) and the mic switch
                    locked {
                        // USB mic: samples over ms, RMS; its cost (us), drops
                        for k in ["als", "mic", "amb", "mn", "mms", "mlv", "mus", "musx", "mdr"] { keypad[k] = m[k] }
                    }
                }
                if hb && m.has("heap") {
                    let up = m["up"].num ?? 0
                    let line: String? = locked {
                        keypad["heap"] = m["heap"]
                        keypad["up"] = m["up"]
                        let bucket = Int(up) / 600
                        guard bucket != (keypad["heap_logged"].int ?? -1) else { return nil }
                        keypad["heap_logged"] = .int(bucket)
                        var l = "keypad up \(m["up"].pyStr) s, free heap \(m["heap"].pyStr)"
                        if let vs = keypad["vsys"].num {
                            l += String(format: " VSYS %.2f V, lowest %.2f V", vs / 1000, (keypad["vsys_min"].num ?? vs) / 1000)
                        }
                        keypad["vsys_min"] = .null
                        return l
                    }
                    if let line { log(line) }
                }
                if hb && (m["lmax"].num ?? 0) >= 200 {
                    log("keypad slow loop", m["lmax"], "ms")
                }
                if m["t"] == "op" || (m["t"] == "key" && m["down"].truthy) {
                    log("keypad op", m.has("k") ? m["k"] : "key", m.has("v") ? m["v"] : m["i"])
                }
                if m["t"] == "act" {
                    let res = keypadAct(m)
                    log("keypad", m["a"], "slot", m["slot"], "->", res.pyRepr)
                    try port.send(res.merging(["t": "ack", "a": m["a"], "slot": m["slot"]]))
                } else if m["t"] == "hello" {
                    try port.send(keymap(nkeys).merging(["t": "keymap"]))
                    try port.send(keypadLook(nkeys).merging(["t": "cfg"]))
                    lastLine = nil
                }
            }
            let pending: [JSON] = locked {
                let p = outbox
                outbox.removeAll()
                return p
            }
            for m in pending { try port.send(m) }
            let st = keypadState()
            let line = st.data()
            if line != lastLine {
                try port.send(st)
                lastLine = line
                lastTx = t
            } else if t - lastTx >= 1.0 {
                try port.send(["t": "hb"])
                lastTx = t
            }
            return false
            }
            if quiet { return true }
        }
    }

    func keypadLoop() {
        var skip: [String: Double] = [:]     // port -> time before which it is not tried again
        var known = Set<String>()            // ports that have been a keypad: a silent one (rebooting) is retried soon
        while true {
            autoreleasepool {
            for path in globPaths(cfg.serialGlob) {
                if (skip[path] ?? 0) > now() { continue }
                do {
                    if try serveKeypad(path) {
                        known.insert(path)
                    } else {
                        skip[path] = now() + (known.contains(path) ? 2 : 60)
                    }
                } catch {
                    if !locked({ keypad["port"].truthy }) { skip[path] = now() + 5 }
                    log("keypad port", path, "\(error)")
                }
            }
            }
            Thread.sleep(forTimeInterval: 1)
        }
    }
}
