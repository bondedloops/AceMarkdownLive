import AceMarkdownLiveCore
import AppKit
import WebKit

/// The application controller: protocol commands, window, web view, page messages.
/// All methods run on the main thread.
final class Controller: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate,
    WKUIDelegate, WKScriptMessageHandler
{
    let options: Options
    let renderer: RendererBundle
    var window: NSWindow!
    var webView: WKWebView!
    let fileHandler = FileSchemeHandler()

    // Protocol state.
    var revGate = RevisionGate()
    var configured = false
    var blockRemoteImages = false
    var position: PreviewPosition = .free
    var lastRender: [String: Any]?
    var lastViewId: Int?
    var lastBaseDir: String?
    var lastLine: Double?
    var lastForwardedRev = Int.min

    // Page state.
    var pageNavigation: WKNavigation?
    var pageCommitted = false
    var pageReady = false
    var pageWatchdog: Timer?
    /// The current page load has ended (`didFinish` or `didFail`). See `startPageWatchdog`.
    var pageLoadEnded = false
    /// The watchdog time has ended, but the page load has not. The report waits for the end of the load.
    var pageWatchdogDue = false
    /// The last error that the page reported (see the error capture script in makeWindow).
    var lastPageError: String?

    // Lifecycle.
    let parentPID = getppid()

    // Window placement (ADR-008).
    /// User defaults key of the free frame (REQ-61).
    let frameKey: String
    let attachedWidthKey: String
    var attachTimer: Timer?
    var ancestors: [pid_t] = []
    var attachTargetOverride: pid_t?
    var programmaticFrame = false

    init(options: Options) {
        self.options = options
        let dir = options.rendererDir.map { URL(fileURLWithPath: $0, isDirectory: true) } ?? AppInfo.defaultRendererDir
        renderer = RendererBundle(directory: dir)
        // Tests use other keys. Thus, a test run does not change the frame that the user saved.
        frameKey = "FreeFrame." + (options.frameName ?? (options.testHooks ? "test" : "main"))
        attachedWidthKey = options.testHooks ? "AttachedWidth.test" : "AttachedWidth"
        super.init()
    }

    // MARK: - Start

    func applicationDidFinishLaunching(_ note: Notification) {
        Output.diag("AceMarkdownLive Preview \(AppInfo.version), protocol \(AceProtocol.version), pid \(getpid()), "
                    + "renderer \(renderer.isMissing ? "MISSING" : renderer.version) (\(renderer.files.count) files from \(renderer.directory))")
        ancestors = WindowAttach.ancestorPIDs()
        makeWindow()
        observeFocus()
        // Second protection: the parent process ID (ADR-003, "Helper lifecycle").
        Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            guard let self else { return }
            if getppid() != self.parentPID {
                Output.diag("parent process changed (\(self.parentPID) -> \(getppid())), exit")
                self.terminate(code: 0)
            }
        }
        startStdinReader()
    }

    func makeWindow() {
        let cfg = WKWebViewConfiguration()
        let appHandler = AppSchemeHandler(bundle: renderer) { [weak self] in
            ContentSecurityPolicy.header(blockRemoteImages: self?.blockRemoteImages ?? false)
        }
        cfg.setURLSchemeHandler(appHandler, forURLScheme: "ace-app")
        cfg.setURLSchemeHandler(fileHandler, forURLScheme: "ace-file")
        cfg.userContentController.add(self, name: "ace")
        cfg.websiteDataStore = .nonPersistent()
        // Error capture before the page scripts run (ADR-011 watchdog). A native user script is not
        // subject to the page CSP. A page script that fails while it loads cannot report its error itself.
        let errorCapture = """
        window.addEventListener('error', function (e) {
          try { window.webkit.messageHandlers.ace.postMessage({ type: 'error', message: String(e.message) }); } catch (x) {}
        });
        """
        cfg.userContentController.addUserScript(
            WKUserScript(source: errorCapture, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        if options.testHooks {
            // Records CSP violations for the tests. Native user scripts are not subject to the page CSP.
            let js = """
            window.__aceTest = { violations: [] };
            document.addEventListener('securitypolicyviolation', function (e) {
              window.__aceTest.violations.push({ directive: e.effectiveDirective, blocked: e.blockedURI,
                                                 sample: (e.sample || '').slice(0, 60) });
            });
            """
            cfg.userContentController.addUserScript(
                WKUserScript(source: js, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        fileHandler.onRefused = { [weak self] path, reason in
            guard let self else { return }
            if self.options.testHooks { Output.send(["type": "test_file_refused", "path": path, "reason": reason]) }
        }
        webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 900, height: 800), configuration: cfg)
        if options.testInvisible {
            // The invisible window is not on a screen. Without this, WebKit can stop rendering updates for
            // an occluded window. Private WebKit property: set it only if it exists (tests only).
            let setter = NSSelectorFromString("_setWindowOcclusionDetectionEnabled:")
            if webView.responds(to: setter) {
                // Direct call of the setter. KVC with the key "_windowOcclusionDetectionEnabled" looks for
                // "set_windowOcclusionDetectionEnabled:" and raises an exception (found on CI).
                typealias SetBool = @convention(c) (AnyObject, Selector, Bool) -> Void
                unsafeBitCast(webView.method(for: setter), to: SetBool.self)(webView, setter, false)
            }
        }
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        webView.allowsMagnification = true

        let previewWindow = PreviewWindow(contentRect: NSRect(x: 0, y: 0, width: 900, height: 800),
                                          styleMask: [.titled, .closable, .resizable, .miniaturizable],
                                          backing: .buffered, defer: false)
        if options.testInvisible { previewWindow.makeInvisible() }
        window = previewWindow
        window.title = "AceMarkdownLive Preview"
        window.isReleasedWhenClosed = false
        window.hidesOnDeactivate = false
        window.collectionBehavior = options.testInvisible
            ? [.transient, .ignoresCycle, .fullScreenAuxiliary]
            : [.managed, .participatesInCycle, .fullScreenAuxiliary]
        window.delegate = self
        window.contentView = webView
        window.minSize = NSSize(width: Placement.minWidth, height: Placement.minHeight)
        restoreFreeFrame()
        NSApp.mainMenu = makeMenu()
    }

    /// A small menu, so that the standard key equivalents (copy, select all, close) operate.
    func makeMenu() -> NSMenu {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Hide Preview", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        return main
    }

    /// Focus watch (ADR-007, REQ-35). A focus change goes to stderr. With test hooks, also to stdout.
    func observeFocus() {
        let nc = NotificationCenter.default
        let events: [(Notification.Name, String)] = [
            (NSApplication.didBecomeActiveNotification, "app_became_active"),
            (NSWindow.didBecomeKeyNotification, "window_became_key"),
            (NSWindow.didBecomeMainNotification, "window_became_main"),
        ]
        for (name, what) in events {
            nc.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                Output.diag("focus: \(what)")
                if self?.options.testHooks == true { Output.send(["type": "test_focus_event", "what": what]) }
            }
        }
    }

    func startStdinReader() {
        let t = Thread { [weak self] in
            while let line = readLine(strippingNewline: true) {
                if line.isEmpty { continue }
                DispatchQueue.main.async { self?.handle(line) }
            }
            DispatchQueue.main.async {
                Output.diag("stdin closed, exit")
                self?.terminate(code: 0)
            }
        }
        t.name = "stdin-reader"
        t.qualityOfService = .userInteractive
        t.start()
    }

    func terminate(code: Int32) {
        if window != nil, configured { saveFreeFrame() }
        UserDefaults.standard.synchronize()
        exit(code)
    }

    // MARK: - Commands from the package (ADR-003)

    func handle(_ line: String) {
        guard let data = line.data(using: .utf8),
              let msg = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            Output.log("warning", "ignored a line that is not a JSON object (\(line.utf8.count) bytes)")
            return
        }
        guard let type = msg["type"] as? String else {
            Output.log("warning", "ignored a message without a type")
            return
        }
        switch type {
        case "hello": hello(msg)
        case "config": config(msg)
        case "render": render(msg)
        case "scroll": scroll(msg)
        case "show": show()
        case "hide": hide()
        case "quit":
            Output.diag("quit")
            terminate(code: 0)
        default:
            if options.testHooks, type.hasPrefix("test_") {
                testHook(type, msg)
            } else {
                Output.log("info", "ignored unknown message type: \(type)")
            }
        }
    }

    func hello(_ msg: [String: Any]) {
        Output.send([
            "type": "ready",
            "protocol": AceProtocol.version,
            "version": AppInfo.version,
            "renderer_version": renderer.version,
        ])
        let theirs = jsonInt(msg["protocol"])
        if theirs != AceProtocol.version {
            Output.log("warning", "protocol mismatch: package \(theirs.map(String.init) ?? "?"), helper \(AceProtocol.version)")
        }
        if renderer.isMissing {
            Output.send([
                "type": "error", "code": "renderer_missing", "fatal": true,
                "message": "AceMarkdownLive: The preview helper is damaged: the renderer files are missing (\(renderer.directory)). To install the helper again, run this command in Terminal: curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash",
            ])
            Output.diag("renderer missing in \(renderer.directory), exit")
            terminate(code: 3)
        }
    }

    func config(_ msg: [String: Any]) {
        let raw = msg["preview_position"] as? String ?? "free"
        let pos = PreviewPosition(rawValue: raw) ?? {
            Output.log("warning", "unknown preview_position \(raw), using free")
            return .free
        }()
        let block = (msg["block_remote_images"] as? Bool) ?? false
        let reload = !configured || block != blockRemoteImages
        configured = true
        blockRemoteImages = block
        applyPosition(pos)
        if reload { loadPage() }
    }

    func render(_ msg: [String: Any]) {
        guard let rev = jsonInt(msg["rev"]) else {
            Output.log("warning", "ignored render without an integer rev")
            return
        }
        guard revGate.accept(rev) else {
            Output.log("debug", "ignored stale render rev \(rev) (last \(revGate.last ?? -1))")
            return
        }
        lastRender = msg
        lastViewId = jsonInt(msg["view_id"])
        lastBaseDir = msg["base_dir"] as? String
        if let line = jsonDouble(msg["line"]) { lastLine = line }
        let title = (msg["title"] as? String) ?? ""
        window.title = title.isEmpty ? "AceMarkdownLive Preview" : "\(title) — AceMarkdownLive Preview"
        if !configured {
            configured = true
            loadPage()
        }
        if pageReady { callRender(msg, line: jsonDouble(msg["line"])) }
    }

    func scroll(_ msg: [String: Any]) {
        guard let line = jsonDouble(msg["line"]) else { return }
        let viewId = jsonInt(msg["view_id"])
        guard viewId == lastViewId else {
            Output.log("debug", "ignored scroll for view \(viewId ?? -1); the preview shows view \(lastViewId ?? -1)")
            return
        }
        lastLine = line
        guard pageReady else { return }
        webView.callAsyncJavaScript("window.AceRenderer.scrollToLine(line)", arguments: ["line": line],
                                    in: nil, in: .page) { result in
            if case .failure(let e) = result { Output.log("warning", "scrollToLine failed: \(e.localizedDescription)") }
        }
    }

    func show() {
        if position.attachSide != nil { updateAttachedFrame() }
        // Show without activation: the app stays inactive and the window does not become key (REQ-35).
        // Invisible test mode: order to the back, never over the windows of other applications.
        if options.testInvisible { window.orderBack(nil) } else { window.orderFrontRegardless() }
        updateAttachTimer()
    }

    func hide() {
        window.orderOut(nil)
        updateAttachTimer()
    }

    // MARK: - Page (ADR-011)

    func loadPage() {
        pageReady = false
        pageCommitted = false
        pageLoadEnded = false
        pageWatchdogDue = false
        lastPageError = nil
        var req = URLRequest(url: URL(string: AceProtocol.pageURL)!)
        req.cachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        pageNavigation = webView.load(req)
        startPageWatchdog()
    }

    /// pageReady watchdog (ADR-003 "Errors", ADR-011). If the page does not send `pageReady` in
    /// `options.pageReadyTimeout` seconds, the helper sends one non-fatal `error` with the code
    /// `page_not_ready` and the last page error. It does not stop: a later `pageReady` still operates.
    /// If the page load has not ended when the time ends, the helper waits for the end of the load
    /// (`didFinish` or `didFail`), so that the report has the page errors of the load. A load that does
    /// not end gets the report after `pageLoadGrace` more seconds.
    /// The longest wait for the end of the page load after the watchdog time (seconds). It does not
    /// depend on `pageReadyTimeout`: a short test time must not also cut the wait for the load.
    static let pageLoadGrace: TimeInterval = 5

    func startPageWatchdog() {
        pageWatchdog?.invalidate()
        let nav = pageNavigation
        pageWatchdog = Timer.scheduledTimer(withTimeInterval: options.pageReadyTimeout, repeats: false) { [weak self] _ in
            guard let self, !self.pageReady, self.pageNavigation === nav else { return }
            if self.pageLoadEnded {
                self.reportPageNotReady()
                return
            }
            self.pageWatchdogDue = true
            Output.diag("page watchdog: time ended; waiting for the end of the page load")
            self.pageWatchdog = Timer.scheduledTimer(withTimeInterval: Self.pageLoadGrace,
                                                     repeats: false) { [weak self] _ in
                guard let self, self.pageNavigation === nav else { return }
                self.reportPageNotReady()
            }
        }
    }

    /// Sends the `page_not_ready` error one time for the current page load, if `pageReady` did not arrive.
    func reportPageNotReady() {
        pageWatchdog?.invalidate()
        pageWatchdog = nil
        pageWatchdogDue = false
        guard !pageReady else { return }
        let detail = lastPageError.map { " Last page error: \($0)" } ?? " No page error was reported."
        Output.send(["type": "error", "code": "page_not_ready", "fatal": false,
                     "message": "AceMarkdownLive: The preview page did not start in \(options.pageReadyTimeout) s."
                         + detail])
        Output.diag("page watchdog: no pageReady after \(options.pageReadyTimeout) s")
    }

    /// The current page load has ended. A due watchdog report is sent now (see `startPageWatchdog`).
    func pageLoadDidEnd(_ navigation: WKNavigation?) {
        guard navigation === pageNavigation else { return }
        pageLoadEnded = true
        if pageWatchdogDue { reportPageNotReady() }
    }

    func callRender(_ msg: [String: Any], line: Double?) {
        let payload: [String: Any] = [
            "rev": jsonInt(msg["rev"]) ?? 0,
            "viewId": jsonInt(msg["view_id"]) ?? 0,
            "text": (msg["text"] as? String) ?? "",
            "baseDir": (msg["base_dir"] as? String).map { $0 as Any } ?? NSNull(),
            // ADR-011: an image path that starts with "/" is relative to the repository root (as links, ADR-009).
            "repoRoot": repoRoot(of: msg["base_dir"] as? String).map { $0 as Any } ?? NSNull(),
            "line": line.map { $0 as Any } ?? NSNull(),
        ]
        webView.callAsyncJavaScript("return await window.AceRenderer.render(p)", arguments: ["p": payload],
                                    in: nil, in: .page) { result in
            if case .failure(let e) = result {
                Output.log("warning", "render call failed: \(e.localizedDescription)")
            }
        }
    }

    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) {
        // Accept messages only from the main frame of our page.
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.protocol == "ace-app" else {
            Output.diag("ignored a page message from another origin")
            return
        }
        var body = message.body as? [String: Any]
        if body == nil, let s = message.body as? String, let d = s.data(using: .utf8) {
            body = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any]
        }
        guard let body, let type = body["type"] as? String else {
            Output.diag("ignored a page message without a type")
            return
        }
        switch type {
        case "pageReady":
            guard pageCommitted else {
                Output.diag("ignored pageReady from an old page")
                return
            }
            pageReady = true
            pageWatchdog?.invalidate()
            pageWatchdogDue = false
            Output.diag("page ready (renderer \(body["version"] as? String ?? "?"))")
            if options.testHooks {
                Output.send(["type": "test_page_ready", "version": body["version"] as? String ?? "",
                             "csp": ContentSecurityPolicy.header(blockRemoteImages: blockRemoteImages)])
            }
            // Apply the last render and the last scroll again (ADR-010, block_remote_images change).
            if let lastRender { callRender(lastRender, line: lastLine) }
        case "rendered":
            guard let rev = jsonInt(body["rev"]) else { return }
            if rev > lastForwardedRev {
                lastForwardedRev = rev
                var out: [String: Any] = ["type": "rendered", "rev": rev,
                                          "view_id": jsonInt(body["viewId"]) ?? lastViewId ?? 0,
                                          "ms": jsonInt(body["ms"]) ?? Int(jsonDouble(body["ms"]) ?? 0)]
                // ADR-011: the page could not render this rev. The package gets the flag unchanged.
                if body["error"] as? Bool == true { out["error"] = true }
                Output.send(out)
            }
        case "scroll":
            guard let line = jsonDouble(body["line"]) else { return }
            let viewId = jsonInt(body["viewId"]) ?? lastViewId ?? 0
            if viewId == lastViewId { lastLine = line }
            Output.send(["type": "scroll", "view_id": viewId, "line": line])
        case "link":
            handleLink(href: body["href"] as? String ?? "", viewId: jsonInt(body["viewId"]))
        case "log":
            Output.diag("page \(body["level"] as? String ?? "info"): \(body["message"] as? String ?? "")")
        case "error":
            let text = body["message"] as? String ?? ""
            lastPageError = text
            Output.log("warning", "renderer error: \(text)")
        default:
            Output.diag("ignored page message type \(type)")
        }
    }

    // MARK: - Links (ADR-009)

    func handleLink(href: String, viewId: Int?) {
        if let viewId, viewId != lastViewId {
            Output.diag("ignored link from view \(viewId); the preview shows view \(lastViewId ?? -1)")
            return
        }
        let action = LinkResolver.resolve(href: href, baseDir: lastBaseDir, repoRoot: repoRoot(of: lastBaseDir))
        switch action {
        case .openMarkdown(let path, let fragment):
            Output.send(["type": "open", "path": path, "fragment": fragment.map { $0 as Any } ?? NSNull(),
                         "view_id": lastViewId ?? 0])
        case .openExternal(let s):
            guard let url = URL(string: s) else { return }
            external(action: "open_url", target: s) { NSWorkspace.shared.open(url) }
        case .openLocalFile(let path):
            let url = URL(fileURLWithPath: path)
            guard FileManager.default.fileExists(atPath: path) else {
                Output.log("info", "link target not found: \(path)")
                return
            }
            if Self.isSafeToOpen(url) {
                external(action: "open_file", target: path) { NSWorkspace.shared.open(url) }
            } else {
                external(action: "reveal_file", target: path) { NSWorkspace.shared.activateFileViewerSelecting([url]) }
            }
        case .ignore(let reason):
            Output.diag("link ignored (\(reason)): \(href)")
        }
    }

    /// With test hooks, report the action and do not do it. Tests must not open a browser.
    func external(action: String, target: String, _ perform: () -> Void) {
        if options.testHooks {
            Output.send(["type": "test_external", "action": action, "target": target])
        } else {
            perform()
        }
    }

    /// A local file opens with its default application only if its extension is on the allowlist
    /// (`SafeOpen`, ADR-009). All other files, folders, packages and executables are shown in Finder.
    static func isSafeToOpen(_ url: URL) -> Bool {
        let resolved = url.resolvingSymlinksInPath()
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .isPackageKey]
        guard let rv = try? resolved.resourceValues(forKeys: keys) else { return false }
        // Both names must be on the allowlist: the name in the link and the final target.
        return SafeOpen.canOpen(path: url.path, isRegularFile: rv.isRegularFile == true, isPackage: rv.isPackage == true,
                                isExecutable: FileManager.default.isExecutableFile(atPath: resolved.path))
            && SafeOpen.canOpen(path: resolved.path, isRegularFile: rv.isRegularFile == true,
                                isPackage: rv.isPackage == true,
                                isExecutable: FileManager.default.isExecutableFile(atPath: resolved.path))
    }

    /// The root of the git repository that contains `dir` (a folder with `.git`), or `nil`.
    func repoRoot(of dir: String?) -> String? {
        guard var d = dir else { return nil }
        let fm = FileManager.default
        for _ in 0..<64 {
            if fm.fileExists(atPath: (d as NSString).appendingPathComponent(".git")) { return d }
            let parent = (d as NSString).deletingLastPathComponent
            if parent == d || parent.isEmpty { return nil }
            d = parent
        }
        return nil
    }

    // MARK: - Navigation guard (ADR-011: second protection)

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        let isPage = url.scheme == "ace-app" && url.path(percentEncoded: false) == "/index.html"
        if action.targetFrame?.isMainFrame == true, isPage {
            return decisionHandler(.allow)
        }
        decisionHandler(.cancel)
        Output.diag("blocked navigation to \(url.absoluteString) (type \(action.navigationType.rawValue))")
        if options.testHooks {
            Output.send(["type": "test_navigation_blocked", "url": url.absoluteString,
                         "link_activated": action.navigationType == .linkActivated])
        }
        // A real click on a link that the page did not intercept: apply the link rules.
        if action.navigationType == .linkActivated, url.scheme == "http" || url.scheme == "https" {
            handleLink(href: url.absoluteString, viewId: nil)
        }
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if action.navigationType == .linkActivated, let url = action.request.url {
            handleLink(href: url.absoluteString, viewId: nil)
        }
        return nil
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        if navigation === pageNavigation { pageCommitted = true }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        pageLoadDidEnd(navigation)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        pageLoadDidEnd(navigation)
        Output.send(["type": "error", "code": "page_load_failed", "message": error.localizedDescription, "fatal": false])
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        pageLoadDidEnd(navigation)
        Output.send(["type": "error", "code": "page_load_failed", "message": error.localizedDescription, "fatal": false])
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        Output.log("warning", "the web content process stopped; loading the page again")
        loadPage()
    }

    // MARK: - Window (ADR-008)

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        hide()
        Output.send(["type": "closed"])
        return false
    }

    func windowDidResize(_ notification: Notification) {
        if position.attachSide != nil, !programmaticFrame, !options.testInvisible {
            UserDefaults.standard.set(Double(window.frame.width), forKey: attachedWidthKey)
        }
        saveFreeFrame()
    }

    func windowDidMove(_ notification: Notification) { saveFreeFrame() }

    /// Saves the free frame at once (REQ-61). The AppKit autosave can be late, and `quit` stops at once.
    func saveFreeFrame() {
        if position == .free, !programmaticFrame, !options.testInvisible {
            UserDefaults.standard.set(NSStringFromRect(window.frame), forKey: frameKey)
        }
    }

    /// Restores the saved free frame. If the frame is not on a screen now, the window is centered.
    /// The helper does not use the AppKit frame autosave: AppKit moves a restored frame to another
    /// screen when the screen configuration is different (found in the tests with two displays).
    func restoreFreeFrame() {
        programmaticFrame = true
        defer { programmaticFrame = false }
        if let s = UserDefaults.standard.string(forKey: frameKey) {
            let r = NSRectFromString(s)
            let visible = NSScreen.screens.contains { scr in
                let i = scr.frame.intersection(r)
                return !i.isNull && i.width >= 80 && i.height >= 80
            }
            if r.width >= Placement.minWidth, r.height >= Placement.minHeight, visible {
                window.setFrame(r, display: false)
                return
            }
        }
        window.center()
    }

    func applyPosition(_ p: PreviewPosition) {
        let old = position
        position = p
        if p == old { if p.attachSide != nil { updateAttachedFrame() }; return }
        if p == .free {
            restoreFreeFrame()
        } else {
            if old == .free { saveFreeFrame() }
            updateAttachedFrame()
        }
        updateAttachTimer()
    }

    func updateAttachTimer() {
        let need = position.attachSide != nil && window.isVisible
        if need, attachTimer == nil {
            attachTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in
                self?.updateAttachedFrame()
            }
        } else if !need {
            attachTimer?.invalidate()
            attachTimer = nil
        }
    }

    func updateAttachedFrame() {
        guard let side = position.attachSide else { return }
        let pids = attachTargetOverride.map { [$0] } ?? ancestors
        guard let target = WindowAttach.targetFrame(pids: pids, allowNameFallback: attachTargetOverride == nil),
              let (screens, primaryHeight) = WindowAttach.screensCG() else { return }
        let saved = UserDefaults.standard.double(forKey: attachedWidthKey)
        let width = CGFloat(saved > 0 ? saved : 600)
        let cg = Placement.attachedFrame(target: target, side: side, preferredWidth: width, screens: screens)
        let ns = Placement.flip(cg, primaryHeight: primaryHeight)
        if Placement.differs(window.frame, ns) {
            programmaticFrame = true
            window.setFrame(ns, display: true)
            programmaticFrame = false
        }
    }

    // MARK: - Test hooks (only with --test-hooks; see helper/scripts/test_helper.py)

    func testHook(_ type: String, _ msg: [String: Any]) {
        let id = msg["id"] ?? NSNull()
        switch type {
        case "test_state":
            var s = stateDict()
            s["id"] = id
            Output.send(s)
        case "test_eval":
            let js = (msg["js"] as? String) ?? "return null"
            webView.callAsyncJavaScript(js, arguments: [:], in: nil, in: .page) { result in
                var out: [String: Any] = ["type": "test_eval_result", "id": id]
                switch result {
                case .success(let v): out["result"] = Self.jsonValue(v)
                case .failure(let e): out["js_error"] = "\(e)"
                }
                Output.send(out)
            }
        case "test_snapshot":
            let path = (msg["path"] as? String) ?? "/dev/null"
            webView.takeSnapshot(with: nil) { image, error in
                guard let image, let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]),
                      (try? png.write(to: URL(fileURLWithPath: path))) != nil else {
                    Output.send(["type": "test_snapshot", "path": path, "ok": false,
                                 "error": error.map { "\($0)" } ?? "no image"])
                    return
                }
                Output.send(["type": "test_snapshot", "path": path, "ok": true,
                             "width": rep.pixelsWide, "height": rep.pixelsHigh])
            }
        case "test_activate_control":
            // Positive control for the focus detector (D-25). The product never activates itself.
            if options.testInvisible {
                // The invisible test mode never activates the helper (architecture section 6.1).
                var s = stateDict()
                s["id"] = id
                s["refused"] = "invisible test mode"
                Output.send(s)
                return
            }
            let previous = NSWorkspace.shared.frontmostApplication
            NSApp.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
                var s = self.stateDict()
                s["id"] = id
                s["previous_frontmost"] = previous?.bundleIdentifier ?? NSNull()
                Output.send(s)
                // Give the focus back to the application that had it.
                NSApp.deactivate()
                if let previous, previous.processIdentifier != getpid() { previous.activate() }
            }
        case "test_set_frame":
            let r = NSRect(x: jsonDouble(msg["x"]) ?? 100, y: jsonDouble(msg["y"]) ?? 100,
                           width: jsonDouble(msg["w"]) ?? 600, height: jsonDouble(msg["h"]) ?? 500)
            window.setFrame(r, display: true)
            var s = stateDict()
            s["id"] = id
            Output.send(s)
        case "test_attach_target":
            attachTargetOverride = jsonInt(msg["pid"]).map { pid_t($0) }
            updateAttachedFrame()
        case "test_close_window":
            if window.delegate?.windowShouldClose?(window) ?? true { window.orderOut(nil) }
        case "test_stray_output":
            // A library that writes to stdout must not corrupt the protocol (fd 1 guard).
            print("STRAY print() output from the helper")
            fflush(stdout)
            FileHandle.standardOutput.write(Data("STRAY write to fd 1\n".utf8))
            Output.send(["type": "test_stray_done", "id": id])
        default:
            Output.log("info", "ignored unknown test hook: \(type)")
        }
    }

    static func jsonValue(_ v: Any?) -> Any {
        if let s = v as? String, let d = s.data(using: .utf8),
           let o = try? JSONSerialization.jsonObject(with: d, options: [.fragmentsAllowed]) { return o }
        if let v, JSONSerialization.isValidJSONObject([v]) { return v }
        return v.map { "\($0)" } ?? NSNull()
    }

    func stateDict() -> [String: Any] {
        let me = getpid()
        let front = NSWorkspace.shared.frontmostApplication
        var onScreen: [[String: Any]] = []
        if let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] {
            for w in list where (w[kCGWindowOwnerPID as String] as? Int32) == me {
                onScreen.append(["layer": w[kCGWindowLayer as String] ?? 0, "bounds": w[kCGWindowBounds as String] ?? [:]])
            }
        }
        let f = window.frame
        var cg: [String: Any] = [:]
        var screens: [[String: Any]] = []
        var primaryHeight: Double = 0
        if let (scr, h) = WindowAttach.screensCG() {
            let r = Placement.flip(f, primaryHeight: h)
            cg = ["x": r.minX, "y": r.minY, "w": r.width, "h": r.height]
            screens = scr.map { ["x": $0.minX, "y": $0.minY, "w": $0.width, "h": $0.height] }
            primaryHeight = Double(h)
        }
        return [
            "type": "test_state",
            "pid": Int(me),
            "is_active": NSApp.isActive,
            "is_key_window": window.isKeyWindow,
            "is_main_window": window.isMainWindow,
            "window_visible": window.isVisible,
            "invisible_mode": options.testInvisible,
            "alpha": Double(window.alphaValue),
            "ignores_mouse_events": window.ignoresMouseEvents,
            "on_screen_windows": onScreen,
            "frame": ["x": f.minX, "y": f.minY, "w": f.width, "h": f.height],
            "frame_cg": cg,
            "screens_cg": screens,
            "primary_height": primaryHeight,
            "activation_policy": NSApp.activationPolicy() == .accessory ? "accessory" : "\(NSApp.activationPolicy().rawValue)",
            "frontmost_bundle_id": front?.bundleIdentifier ?? NSNull(),
            "frontmost_is_self": front?.processIdentifier == me,
            "page_ready": pageReady,
            "url": webView.url?.absoluteString ?? NSNull(),
            "bundle_path": Bundle.main.bundlePath,
            "bundle_id": Bundle.main.bundleIdentifier ?? NSNull(),
            "position": position.rawValue,
            "block_remote_images": blockRemoteImages,
        ]
    }
}

