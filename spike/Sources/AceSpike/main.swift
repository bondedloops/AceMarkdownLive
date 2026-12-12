// AceSpike: throwaway prototype for risks R-01, R-02 and R-05.
// Not production code. See spike/README.md.
//
// Protocol: JSON lines on stdin (commands) and on the saved stdout fd (events).
// stderr has diagnostics. fd 1 is connected to stderr after start (ADR-003).

import AppKit
import CoreGraphics
import Foundation
import WebKit

// MARK: - Output

var protoFD: Int32 = 1
let writeLock = NSLock()

func send(_ obj: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys]) else {
        log("cannot encode \(obj)")
        return
    }
    var line = data
    line.append(0x0A)
    writeLock.lock()
    defer { writeLock.unlock() }
    line.withUnsafeBytes { buf in
        var off = 0
        while off < buf.count {
            let n = Darwin.write(protoFD, buf.baseAddress! + off, buf.count - off)
            if n <= 0 { break }
            off += n
        }
    }
}

func log(_ s: String) {
    FileHandle.standardError.write(("AceSpike: " + s + "\n").data(using: .utf8)!)
}

// MARK: - Arguments

let args = CommandLine.arguments
if args.contains("--version") {
    print("{\"version\": \"spike\", \"protocol\": 1}")
    exit(0)
}
guard args.contains("--stdio") else {
    FileHandle.standardError.write("AceSpike starts from the test driver only (--stdio).\n".data(using: .utf8)!)
    exit(2)
}
protoFD = dup(1)
dup2(2, 1)

// MARK: - Resources (read into memory at start, ADR-007)

var resources: [String: Data] = [:]
if let webDir = Bundle.main.resourceURL?.appendingPathComponent("web"),
   let items = try? FileManager.default.contentsOfDirectory(atPath: webDir.path) {
    for name in items {
        if let d = FileManager.default.contents(atPath: webDir.appendingPathComponent(name).path) {
            resources[name] = d
        }
    }
}
log("loaded \(resources.count) resources: \(resources.keys.sorted())")

func mimeType(_ name: String) -> String {
    switch (name as NSString).pathExtension.lowercased() {
    case "html": return "text/html"
    case "js": return "text/javascript"
    case "css": return "text/css"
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

// MARK: - CSP (ADR-010)

var blockRemoteImages = false
var strictStyle = false  // spike-only variant: style-src without 'unsafe-inline'

func csp() -> String {
    let img = blockRemoteImages
        ? "img-src ace-app: ace-file: data:"
        : "img-src ace-app: ace-file: data: https: http:"
    return [
        "default-src 'none'",
        "script-src ace-app:",
        strictStyle ? "style-src ace-app:" : "style-src ace-app: 'unsafe-inline'",
        img,
        "font-src ace-app: data:",
        "connect-src 'none'",
        "frame-src 'none'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
    ].joined(separator: "; ")
}

// MARK: - Scheme handlers

final class AppSchemeHandler: NSObject, WKURLSchemeHandler {
    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else { return }
        var name = url.path
        if name.hasPrefix("/") { name.removeFirst() }
        if name.isEmpty { name = "index.html" }
        guard let data = resources[name] else {
            log("ace-app: not found \(name)")
            task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorFileDoesNotExist))
            return
        }
        var headers = ["Content-Type": mimeType(name), "Content-Length": "\(data.count)"]
        if name == "index.html" { headers["Content-Security-Policy"] = csp() }
        let resp = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: headers)!
        task.didReceive(resp)
        task.didReceive(data)
        task.didFinish()
    }
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

let allowedImageExt: Set<String> = ["png", "jpg", "jpeg", "gif", "webp", "avif", "bmp", "ico", "svg"]

final class FileSchemeHandler: NSObject, WKURLSchemeHandler {
    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else { return }
        let path = url.path  // percent-decoded
        let ext = (path as NSString).pathExtension.lowercased()
        guard allowedImageExt.contains(ext) else {
            log("ace-file: refused (not an image) \(path)")
            send(["type": "file_refused", "path": path])
            task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorNoPermissionsToReadFile))
            return
        }
        guard let data = FileManager.default.contents(atPath: path) else {
            log("ace-file: not found \(path)")
            task.didFailWithError(NSError(domain: NSURLErrorDomain, code: NSURLErrorFileDoesNotExist))
            return
        }
        let resp = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1",
                                   headerFields: ["Content-Type": mimeType(path), "Content-Length": "\(data.count)"])!
        task.didReceive(resp)
        task.didReceive(data)
        task.didFinish()
        send(["type": "file_served", "path": path, "bytes": data.count])
    }
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

