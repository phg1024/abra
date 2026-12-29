import Foundation

/// A JSON value as the hooks, the keypad and the files under ~/.config/agentdeck carry it. Bool, Int and Double stay
/// apart (the keypad's picks and the look's bytes must be ints, never true / 1.0), like Python's json module.
public enum JSON: Equatable, @unchecked Sendable {
    case null
    case bool(Bool)
    case int(Int)
    case double(Double)
    case string(String)
    case array([JSON])
    case object([String: JSON])

    public init(any: Any?) {
        guard let a = any else { self = .null; return }
        switch a {
        case is NSNull: self = .null
        case let n as NSNumber:
            if CFGetTypeID(n) == CFBooleanGetTypeID() {
                self = .bool(n.boolValue)
            } else if CFNumberIsFloatType(n) {
                self = .double(n.doubleValue)
            } else {
                self = .int(n.intValue)
            }
        case let s as String: self = .string(s)
        case let xs as [Any]: self = .array(xs.map { JSON(any: $0) })
        case let d as [String: Any]: self = .object(d.mapValues { JSON(any: $0) })
        default: self = .null
        }
    }

    /// parsed JSON, or nil when the bytes are not JSON
    public static func parse(_ data: Data) -> JSON? {
        guard let a = try? JSONSerialization.jsonObject(with: data, options: [.fragmentsAllowed]) else { return nil }
        return JSON(any: a)
    }

    public static func parse(_ text: String) -> JSON? { parse(Data(text.utf8)) }

    public var any: Any {
        switch self {
        case .null: return NSNull()
        case let .bool(b): return NSNumber(value: b)
        case let .int(i): return NSNumber(value: i)
        case let .double(d): return NSNumber(value: d.isFinite ? d : 0)
        case let .string(s): return s
        case let .array(xs): return xs.map(\.any)
        case let .object(d): return d.mapValues(\.any)
        }
    }

    /// compact, keys sorted, UTF-8 as is (Python's json.dumps(..., ensure_ascii=False, separators=(",", ":"),
    /// sort_keys=True))
    public func data(pretty: Bool = false) -> Data {
        var opts: JSONSerialization.WritingOptions = [.sortedKeys, .withoutEscapingSlashes, .fragmentsAllowed]
        if pretty { opts.insert(.prettyPrinted) }
        return (try? JSONSerialization.data(withJSONObject: any, options: opts)) ?? Data("null".utf8)
    }

    public var text: String { String(decoding: data(), as: UTF8.self) }

    // MARK: access

    public subscript(key: String) -> JSON {
        get { if case let .object(d) = self { return d[key] ?? .null }; return .null }
        set {
            if case var .object(d) = self { d[key] = newValue; self = .object(d) }
        }
    }

    public subscript(i: Int) -> JSON {
        if case let .array(xs) = self, xs.indices.contains(i) { return xs[i] }
        return .null
    }

    public var str: String? { if case let .string(s) = self { return s }; return nil }
    /// an int (not a bool, not a float), like Python's isinstance(v, int) and not isinstance(v, bool)
    public var int: Int? { if case let .int(i) = self { return i }; return nil }
    public var num: Double? {
        switch self {
        case let .int(i): return Double(i)
        case let .double(d): return d
        default: return nil
        }
    }
    public var arr: [JSON]? { if case let .array(xs) = self { return xs }; return nil }
    public var obj: [String: JSON]? { if case let .object(d) = self { return d }; return nil }
    public var isNull: Bool { self == .null }
    public func has(_ key: String) -> Bool { obj?[key] != nil }

    /// Python's truthiness: null, false, 0, "", [] and {} are false
    public var truthy: Bool {
        switch self {
        case .null: return false
        case let .bool(b): return b
        case let .int(i): return i != 0
        case let .double(d): return d != 0
        case let .string(s): return !s.isEmpty
        case let .array(xs): return !xs.isEmpty
        case let .object(d): return !d.isEmpty
        }
    }

    /// a string value, or "" (Python's `x.get(k) or ""` for a field that should be a string)
    public var s: String { str ?? "" }

    /// what Python's str() prints for this value (the log lines keep the Python daemon's look)
    public var pyStr: String {
        switch self {
        case let .string(s): return s
        default: return pyRepr
        }
    }

    /// what Python's repr() prints for this value
    public var pyRepr: String {
        switch self {
        case .null: return "None"
        case let .bool(b): return b ? "True" : "False"
        case let .int(i): return String(i)
        case let .double(d): return d == d.rounded() && abs(d) < 1e16 ? String(format: "%.1f", d) : String(d)
        case let .string(s): return "'" + s.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "'", with: "\\'") + "'"
        case let .array(xs): return "[" + xs.map(\.pyRepr).joined(separator: ", ") + "]"
        case let .object(d):
            return "{" + d.keys.sorted().map { "'\($0)': \(d[$0]!.pyRepr)" }.joined(separator: ", ") + "}"
        }
    }

    /// self with other's keys laid over it (Python's dict(a, **b)); self must be an object
    public func merging(_ other: JSON) -> JSON {
        guard case var .object(d) = self, case let .object(o) = other else { return self }
        for (k, v) in o { d[k] = v }
        return .object(d)
    }
}

extension JSON: ExpressibleByNilLiteral, ExpressibleByBooleanLiteral, ExpressibleByIntegerLiteral,
    ExpressibleByFloatLiteral, ExpressibleByStringLiteral, ExpressibleByArrayLiteral, ExpressibleByDictionaryLiteral {
    public init(nilLiteral: ()) { self = .null }
    public init(booleanLiteral value: Bool) { self = .bool(value) }
    public init(integerLiteral value: Int) { self = .int(value) }
    public init(floatLiteral value: Double) { self = .double(value) }
    public init(stringLiteral value: String) { self = .string(value) }
    public init(arrayLiteral elements: JSON...) { self = .array(elements) }
    public init(dictionaryLiteral elements: (String, JSON)...) {
        var d: [String: JSON] = [:]
        for (k, v) in elements { d[k] = v }
        self = .object(d)
    }
}

extension JSON {
    public init(_ s: String?) { self = s.map { .string($0) } ?? .null }
    public init(_ i: Int?) { self = i.map { .int($0) } ?? .null }
    public init(_ d: Double) { self = .double(d) }
    public init(_ b: Bool) { self = .bool(b) }
    public init(_ xs: [String]) { self = .array(xs.map { .string($0) }) }
}
