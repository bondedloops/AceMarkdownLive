import AceMarkdownLiveCore
import Foundation
import WebKit

private func respond(_ task: WKURLSchemeTask, url: URL, data: Data, headers: [String: String]) {
    var h = headers
    h["Content-Length"] = "\(data.count)"
    h["X-Content-Type-Options"] = "nosniff"
    h["Cache-Control"] = "no-store"
    guard let resp = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: h) else {
        task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorUnknown))
        return
    }
    task.didReceive(resp)
    task.didReceive(data)
    task.didFinish()
}

/// `ace-app:` serves the renderer files from memory (ADR-010, ADR-011).
/// `index.html` has the Content-Security-Policy header.
final class AppSchemeHandler: NSObject, WKURLSchemeHandler {
    let bundle: RendererBundle
    let csp: () -> String

    init(bundle: RendererBundle, csp: @escaping () -> String) {
        self.bundle = bundle
        self.csp = csp
    }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else {
            task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorBadURL))
            return
        }
        var name = url.path(percentEncoded: false)
        while name.hasPrefix("/") { name.removeFirst() }
        if name.isEmpty { name = "index.html" }
        guard !name.split(separator: "/").contains(".."), let data = bundle.file(name) else {
            Output.diag("ace-app: not found: \(name)")
            task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorFileDoesNotExist))
            return
        }
        var headers = ["Content-Type": MIME.type(forPath: name)]
        if name == "index.html" { headers["Content-Security-Policy"] = csp() }
        respond(task, url: url, data: data, headers: headers)
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

/// `ace-file:` serves local image files only (ADR-010). It reads the file on a background queue
/// with `LocalImage.read` (symbolic links resolved, final target checked, bounded read).
final class FileSchemeHandler: NSObject, WKURLSchemeHandler {
    /// Called on the main thread for each refused or failed request: (path, reason).
    var onRefused: ((String, String) -> Void)?
    private var stopped = Set<ObjectIdentifier>()
    private let queue = DispatchQueue(label: "ace-file", qos: .userInitiated, attributes: .concurrent)
    static let maxBytes = 64 * 1024 * 1024

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url, let path = LocalImage.path(of: url) else {
            refuse(task, path: task.request.url?.absoluteString ?? "?", reason: "URL is not valid", code: NSURLErrorBadURL)
            return
        }
        guard LocalImage.isAllowed(path: path) else {
            refuse(task, path: path, reason: LocalImage.Refusal.notImage.rawValue, code: NSURLErrorNoPermissionsToReadFile)
            return
        }
        let id = ObjectIdentifier(task)
        queue.async {
            // ADR-010: symbolic links are resolved; the checks apply to the final target; bounded read.
            let outcome = LocalImage.read(path: path, maxBytes: Self.maxBytes)
            DispatchQueue.main.async {
                if self.stopped.remove(id) != nil { return }
                switch outcome {
                case .success(let r):
                    respond(task, url: url, data: r.data, headers: ["Content-Type": MIME.type(forPath: r.resolved)])
                case .failure(let reason):
                    self.refuse(task, path: path, reason: reason.rawValue, code: NSURLErrorFileDoesNotExist)
                }
            }
        }
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {
        stopped.insert(ObjectIdentifier(task))
    }

    private func refuse(_ task: WKURLSchemeTask, path: String, reason: String, code: Int) {
        Output.diag("ace-file: refused \(path): \(reason)")
        onRefused?(path, reason)
        task.didFailWithError(NSError(domain: NSURLErrorDomain, code: code))
    }
}
