import Foundation

/// Protocol output (ADR-003, "Framing").
///
/// At start, `installFD1Guard` duplicates file descriptor 1 for the protocol and connects
/// file descriptor 1 to stderr. Thus, a stray `print` from a library cannot corrupt the protocol.
enum Output {
    private static var fd: Int32 = 1
    private static let lock = NSLock()

    static func installFD1Guard() {
        signal(SIGPIPE, SIG_IGN)
        let saved = dup(1)
        if saved >= 0 {
            _ = fcntl(saved, F_SETFD, FD_CLOEXEC)
            fd = saved
            fflush(stdout)
            dup2(2, 1)
        } else {
            diag("cannot duplicate fd 1 (errno \(errno)); protocol uses fd 1 directly")
        }
    }

    /// Writes one protocol message: one JSON object and one line feed.
    static func send(_ obj: [String: Any]) {
        guard JSONSerialization.isValidJSONObject(obj),
              var data = try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys, .withoutEscapingSlashes])
        else {
            diag("cannot encode message of type \(obj["type"] ?? "?")")
            return
        }
        data.append(0x0A)
        lock.lock()
        defer { lock.unlock() }
        data.withUnsafeBytes { buf in
            guard let base = buf.baseAddress else { return }
            var off = 0
            while off < buf.count {
                let n = Darwin.write(fd, base + off, buf.count - off)
                if n > 0 { off += n; continue }
                if n < 0 && errno == EINTR { continue }
                // The package closed the pipe. The helper has no reason to continue.
                diag("protocol output closed (errno \(errno)), exit")
                exit(0)
            }
        }
    }

    /// Sends a `log` message to the package and writes the same text to stderr.
    static func log(_ level: String, _ message: String) {
        diag("\(level): \(message)")
        send(["type": "log", "level": level, "message": message])
    }

    /// Writes a diagnostic line to stderr only.
    static func diag(_ message: String) {
        FileHandle.standardError.write(Data((message + "\n").utf8))
    }
}
