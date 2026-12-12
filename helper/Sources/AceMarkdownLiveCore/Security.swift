import Darwin
import Foundation

/// The Content Security Policy of the page (ADR-010). The helper sends it as an HTTP header.
public enum ContentSecurityPolicy {
    public static func header(blockRemoteImages: Bool) -> String {
        let img = blockRemoteImages
            ? "img-src ace-app: ace-file: data:"
            : "img-src ace-app: ace-file: data: https: http:"
        return [
            "default-src 'none'",
            "script-src ace-app:",
            "style-src ace-app: 'unsafe-inline'",
            img,
            "font-src ace-app: data:",
            "connect-src 'none'",
            "frame-src 'none'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'none'",
        ].joined(separator: "; ")
    }
}

/// Rules for the `ace-file:` scheme (ADR-010): it serves image files only.
public enum LocalImage {
    public static let allowedExtensions: Set<String> = [
        "png", "jpg", "jpeg", "gif", "webp", "avif", "bmp", "ico", "svg",
    ]

    public static func isAllowed(path: String) -> Bool {
        allowedExtensions.contains((path as NSString).pathExtension.lowercased())
    }

    /// The absolute file path of an `ace-file:` URL, percent-decoded. `nil` if the URL is not valid.
    /// Format (ADR-011): `ace-file://` followed by the absolute path, percent-encoded.
    public static func path(of url: URL) -> String? {
        guard url.scheme?.lowercased() == "ace-file" else { return nil }
        // A host is not allowed: "ace-file://host/x" is not a local path.
        if let host = url.host, !host.isEmpty { return nil }
        let p = url.path(percentEncoded: false)
        guard p.hasPrefix("/"), !p.contains("\0") else { return nil }
        return p
    }

    /// Why the helper refuses an `ace-file:` request.
    public enum Refusal: String, Error {
        case notImage = "not an image file"
        case notFound = "file not found"
        case loop = "symbolic link loop"
        case notRegular = "not a regular file"
        case tooLarge = "file is too large"
        case unreadable = "cannot read file"
    }

    /// Reads a local image for `ace-file:` (ADR-010). The checks apply to the final target:
    /// 1. The requested name must have an image extension.
    /// 2. The helper resolves all symbolic links and `..` with `realpath(3)`.
    /// 3. The resolved name must also have an image extension.
    /// 4. The helper opens the resolved path with `O_NOFOLLOW | O_NONBLOCK`. `fstat` on the open file
    ///    must give a regular file of not more than `maxBytes`. The checks and the read use the same
    ///    open file, thus a change of the path between them has no effect.
    /// 5. The read is bounded: not more than `maxBytes + 1` bytes.
    public static func read(path: String, maxBytes: Int) -> Result<(data: Data, resolved: String), Refusal> {
        guard isAllowed(path: path) else { return .failure(.notImage) }
        guard let rp = realpath(path, nil) else {
            switch errno {
            case ELOOP: return .failure(.loop)
            case ENOENT, ENOTDIR: return .failure(.notFound)
            default: return .failure(.unreadable)
            }
        }
        let resolved = String(cString: rp)
        free(rp)
        guard isAllowed(path: resolved) else { return .failure(.notImage) }
        let fd = open(resolved, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
        guard fd >= 0 else { return .failure(errno == ELOOP ? .loop : .unreadable) }
        defer { close(fd) }
        var st = stat()
        guard fstat(fd, &st) == 0 else { return .failure(.unreadable) }
        guard (st.st_mode & S_IFMT) == S_IFREG else { return .failure(.notRegular) }
        guard st.st_size <= off_t(maxBytes) else { return .failure(.tooLarge) }
        var data = Data(count: Int(st.st_size) + 1)
        var total = 0
        let limit = maxBytes + 1
        while total < limit {
            if total == data.count { data.count = min(limit, max(data.count * 2, 4096)) }
            let n = data.withUnsafeMutableBytes { buf in
                Darwin.read(fd, buf.baseAddress! + total, buf.count - total)
            }
            if n < 0 {
                if errno == EINTR { continue }
                return .failure(.unreadable)
            }
            if n == 0 { break }
            total += n
        }
        // The file can grow after fstat. The bounded read finds this.
        guard total <= maxBytes else { return .failure(.tooLarge) }
        data.count = total
        return .success((data, resolved))
    }
}

/// MIME types for the scheme handlers.
public enum MIME {
    public static func type(forPath path: String) -> String {
        switch (path as NSString).pathExtension.lowercased() {
        case "html", "htm": return "text/html; charset=utf-8"
        case "js", "mjs": return "text/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json", "map": return "application/json"
        case "txt": return "text/plain; charset=utf-8"
        case "woff2": return "font/woff2"
        case "woff": return "font/woff"
        case "ttf": return "font/ttf"
        case "png": return "image/png"
        case "jpg", "jpeg": return "image/jpeg"
        case "gif": return "image/gif"
        case "webp": return "image/webp"
        case "avif": return "image/avif"
        case "bmp": return "image/bmp"
        case "ico": return "image/x-icon"
        case "svg": return "image/svg+xml"
        default: return "application/octet-stream"
        }
    }
}