// MARK: - Controller

final class Controller: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var webView: WKWebView!
    var lastRev = -1
    let parentPID = getppid()

    func applicationDidFinishLaunching(_ note: Notification) {
        let cfg = WKWebViewConfiguration()
        cfg.setURLSchemeHandler(AppSchemeHandler(), forURLScheme: "ace-app")
        cfg.setURLSchemeHandler(FileSchemeHandler(), forURLScheme: "ace-file")
        cfg.userContentController.add(self, name: "ace")
        webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 900, height: 760), configuration: cfg)
        webView.navigationDelegate = self

        window = NSWindow(contentRect: NSRect(x: 60, y: 60, width: 900, height: 760),
                          styleMask: [.titled, .closable, .resizable, .miniaturizable],
                          backing: .buffered, defer: false)
        window.title = "AceSpike Preview"
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.contentView = webView

        // Focus watchers (REQ-35): any of these is a failure for the driver.
        let nc = NotificationCenter.default
        nc.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main) { _ in
            send(["type": "focus_violation", "what": "app_became_active"])
        }
        nc.addObserver(forName: NSWindow.didBecomeKeyNotification, object: nil, queue: .main) { _ in
            send(["type": "focus_violation", "what": "window_became_key"])
        }
        nc.addObserver(forName: NSWindow.didBecomeMainNotification, object: nil, queue: .main) { _ in
            send(["type": "focus_violation", "what": "window_became_main"])
        }

        // Second protection: parent PID watch (ADR-003).
        Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            guard let self else { return }
            if getppid() != self.parentPID {
                log("parent changed, exit")
                exit(0)
            }
        }

        startStdinReader()
    }

    func startStdinReader() {
        let t = Thread {
            while let line = readLine(strippingNewline: true) {
                if line.isEmpty { continue }
                DispatchQueue.main.async { self.handle(line) }
            }
            DispatchQueue.main.async {
                log("stdin closed, exit")
                exit(0)
            }
        }
        t.name = "stdin-reader"
        t.start()
    }

    func loadPage() {
        webView.load(URLRequest(url: URL(string: "ace-app://app/index.html")!))
    }

    // MARK: Commands

    func handle(_ line: String) {
        guard let data = line.data(using: .utf8),
              let msg = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let type = msg["type"] as? String else {
            log("ignored invalid line")
            send(["type": "log", "level": "warning", "message": "invalid JSON line"])
            return
        }
        switch type {
        case "hello":
            send([
                "type": "ready", "protocol": 1, "version": "spike", "renderer_version": "spike",
                "pid": Int(getpid()),
                "bundle_path": Bundle.main.bundlePath,
                "bundle_id": Bundle.main.bundleIdentifier ?? NSNull(),
                "ats_web_content": ((Bundle.main.object(forInfoDictionaryKey: "NSAppTransportSecurity") as? [String: Any])?["NSAllowsArbitraryLoadsInWebContent"] as? Bool) ?? false,
                "activation_policy": activationPolicyName(),
            ])
        case "config":
            blockRemoteImages = (msg["block_remote_images"] as? Bool) ?? false
            strictStyle = (msg["spike_strict_style"] as? Bool) ?? false
            loadPage()
        case "show":
            // Show without activation: the app stays inactive, the window does not become key.
            window.orderFrontRegardless()
            send(["type": "shown"])
        case "hide":
            window.orderOut(nil)
            send(["type": "hidden"])
        case "state":
            send(stateDict(id: msg["id"]))
        case "render":
            let rev = (msg["rev"] as? Int) ?? 0
            if rev <= lastRev {
                send(["type": "log", "level": "info", "message": "stale rev \(rev)"])
                return
            }
            lastRev = rev
            let t0 = Date()
            webView.callAsyncJavaScript("return await window.aceRender(payload)",
                                        arguments: ["payload": msg], in: nil, in: .page) { result in
                var out: [String: Any] = ["type": "rendered", "rev": rev,
                                          "ms": Int(Date().timeIntervalSince(t0) * 1000)]
                switch result {
                case .success(let v):
                    out["result"] = Self.parseJSONString(v)
                case .failure(let e):
                    out["js_error"] = "\(e)"
                }
                send(out)
            }
        case "probe":
            let id = msg["id"] ?? NSNull()
            let js = (msg["js"] as? String) ?? "return null"
            webView.callAsyncJavaScript(js, arguments: [:], in: nil, in: .page) { result in
                var out: [String: Any] = ["type": "probe_result", "id": id]
                switch result {
                case .success(let v): out["result"] = Self.parseJSONString(v)
                case .failure(let e): out["js_error"] = "\(e)"
                }
                send(out)
            }
        case "snapshot":
            let path = (msg["path"] as? String) ?? "/dev/null"
            webView.takeSnapshot(with: nil) { image, error in
                guard let image,
                      let tiff = image.tiffRepresentation,
                      let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]) else {
                    send(["type": "snapshot", "path": path, "ok": false, "error": "\(String(describing: error))"])
                    return
                }
                do {
                    try png.write(to: URL(fileURLWithPath: path))
                    send(["type": "snapshot", "path": path, "ok": true,
                          "width": rep.pixelsWide, "height": rep.pixelsHigh, "bytes": png.count])
                } catch {
                    send(["type": "snapshot", "path": path, "ok": false, "error": "\(error)"])
                }
            }
        case "activate_control":
            // Positive control for the focus detector. The real helper never does this.
            NSApp.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) {
                send(self.stateDict(id: msg["id"]))
            }
        case "quit":
            exit(0)
        default:
            send(["type": "log", "level": "info", "message": "unknown type \(type)"])
        }
    }

    static func parseJSONString(_ v: Any?) -> Any {
        if let s = v as? String, let d = s.data(using: .utf8),
           let o = try? JSONSerialization.jsonObject(with: d, options: [.fragmentsAllowed]) {
            return o
        }
        if let v, JSONSerialization.isValidJSONObject([v]) { return v }
        return "\(String(describing: v))"
    }

    func activationPolicyName() -> String {
        switch NSApp.activationPolicy() {
        case .regular: return "regular"
        case .accessory: return "accessory"
        case .prohibited: return "prohibited"
        @unknown default: return "unknown"
        }
    }

    func stateDict(id: Any?) -> [String: Any] {
        let front = NSWorkspace.shared.frontmostApplication
        let me = getpid()
        // On-screen windows of this process (bounds and owner need no permission).
        var onScreen: [[String: Any]] = []
        if let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] {
            for w in list where (w[kCGWindowOwnerPID as String] as? Int32) == me {
                onScreen.append([
                    "number": w[kCGWindowNumber as String] ?? 0,
                    "layer": w[kCGWindowLayer as String] ?? 0,
                    "bounds": w[kCGWindowBounds as String] ?? [:],
                    "name_present": w[kCGWindowName as String] != nil,
                ])
            }
        }
        return [
            "type": "state", "id": id ?? NSNull(),
            "pid": Int(me),
            "is_active": NSApp.isActive,
            "is_key_window": window.isKeyWindow,
            "is_main_window": window.isMainWindow,
            "key_window_exists": NSApp.keyWindow != nil,
            "window_visible": window.isVisible,
            "window_occlusion_visible": window.occlusionState.contains(.visible),
            "window_number": window.windowNumber,
            "on_screen_windows": onScreen,
            "activation_policy": activationPolicyName(),
            "frontmost_bundle_id": front?.bundleIdentifier ?? NSNull(),
            "frontmost_pid": Int(front?.processIdentifier ?? -1),
            "frontmost_is_self": front?.processIdentifier == me,
        ]
    }

    // MARK: Window

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        window.orderOut(nil)
        send(["type": "closed"])
        return false
    }

    // MARK: Navigation

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        send(["type": "page_loaded", "url": webView.url?.absoluteString ?? "", "block_remote_images": blockRemoteImages, "csp": csp()])
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        send(["type": "error", "code": "nav_failed", "message": "\(error)", "fatal": false])
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        send(["type": "error", "code": "nav_failed", "message": "\(error)", "fatal": false])
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.targetFrame?.isMainFrame == true, action.request.url?.scheme != "ace-app" {
            send(["type": "log", "level": "info", "message": "blocked navigation to \(action.request.url?.absoluteString ?? "")"])
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        send(["type": "error", "code": "web_process_terminated", "message": "web content process stopped", "fatal": false])
    }

    // MARK: JS -> native

    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) {
        send(["type": "js", "body": Self.parseJSONString(message.body)])
    }
}

// MARK: - Main

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let controller = Controller()
app.delegate = controller
app.run()
