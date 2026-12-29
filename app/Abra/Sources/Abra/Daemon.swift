import Foundation

/// The keypad's look as the daemon keeps it (GET/POST /look; see DEFAULT_LOOK in Sources/AgentDeck/Deck.swift).
struct Look: Codable, Equatable {
    struct Led: Codable, Equatable {
        var perm, work, done, read, err, idle: [Int]
        var approve, deny, talk, talkOn, enter, enterOn, other, offline: [Int]
        var esc, backspace: [Int]?
        var lv: [Int]          // brightness: selected session key, other session keys, every other key
        var trim: [[Int]]      // per key, r g b out of 255 (v1's 10 keys)
        var keys: [[Int]?]?    // per key (matrix order) its own colour, or nil
    }
    struct Scr: Codable, Equatable {
        var perm, work, done, err, idle: [Int]
    }
    var led: Led
    var scr: Scr
    var idle: Int          // minutes untouched before idle mode, 0 = never
}

/// What each key does (GET/POST /keymap): one action per key in matrix order.
struct Keymap: Codable, Equatable {
    var keys: [String]
    var press: String?
    var hold: String?
    var nkeys: Int?
    var actions: [String]?
    var connected: Bool?
}

/// The keypad's live readings from GET /state.
struct KeypadStatus: Equatable {
    var port: String?
    var fw: String?
    var vsys: Int?
    var mic: Bool?
    var amb: Int?
    var als: Int?
    var sessions = 0
    var codex = 0
    var waiting: [String] = []   // names of the sessions waiting for you
    var lights: [SessionLight] = []   // the first six sessions in keypad order: the menu bar icon's dots
}

/// one session as the menu bar shows it: its state (perm / work / done / err / idle) and whether it is unread
struct SessionLight: Equatable {
    var state: String
    var unread: Bool
}

/// Talks to agentdeck (DaemonHost, in this app) on 127.0.0.1 with the token in ~/.config/agentdeck/token.
struct Daemon {
    static let base = URL(string: "http://127.0.0.1:\(ProcessInfo.processInfo.environment["AGENTDECK_PORT"] ?? "47823")")!

    enum Failure: LocalizedError {
        case noToken, http(Int, String)
        var errorDescription: String? {
            switch self {
            case .noToken: return tr("还没有 ~/.config/agentdeck/token（服务没启动？）", "No ~/.config/agentdeck/token yet (is the service running?)")
            case let .http(code, msg):
                let detail = (try? JSONSerialization.jsonObject(with: Data(msg.utf8)) as? [String: Any])?["error"] as? String
                return tr("服务回复 \(code)：\(detail ?? msg)", "The service answered \(code): \(detail ?? msg)")
            }
        }
    }

    static func token() throws -> String {
        let dir = ProcessInfo.processInfo.environment["AGENTDECK_DIR"].map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/agentdeck")
        guard let t = try? String(contentsOf: dir.appendingPathComponent("token"), encoding: .utf8) else {
            throw Failure.noToken
        }
        return t.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func request(_ path: String, body: Data? = nil) async throws -> Data {
        var req = URLRequest(url: base.appendingPathComponent(path))
        req.timeoutInterval = 3
        req.setValue(try token(), forHTTPHeaderField: "X-Agentdeck-Token")
        if let body {
            req.httpMethod = "POST"
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        guard code == 200 else { throw Failure.http(code, String(data: data, encoding: .utf8) ?? "") }
        return data
    }

    static func look() async throws -> Look {
        try JSONDecoder().decode(Look.self, from: try await request("look"))
    }

    static func save(_ look: Look) async throws -> Look {
        try JSONDecoder().decode(Look.self, from: try await request("look", body: try JSONEncoder().encode(look)))
    }

    /// the keypad's language: "system", "zh" or "en" (12-29: the keypad follows the app's language)
    static func setLang(_ lang: String) async throws {
        _ = try await request("look", body: try JSONSerialization.data(withJSONObject: ["lang": lang]))
    }

    static func reset() async throws -> Look {
        try JSONDecoder().decode(Look.self, from: try await request("look", body: Data(#"{"reset": true}"#.utf8)))
    }

    static func keymap() async throws -> Keymap {
        try JSONDecoder().decode(Keymap.self, from: try await request("keymap"))
    }

    static func saveKeys(_ keys: [String]) async throws -> Keymap {
        let body = try JSONSerialization.data(withJSONObject: ["keys": keys])
        return try JSONDecoder().decode(Keymap.self, from: try await request("keymap", body: body))
    }

    static func resetKeys(_ keys: [String]) async throws -> Keymap {
        let body = try JSONSerialization.data(withJSONObject: ["keys": keys, "reset": true] as [String: Any])
        return try JSONDecoder().decode(Keymap.self, from: try await request("keymap", body: body))
    }

    static func demo(_ what: String, ms: Int = 4000) async {
        let body = try? JSONSerialization.data(withJSONObject: ["what": what, "ms": ms])
        _ = try? await request("demo", body: body)
    }

    static func status() async throws -> KeypadStatus {
        let obj = try JSONSerialization.jsonObject(with: try await request("state")) as? [String: Any]
        let k = obj?["keypad"] as? [String: Any] ?? [:]
        let ss = obj?["sessions"] as? [[String: Any]] ?? []
        return KeypadStatus(port: k["port"] as? String, fw: k["fw"] as? String, vsys: k["vsys"] as? Int,
                            mic: k["mic"] as? Bool, amb: k["amb"] as? Int, als: k["als"] as? Int,
                            sessions: ss.count, codex: ss.filter { ($0["agent"] as? String) == "codex" }.count,
                            waiting: ss.compactMap { s in
                                let p = s["pending"] as? [String: Any]
                                return (p?["waiting"] as? Bool) == true || (s["state"] as? String) == "perm"
                                    ? (s["name"] as? String ?? "?") : nil
                            },
                            lights: ss.filter { $0["order"] is Int }.sorted { ($0["order"] as? Int ?? 99) < ($1["order"] as? Int ?? 99) }.prefix(6).map {   // keypad order
                                SessionLight(state: $0["state"] as? String ?? "idle", unread: $0["unread"] as? Bool ?? false)
                            })
    }
}
