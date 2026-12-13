// Test harness (not the helper): loads the committed bundle in a WKWebView with
// the ADR-010 CSP and runs checks.js in the page. The process never activates.
// The default window is invisible: alpha 0, off screen, no mouse events.
// `--ci-window` (CI only) keeps the window opaque, but also off screen.
import AppKit
import WebKit

let arguments = CommandLine.arguments
let ciWindow = arguments.count == 6 && arguments[5] == "--ci-window"
guard arguments.count == (ciWindow ? 6 : 5) else {
    fatalError("usage: harness <bundleDir> <fixturesDir> <checks.js> <outDir> [--ci-window]")
}
let bundleDir = URL(fileURLWithPath: arguments[1])
let fixturesDir = URL(fileURLWithPath: arguments[2]).standardizedFileURL
let checks = try! String(contentsOfFile: arguments[3], encoding: .utf8)
let outDir = URL(fileURLWithPath: arguments[4])

func csp(blockRemote: Bool) -> String {
    let img = blockRemote ? "img-src ace-app: ace-file: data:" : "img-src ace-app: ace-file: data: https: http:"
    return ["default-src 'none'", "script-src ace-app:", "style-src ace-app: 'unsafe-inline'", img,
            "font-src ace-app: data:", "connect-src 'none'", "frame-src 'none'", "object-src 'none'",
            "base-uri 'none'", "form-action 'none'"].joined(separator: "; ")
}

final class Schemes: NSObject, WKURLSchemeHandler {
    var blockRemote = false
    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        let url = task.request.url!
        let types = ["html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
                     "css": "text/css; charset=utf-8", "png": "image/png", "svg": "image/svg+xml", "gif": "image/gif"]
        let file = url.scheme == "ace-app" ? bundleDir.appendingPathComponent(url.lastPathComponent)
                                           : URL(fileURLWithPath: url.path)
        let ext = file.pathExtension.lowercased()
        let allowed = url.scheme == "ace-app" || ["png", "svg", "gif", "jpg"].contains(ext)
        guard allowed, let data = try? Data(contentsOf: file) else {
            task.didFailWithError(URLError(.fileDoesNotExist))
            return
        }
        var headers = ["Content-Type": types[ext] ?? "application/octet-stream", "Content-Length": "\(data.count)"]
        if url.lastPathComponent == "index.html" { headers["Content-Security-Policy"] = csp(blockRemote: blockRemote) }
        task.didReceive(HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: headers)!)
        task.didReceive(data)
        task.didFinish()
    }
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

// Looks for focus and for a visible window while the checks run. The window
// data comes from the window server, not from the properties that the harness sets.
final class Watch {
    var samples = 0
    var seen = false
    var focus = Set<String>()
    var visible = Set<String>()
    private var observer: Any?

    func start(_ window: NSWindow) {
        observer = NotificationCenter.default.addObserver(
            forName: NSApplication.didBecomeActiveNotification, object: nil, queue: nil
        ) { [self] _ in focus.insert("didBecomeActive") }
        Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { [self] _ in sample(window) }
    }

    func sample(_ window: NSWindow) {
        samples += 1
        let pid = ProcessInfo.processInfo.processIdentifier
        if NSApp.isActive { focus.insert("NSApp.isActive") }
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == pid { focus.insert("frontmost application") }
        if window.isKeyWindow { focus.insert("key window") }
        if !window.ignoresMouseEvents { visible.insert("accepts mouse events") }

        var count: UInt32 = 0
        var ids = [CGDirectDisplayID](repeating: 0, count: 16)
        CGGetActiveDisplayList(16, &ids, &count)
        let displays = ids.prefix(Int(count)).map(CGDisplayBounds)
        let list = CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as? [[String: Any]] ?? []
        for info in list where (info[kCGWindowOwnerPID as String] as? Int32) == pid {
            let isHarnessWindow = (info[kCGWindowNumber as String] as? Int) == window.windowNumber
            let onscreen = info[kCGWindowIsOnscreen as String] as? Bool ?? false
            let alpha = info[kCGWindowAlpha as String] as? Double ?? 1
            let bounds = CGRect(dictionaryRepresentation: info[kCGWindowBounds as String] as! CFDictionary) ?? .infinite
            let onDisplay = displays.contains { $0.intersects(bounds) }
            if isHarnessWindow {
                seen = true
                if alpha != 0 { visible.insert("alpha \(alpha)") }
                if onDisplay { visible.insert("on a display: \(bounds)") }
            } else if onscreen && alpha != 0 && onDisplay {
                visible.insert("other window on a display: \(bounds)")
            }
        }
    }
}

