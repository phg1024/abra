import Foundation

/// A small HTTP/1.1 server on 127.0.0.1: one thread per connection (a permission request holds its connection open
/// for up to two minutes while the keypad decides), keep-alive unless the client asks to close.
final class HTTPServer: @unchecked Sendable {
    struct Request {
        var method: String
        var path: String
        var headers: [String: String]    // names in lower case
        var body: Data
    }

    let port: Int
    let handler: (Request) -> (Int, Data)
    private var fd: Int32 = -1

    init(port: Int, handler: @escaping (Request) -> (Int, Data)) {
        self.port = port
        self.handler = handler
    }

    func start() throws {
        fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { throw DeckError.os(String(cString: strerror(errno))) }
        var one: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, socklen_t(MemoryLayout<Int32>.size))
        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(UInt16(port).bigEndian)
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        let ok = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        guard ok == 0, listen(fd, 64) == 0 else {
            let e = String(cString: strerror(errno))
            close(fd)
            throw DeckError.os("127.0.0.1:\(port): \(e)")
        }
        let t = Thread { [self] in acceptLoop() }
        t.name = "agentdeck http"
        t.start()
    }

    private func acceptLoop() {
        while true {
            let c = accept(fd, nil, nil)
            if c < 0 {
                if errno == EINTR || errno == ECONNABORTED { continue }
                Thread.sleep(forTimeInterval: 0.1)
                continue
            }
            var one: Int32 = 1
            setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
            let t = Thread { [self] in serve(c) }
            t.name = "agentdeck http client"
            t.start()
        }
    }

    private func serve(_ c: Int32) {
        defer { close(c) }
        // an idle keep-alive connection is closed after two minutes
        var tv = timeval(tv_sec: 120, tv_usec: 0)
        setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        var buf = [UInt8]()
        let sep: [UInt8] = [13, 10, 13, 10]
        // one autorelease pool per request: a keep-alive connection's thread lives for minutes, and Foundation's
        // autoreleased JSON buffers would pile up until it ends
        var more = true
        while more {
            more = autoreleasepool { () -> Bool in
            var headEnd: Int?
            while true {
                if let i = find(buf, sep) { headEnd = i; break }
                if buf.count > 65536 || !recvMore(c, &buf) { return false }
            }
            let head = String(decoding: buf[..<headEnd!], as: UTF8.self)
            buf.removeFirst(headEnd! + 4)
            var lines = head.components(separatedBy: "\r\n")
            let first = lines.removeFirst().split(separator: " ")
            guard first.count >= 2 else { return false }
            var headers: [String: String] = [:]
            for l in lines {
                guard let colon = l.firstIndex(of: ":") else { continue }
                headers[l[..<colon].trimmingCharacters(in: .whitespaces).lowercased()] =
                    l[l.index(after: colon)...].trimmingCharacters(in: .whitespaces)
            }
            let n = Int(headers["content-length"] ?? "0") ?? 0
            guard n >= 0, n < 32 << 20 else { return false }
            while buf.count < n {
                if !recvMore(c, &buf) { return false }
            }
            let body = Data(buf[..<n])
            buf.removeFirst(n)
            let version = first.count > 2 ? String(first[2]) : "HTTP/1.0"
            let conn = headers["connection"]?.lowercased() ?? ""
            let keepAlive = version == "HTTP/1.1" ? conn != "close" : conn == "keep-alive"
            let (code, out) = handler(Request(method: String(first[0]), path: String(first[1]), headers: headers, body: body))
            var resp = "HTTP/1.1 \(code) \(reason(code))\r\nContent-Type: application/json\r\nContent-Length: \(out.count)\r\n"
            if !keepAlive { resp += "Connection: close\r\n" }
            resp += "\r\n"
            return sendAll(c, Data(resp.utf8) + out) && keepAlive
            }
        }
    }

    private func recvMore(_ c: Int32, _ buf: inout [UInt8]) -> Bool {
        var tmp = [UInt8](repeating: 0, count: 16384)
        let n = recv(c, &tmp, tmp.count, 0)
        if n <= 0 { return false }
        buf.append(contentsOf: tmp[0..<n])
        return true
    }

    private func sendAll(_ c: Int32, _ data: Data) -> Bool {
        data.withUnsafeBytes { raw in
            var off = 0
            while off < raw.count {
                let n = send(c, raw.baseAddress! + off, raw.count - off, 0)
                if n < 0 && errno == EINTR { continue }
                if n <= 0 { return false }
                off += n
            }
            return true
        }
    }

    private func find(_ hay: [UInt8], _ needle: [UInt8]) -> Int? {
        guard hay.count >= needle.count else { return nil }
        for i in 0...(hay.count - needle.count) where hay[i] == needle[0] && Array(hay[i..<i + needle.count]) == needle {
            return i
        }
        return nil
    }

    private func reason(_ code: Int) -> String {
        [200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 501: "Not Implemented"][code] ?? "Error"
    }
}
