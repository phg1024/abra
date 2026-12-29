// agentdeck-hook: Claude Code (or, with --agent codex, Codex) hook -> the agentdeck daemon in Abra.app. Shipped as
// Abra.app/Contents/MacOS/agentdeck-hook and used for every hook event (install/install_hooks.py puts it in
// ~/.claude/settings.json, and with --codex in ~/.codex/hooks.json: Codex's hooks use the same JSON in and out).
//
// Never blocks the agent on errors: if the daemon is down or slow it exits 0 without output, so the normal flow (and
// the normal permission dialog) applies. Only for PermissionRequest, and for AskUserQuestion's PreToolUse with --ask
// (a synchronous entry of its own, so the keypad can answer the question), does it print the daemon's decision; the
// asynchronous PreToolUse entry leaves AskUserQuestion to that one. Foundation only, no URLSession: a plain socket to
// 127.0.0.1, so it starts in a few milliseconds.
import Foundation

let env = ProcessInfo.processInfo.environment
let port = UInt16(env["AGENTDECK_PORT"] ?? "") ?? 47823
let conf = env["AGENTDECK_DIR"] ?? NSHomeDirectory() + "/.config/agentdeck"
let args = Array(CommandLine.arguments.dropFirst())
let envKeys = ["CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_HOST_SESSION_ID"]

/// POST body to the daemon's /event; the reply's body, or nil on any error, a non-200 answer or timeout
func post(_ body: Data, token: String, timeout: Int) -> Data? {
    let fd = socket(AF_INET, SOCK_STREAM, 0)
    guard fd >= 0 else { return nil }
    defer { close(fd) }
    var one: Int32 = 1
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
    var tv = timeval(tv_sec: timeout, tv_usec: 0)
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
    var addr = sockaddr_in()
    addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
    addr.sin_family = sa_family_t(AF_INET)
    addr.sin_port = in_port_t(port.bigEndian)
    addr.sin_addr.s_addr = inet_addr("127.0.0.1")
    let ok = withUnsafePointer(to: &addr) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
    }
    guard ok == 0 else { return nil }
    let head = "POST /event HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nContent-Type: application/json\r\n"
        + "X-Agentdeck-Token: \(token)\r\nContent-Length: \(body.count)\r\nConnection: close\r\n\r\n"
    let req = Data(head.utf8) + body
    let sent = req.withUnsafeBytes { raw -> Bool in
        var off = 0
        while off < raw.count {
            let n = send(fd, raw.baseAddress! + off, raw.count - off, 0)
            if n <= 0 { return false }
            off += n
        }
        return true
    }
    guard sent else { return nil }
    let deadline = Date().addingTimeInterval(Double(timeout))
    var resp = Data()
    var tmp = [UInt8](repeating: 0, count: 16384)
    while Date() < deadline {
        let n = recv(fd, &tmp, tmp.count, 0)
        if n < 0 && errno == EINTR { continue }
        if n <= 0 { break }
        resp.append(contentsOf: tmp[0..<n])
        // a whole answer: stop without waiting for the close
        if let r = resp.range(of: Data("\r\n\r\n".utf8)) {
            let headText = String(decoding: resp[..<r.lowerBound], as: UTF8.self).lowercased()
            if let line = headText.components(separatedBy: "\r\n").first(where: { $0.hasPrefix("content-length:") }),
               let len = Int(line.dropFirst("content-length:".count).trimmingCharacters(in: .whitespaces)),
               resp.count - r.upperBound >= len {
                break
            }
        }
    }
    guard let r = resp.range(of: Data("\r\n\r\n".utf8)) else { return nil }
    let status = String(decoding: resp[..<r.lowerBound], as: UTF8.self).components(separatedBy: "\r\n").first ?? ""
    guard status.split(separator: " ").dropFirst().first == "200" else { return nil }
    return resp[r.upperBound...]
}

func main() {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard var ev = (try? JSONSerialization.jsonObject(with: input)) as? [String: Any],
          let tokData = FileManager.default.contents(atPath: conf + "/token") else { return }
    let token = String(decoding: tokData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    let name = ev["hook_event_name"] as? String
    let ask = name == "PreToolUse" && ev["tool_name"] as? String == "AskUserQuestion"
    if ask != args.contains("--ask") { return }       // the other PreToolUse entry handles this one
    ev["_ask"] = ask
    if let i = args.firstIndex(of: "--agent"), i + 1 < args.count {
        ev["_agent"] = args[i + 1]
    } else {
        ev["_agent"] = "claude"
    }
    ev["_env"] = Dictionary(uniqueKeysWithValues: envKeys.map { ($0, env[$0] ?? "") })
    ev.removeValue(forKey: "tool_response")           // big or not needed
    ev.removeValue(forKey: "transcript_path")
    let perm = name == "PermissionRequest" || ask
    guard let body = try? JSONSerialization.data(withJSONObject: ev, options: [.withoutEscapingSlashes]),
          let out = post(body, token: token, timeout: perm ? 115 : 2) else { return }
    if perm && !out.isEmpty && out != Data("null".utf8) {
        FileHandle.standardOutput.write(out)
    }
}

signal(SIGPIPE, SIG_IGN)
main()
exit(0)