final class Harness: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKScriptMessageHandlerWithReply {
    let schemes = Schemes()
    var webView: WKWebView!
    var window: NSWindow!
    var messages: [Any] = []
    var failures = 0
    var total = 0
    var modes = [false, true]
    let watch = Watch()

    func applicationDidFinishLaunching(_ notification: Notification) {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.setURLSchemeHandler(schemes, forURLScheme: "ace-app")
        configuration.setURLSchemeHandler(schemes, forURLScheme: "ace-file")
        configuration.userContentController.add(self, name: "ace")
        configuration.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "test")
        webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 800, height: 600), configuration: configuration)
        window = NSWindow(contentRect: NSRect(x: -20000, y: -20000, width: 800, height: 600),
                          styleMask: [.borderless], backing: .buffered, defer: false)
        window.contentView = webView
        if !ciWindow {
            window.alphaValue = 0
            window.ignoresMouseEvents = true
        }
        window.orderFrontRegardless()
        watch.start(window)
        DispatchQueue.main.asyncAfter(deadline: .now() + 120) {
            print("FAIL  harness timeout")
            exit(1)
        }
        loadNext()
    }

    func loadNext() {
        guard !modes.isEmpty else {
            reportWindow()
            print("\n\(total - failures)/\(total) checks passed")
            exit(failures == 0 ? 0 : 1)
        }
        schemes.blockRemote = modes.removeFirst()
        messages = []
        webView.load(URLRequest(url: URL(string: "ace-app:///index.html")!))
    }

    func report(_ name: String, _ ok: Bool, _ detail: String) {
        total += 1
        if !ok { failures += 1 }
        print("\(ok ? "PASS" : "FAIL")  \(name)  [\(detail)]")
    }

    func reportWindow() {
        watch.sample(window)
        let detail = "samples=\(watch.samples) window-seen=\(watch.seen) "
            + "focus=\(watch.focus.sorted()) visible=\(watch.visible.sorted())"
        print("\n## window: \(ciWindow ? "CI mode" : "invisible mode")")
        if ciWindow {
            // Negative control: the same detector must see this opaque window.
            report("control: the window check sees that the CI window is not transparent",
                   watch.seen && watch.visible.contains("alpha 1.0"), detail)
        } else {
            report("invisible: the app never became active or frontmost",
                   watch.samples > 1 && watch.focus.isEmpty, detail)
            report("invisible: the window is transparent, off every display and ignores the mouse",
                   watch.seen && watch.visible.isEmpty, detail)
        }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        messages.append(message.body)
        if let body = message.body as? [String: Any], body["type"] as? String == "pageReady" { run() }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        let body = message.body as! [String: Any]
        switch body["cmd"] as! String {
        case "messages":
            replyHandler(messages, nil)
        case "snapshot":
            webView.takeSnapshot(with: nil) { image, error in
                if let tiff = image?.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                   let png = rep.representation(using: .png, properties: [:]) {
                    try? png.write(to: outDir.appendingPathComponent("\(body["name"] as! String).png"))
                }
                replyHandler(true, error.map { "\($0)" })
            }
        case "resize":
            window.setContentSize(NSSize(width: body["width"] as! Double, height: body["height"] as! Double))
            replyHandler(true, nil)
        default:
            replyHandler(nil, "unknown command")
        }
    }

    func run() {
        var fixtures: [String: String] = [:]
        for file in try! FileManager.default.contentsOfDirectory(atPath: fixturesDir.path) where file.hasSuffix(".md") {
            fixtures[String(file.dropLast(3))] = try! String(contentsOf: fixturesDir.appendingPathComponent(file), encoding: .utf8)
        }
        let arguments: [String: Any] = ["fixtures": fixtures, "baseDir": fixturesDir.path, "blocked": schemes.blockRemote]
        webView.callAsyncJavaScript(checks, arguments: arguments, in: nil, in: .page) { [self] result in
            switch result {
            case .success(let value):
                print("\n## block_remote_images: \(schemes.blockRemote)")
                for row in value as! [[String: Any]] {
                    let ok = row["ok"] as! Bool
                    total += 1
                    if !ok { failures += 1 }
                    let detail = row["detail"] as? String ?? ""
                    print("\(ok ? "PASS" : "FAIL")  \(row["name"] as! String)\(detail.isEmpty ? "" : "  [\(detail)]")")
                }
            case .failure(let error):
                print("FAIL  checks.js: \(error)")
                exit(1)
            }
            loadNext()
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let harness = Harness()
app.delegate = harness
app.run()
