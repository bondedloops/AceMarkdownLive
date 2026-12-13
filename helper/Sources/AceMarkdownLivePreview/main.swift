// AceMarkdownLive Preview: the preview helper of the AceMarkdownLive Sublime Text package.
// See docs/architecture.md: ADR-003 (protocol), ADR-007 (start), ADR-008 (window), ADR-009 (links),
// ADR-010 (security), ADR-011 (renderer interface).
import AceMarkdownLiveCore
import AppKit

struct Options {
    var stdio = false
    var version = false
    /// Test hooks (`test_*` commands and `test_*` events). Only helper/scripts/test.sh uses them.
    var testHooks = false
    /// Load the renderer from this folder, not from the bundle resources. For tests.
    var rendererDir: String?
    /// Without `--stdio`: write the start message to stderr only, do not show a dialog. For tests.
    var noAlert = false
    /// Frame autosave name of the free window. For tests that run two helpers at the same time.
    var frameName: String?
    /// pageReady watchdog time in seconds (ADR-011). Tests use a short time.
    var pageReadyTimeout: Double = 5
    /// Invisible test mode (architecture section 6.1): a transparent window off all screens, no activation.
    var testInvisible = false


    static func parse(_ args: [String]) -> Options {
        var o = Options()
        var i = 1
        while i < args.count {
            switch args[i] {
            case "--stdio": o.stdio = true
            case "--version": o.version = true
            case "--test-hooks": o.testHooks = true
            case "--no-alert": o.noAlert = true
            case "--test-invisible": o.testInvisible = true
            case "--frame-name":
                if i + 1 < args.count { o.frameName = args[i + 1]; i += 1 }
            case "--page-ready-timeout":
                if i + 1 < args.count, let t = Double(args[i + 1]), t > 0 { o.pageReadyTimeout = t; i += 1 }
            case "--renderer-dir":
                if i + 1 < args.count { o.rendererDir = args[i + 1]; i += 1 }
            default: break  // LaunchServices can add arguments. Ignore them.
            }
            i += 1
        }
        return o
    }
}

let options = Options.parse(CommandLine.arguments)

if options.version {
    let obj: [String: Any] = ["version": AppInfo.version, "protocol": AceProtocol.version]
    let data = try! JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])
    print(String(data: data, encoding: .utf8)!)
    exit(0)
}

guard options.stdio else {
    // Started from Finder or a terminal without the protocol (ADR-007).
    FileHandle.standardError.write(Data((AceProtocol.finderLaunchMessage + "\n").utf8))
    if !options.noAlert, !options.testInvisible {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.activate()
        let alert = NSAlert()
        alert.messageText = "AceMarkdownLive Preview"
        alert.informativeText = AceProtocol.finderLaunchMessage
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }
    exit(2)
}

Output.installFD1Guard()
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let controller = Controller(options: options)
app.delegate = controller
app.run()
