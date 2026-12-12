import AceMarkdownLiveCore
import Foundation

/// Application facts from the bundle.
enum AppInfo {
    static var version: String {
        (Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String) ?? "0.0.0-dev"
    }

    static var defaultRendererDir: URL? {
        Bundle.main.resourceURL?.appendingPathComponent("renderer", isDirectory: true)
    }
}

/// The renderer bundle, read into memory at start (ADR-007, "Upgrade while the helper runs").
final class RendererBundle {
    let directory: String
    private(set) var files: [String: Data] = [:]
    private(set) var version = ""

    var isMissing: Bool { files["index.html"] == nil }

    init(directory: URL?) {
        self.directory = directory?.path ?? "(no bundle resources)"
        guard let directory else { return }
        let fm = FileManager.default
        let root = directory.standardizedFileURL.resolvingSymlinksInPath()
        guard let e = fm.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey]) else { return }
        for case let url as URL in e {
            guard (try? url.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true else { continue }
            let full = url.standardizedFileURL.resolvingSymlinksInPath().path
            guard full.hasPrefix(root.path + "/") else { continue }
            let rel = String(full.dropFirst(root.path.count + 1))
            if let d = fm.contents(atPath: full) { files[rel] = d }
        }
        if let v = files["VERSION"], let s = String(data: v, encoding: .utf8) {
            version = s.trimmingCharacters(in: .whitespacesAndNewlines)
        }
    }

    func file(_ path: String) -> Data? { files[path] }
}
