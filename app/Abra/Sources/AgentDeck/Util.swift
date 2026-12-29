import Foundation

func now() -> Double { Date().timeIntervalSince1970 }

/// the first n characters (code points, as Python's s[:n] counts them)
func pre(_ s: String, _ n: Int) -> String {
    let u = s.unicodeScalars
    if u.count <= n { return s }
    var out = String.UnicodeScalarView()
    out.append(contentsOf: u.prefix(max(0, n)))
    return String(out)
}

func cpCount(_ s: String) -> Int { s.unicodeScalars.count }

/// Path(p).name
func baseName(_ p: String) -> String {
    var t = Substring(p)
    while t.count > 1, t.hasSuffix("/") { t = t.dropLast() }
    if t == "/" { return "" }
    return t.split(separator: "/", omittingEmptySubsequences: false).last.map(String.init) ?? ""
}

/// glob(3): the matching paths, sorted
func globPaths(_ pattern: String) -> [String] {
    var g = glob_t()
    defer { globfree(&g) }
    guard Darwin.glob(pattern, 0, nil, &g) == 0 else { return [] }
    return (0..<Int(g.gl_pathc)).compactMap { g.gl_pathv[$0].map { String(cString: $0) } }
}

func randomHex(_ bytes: Int) -> String {
    var g = SystemRandomNumberGenerator()
    return (0..<bytes).map { _ in String(format: "%02x", UInt8.random(in: 0...255, using: &g)) }.joined()
}

func readFile(_ path: String) -> Data? { FileManager.default.contents(atPath: path) }

func fileExists(_ path: String) -> Bool { FileManager.default.fileExists(atPath: path) }

/// write via a .tmp file and rename it into place (never a half-written file)
func writeAtomic(_ path: String, _ data: Data) throws {
    let tmp = path + ".tmp"
    try data.write(to: URL(fileURLWithPath: tmp))
    guard rename(tmp, path) == 0 else { throw DeckError.os(String(cString: strerror(errno))) }
}

func mtime(_ path: String) -> Double? {
    var st = stat()
    guard stat(path, &st) == 0 else { return nil }
    return Double(st.st_mtimespec.tv_sec) + Double(st.st_mtimespec.tv_nsec) / 1e9
}

/// a command's stdout, or nil if it could not run or took longer than timeout
func runCapture(_ exe: String, _ args: [String], timeout: Double) -> String? {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: exe)
    p.arguments = args
    let out = Pipe()
    p.standardOutput = out
    p.standardError = FileHandle.nullDevice
    p.standardInput = FileHandle.nullDevice
    let done = DispatchSemaphore(value: 0)
    p.terminationHandler = { _ in done.signal() }
    do { try p.run() } catch { return nil }
    // small outputs only (they fit in the pipe while it runs)
    if done.wait(timeout: .now() + timeout) == .timedOut {
        p.terminate()
        return nil
    }
    return String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
}

/// start a command and forget it (open a URL)
func spawn(_ exe: String, _ args: [String]) {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: exe)
    p.arguments = args
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    p.standardInput = FileHandle.nullDevice
    try? p.run()
}

public enum DeckError: Error, CustomStringConvertible {
    case value(String)     // a request that does not fit (HTTP 400), Python's ValueError
    case os(String)        // a port or file problem, Python's OSError
    public var description: String {
        switch self {
        case let .value(m), let .os(m): return m
        }
    }
}

/// One line per call: "YYYY-MM-DD HH:MM:SS a b c", like the Python daemon's print().
public final class Log: @unchecked Sendable {
    public static let shared = Log()
    private let lock = NSLock()
    private let fmt: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f
    }()
    private var file: FileHandle?

    /// append to this file instead of stdout (the app: ~/Library/Logs/agentdeck.log). A file over 20 MB is moved
    /// to <name>.1 first.
    public func toFile(_ path: String) {
        lock.lock()
        defer { lock.unlock() }
        let dir = (path as NSString).deletingLastPathComponent
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        if let a = try? FileManager.default.attributesOfItem(atPath: path), (a[.size] as? Int ?? 0) > 20 << 20 {
            try? FileManager.default.removeItem(atPath: path + ".1")
            try? FileManager.default.moveItem(atPath: path, toPath: path + ".1")
        }
        if !fileExists(path) { FileManager.default.createFile(atPath: path, contents: nil) }
        file = FileHandle(forWritingAtPath: path)
        file?.seekToEndOfFile()
    }

    public func write(_ items: [Any]) {
        let parts = items.map { x -> String in
            switch x {
            case let j as JSON: return j.pyStr
            case let s as String: return s
            case let o as String?: return o ?? "None"
            default: return String(describing: x)
            }
        }
        lock.lock()
        defer { lock.unlock() }
        let line = fmt.string(from: Date()) + " " + parts.joined(separator: " ") + "\n"
        if let f = file {
            f.write(Data(line.utf8))
        } else {
            FileHandle.standardOutput.write(Data(line.utf8))
        }
    }
}

func log(_ items: Any...) { Log.shared.write(items) }
