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