/// The preview window. In the invisible test mode (`--test-invisible`, architecture section 6.1), the
/// window is transparent, ignores the mouse, and keeps its frame off all screens. Each frame change keeps
/// the size and moves the origin off the screens. The product does not use this mode.
final class PreviewWindow: NSWindow {
    private(set) var invisible = false

    func makeInvisible() {
        invisible = true
        alphaValue = 0
        ignoresMouseEvents = true
        hasShadow = false
        super.setFrame(Self.offScreen(frame.size), display: false)
    }

    /// A frame that does not intersect a screen: right of and above the union of all screens.
    static func offScreen(_ size: NSSize) -> NSRect {
        let union = NSScreen.screens.reduce(NSRect.zero) { $0.union($1.frame) }
        return NSRect(x: union.maxX + 2000, y: union.maxY + 2000, width: size.width, height: size.height)
    }

    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect {
        invisible ? frameRect : super.constrainFrameRect(frameRect, to: screen)
    }

    override func setFrame(_ frameRect: NSRect, display flag: Bool) {
        super.setFrame(invisible ? Self.offScreen(frameRect.size) : frameRect, display: flag)
    }

    override func setFrameOrigin(_ point: NSPoint) {
        if invisible { super.setFrame(Self.offScreen(frame.size), display: false) } else { super.setFrameOrigin(point) }
    }

    override func setFrameTopLeftPoint(_ point: NSPoint) {
        if invisible { super.setFrame(Self.offScreen(frame.size), display: false) } else { super.setFrameTopLeftPoint(point) }
    }

    override func center() {
        if invisible { super.setFrame(Self.offScreen(frame.size), display: false) } else { super.center() }
    }

    override func makeKeyAndOrderFront(_ sender: Any?) {
        if invisible { orderBack(sender) } else { super.makeKeyAndOrderFront(sender) }
    }

    override func orderFrontRegardless() {
        if invisible { orderBack(nil) } else { super.orderFrontRegardless() }
    }

    override var canBecomeKey: Bool { invisible ? false : super.canBecomeKey }
    override var canBecomeMain: Bool { invisible ? false : super.canBecomeMain }
}
