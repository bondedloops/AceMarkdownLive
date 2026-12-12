import Foundation

/// The result of a link click (ADR-009).
public enum LinkAction: Equatable {
    /// A Markdown file. The helper sends `open` to the package. `path` is absolute and standardized.
    case openMarkdown(path: String, fragment: String?)
    /// An `http` or `https` URL. The helper opens the default web browser.
    case openExternal(url: String)
    /// Another local file or folder. The helper opens it if it is safe, else it shows it in Finder.
    case openLocalFile(path: String)
    /// No action. `reason` goes to the log.
    case ignore(reason: String)
}

/// Resolves the `href` of a link that the page sent (ADR-009, ADR-011 "Links").
public enum LinkResolver {
    public static let markdownExtensions: Set<String> = [
        "md", "markdown", "mdown", "mkd", "mkdn", "mdwn", "mdtxt", "mdtext",
    ]

    /// - Parameters:
    ///   - href: the raw attribute value.
    ///   - baseDir: the folder of the shown file, or `nil` for an unsaved buffer.
    ///   - repoRoot: the root of the git repository that contains `baseDir`, if any.
    ///     A path that starts with `/` is relative to this root, as on GitHub.
    ///     Without a repository, such a path is an absolute file system path.
    public static func resolve(href rawHref: String, baseDir: String?, repoRoot: String?) -> LinkAction {
        let href = rawHref.trimmingCharacters(in: .whitespacesAndNewlines)
        if href.isEmpty { return .ignore(reason: "empty link") }
        if href.hasPrefix("#") { return .ignore(reason: "fragment in the same document") }

        if let scheme = schemeOf(href) {
            switch scheme {
            case "http", "https":
                guard let url = URL(string: href), let host = url.host, !host.isEmpty else {
                    return .ignore(reason: "URL is not valid")
                }
                return .openExternal(url: url.absoluteString)
            case "file":
                guard let url = URL(string: href), url.host == nil || url.host == "" || url.host == "localhost" else {
                    return .ignore(reason: "file URL is not valid")
                }
                let path = url.path(percentEncoded: false)
                guard path.hasPrefix("/") else { return .ignore(reason: "file URL is not valid") }
                let fragment = url.fragment(percentEncoded: false).flatMap { $0.isEmpty ? nil : $0 }
                return local(path: standardize(path), fragment: fragment)
            default:
                return .ignore(reason: "scheme not allowed: \(scheme)")
            }
        }

        // A path without a scheme. Split off the fragment and the query.
        var pathPart = href
        var fragment: String?
        if let hash = pathPart.firstIndex(of: "#") {
            let raw = String(pathPart[pathPart.index(after: hash)...])
            fragment = raw.isEmpty ? nil : (raw.removingPercentEncoding ?? raw)
            pathPart = String(pathPart[..<hash])
        }
        if let q = pathPart.firstIndex(of: "?") { pathPart = String(pathPart[..<q]) }
        // markdown-it encodes URLs. Decode one time (ADR-011, spike finding).
        pathPart = pathPart.removingPercentEncoding ?? pathPart
        if pathPart.isEmpty { return .ignore(reason: "link has no path") }
        if pathPart.contains("\0") { return .ignore(reason: "path is not valid") }

        let absolute: String
        if pathPart.hasPrefix("/") {
            if let repoRoot {
                absolute = (repoRoot as NSString).appendingPathComponent(pathPart)
            } else {
                absolute = pathPart
            }
        } else {
            guard let baseDir else { return .ignore(reason: "relative link in an unsaved buffer") }
            absolute = (baseDir as NSString).appendingPathComponent(pathPart)
        }
        return local(path: standardize(absolute), fragment: fragment)
    }

    static func local(path: String, fragment: String?) -> LinkAction {
        let ext = (path as NSString).pathExtension.lowercased()
        if markdownExtensions.contains(ext) { return .openMarkdown(path: path, fragment: fragment) }
        return .openLocalFile(path: path)
    }

    /// Removes `.` and `..` components lexically. It does not resolve symbolic links.
    static func standardize(_ path: String) -> String {
        var out: [Substring] = []
        for c in path.split(separator: "/", omittingEmptySubsequences: true) {
            if c == "." { continue }
            if c == ".." { if !out.isEmpty { out.removeLast() }; continue }
            out.append(c)
        }
        return "/" + out.joined(separator: "/")
    }

    /// The lowercased URL scheme, or `nil` if `href` has no scheme.
    static func schemeOf(_ href: String) -> String? {
        guard let colon = href.firstIndex(of: ":") else { return nil }
        let s = href[..<colon]
        guard let first = s.first, first.isASCII, first.isLetter else { return nil }
        for ch in s where !(ch.isASCII && (ch.isLetter || ch.isNumber || ch == "+" || ch == "-" || ch == ".")) {
            return nil
        }
        return s.lowercased()
    }
}
