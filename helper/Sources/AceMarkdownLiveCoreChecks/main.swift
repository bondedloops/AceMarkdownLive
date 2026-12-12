// Self-checks of AceMarkdownLiveCore. No XCTest (the Command Line Tools do not have it).
// Output: one JSON object per check on stdout: {"check": ..., "status": "PASS"|"FAIL", "detail": ...}.
// Exit code: 0 if no check fails. helper/scripts/test.sh runs this program.
import AceMarkdownLiveCore
import CoreGraphics
import Foundation

var failures = 0

func report(_ check: String, _ ok: Bool, _ detail: String) {
    if !ok { failures += 1 }
    let obj: [String: Any] = ["check": check, "status": ok ? "PASS" : "FAIL", "detail": detail]
    let data = try! JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys, .withoutEscapingSlashes])
    print(String(data: data, encoding: .utf8)!)
}

func expect<T: Equatable>(_ check: String, _ got: T, _ want: T) {
    report(check, got == want, got == want ? "\(got)" : "got \(got), want \(want)")
}

// MARK: Protocol

expect("protocol version is 1", AceProtocol.version, 1)
expect("page URL", AceProtocol.pageURL, "ace-app:///index.html")
do {
    var g = RevisionGate()
    let seq = [1, 2, 2, 1, 5, 3, 6].map { g.accept($0) }
    expect("rev gate drops stale and equal revs", seq, [true, true, false, false, true, false, true])
}
expect("jsonInt accepts 7", jsonInt(NSNumber(value: 7)), 7)
/// The first element of a JSON array literal, decoded as the package sends it.
func decoded(_ json: String) -> Any { (try! JSONSerialization.jsonObject(with: Data(json.utf8)) as! [Any])[0] }
expect("jsonInt accepts JSON 0 and 1 (they are not Bool)", [jsonInt(decoded("[0]")), jsonInt(decoded("[1]"))], [0, 1])
expect("jsonInt rejects JSON true", jsonInt(decoded("[true]")), nil)
expect("jsonDouble rejects JSON false", jsonDouble(decoded("[false]")), nil)
expect("jsonInt rejects 7.5", jsonInt(NSNumber(value: 7.5)), nil)
expect("jsonInt rejects true", jsonInt(NSNumber(value: true)), nil)
expect("jsonDouble accepts 3.25", jsonDouble(NSNumber(value: 3.25)), 3.25)
expect("jsonDouble rejects false", jsonDouble(NSNumber(value: false)), nil)
expect("preview_position values", PreviewPosition.allCases.map(\.rawValue), ["free", "attach_right", "attach_left"])

// MARK: CSP (ADR-010)

let cspAllow = ContentSecurityPolicy.header(blockRemoteImages: false)
let cspBlock = ContentSecurityPolicy.header(blockRemoteImages: true)
expect("CSP default policy (ADR-010)", cspAllow,
       "default-src 'none'; script-src ace-app:; style-src ace-app: 'unsafe-inline'; img-src ace-app: ace-file: data: https: http:; font-src ace-app: data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
expect("CSP block_remote_images policy (ADR-010)", cspBlock,
       "default-src 'none'; script-src ace-app:; style-src ace-app: 'unsafe-inline'; img-src ace-app: ace-file: data:; font-src ace-app: data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
report("CSP has no unsafe-eval and no inline scripts", !cspAllow.contains("unsafe-eval")
       && !cspAllow.contains("script-src ace-app: 'unsafe-inline'"), "script-src ace-app: only")

// MARK: ace-file: (ADR-010)

expect("ace-file allows png/JPG/svg", ["a.png", "b.JPG", "c.svg", "d.webp"].map(LocalImage.isAllowed), [true, true, true, true])
expect("ace-file refuses md/html/js/none", ["a.md", "b.html", "c.js", "noext", "x.png.md"].map(LocalImage.isAllowed),
       [false, false, false, false, false])
expect("ace-file URL path is decoded",
       LocalImage.path(of: URL(string: "ace-file:///Users/a/img%20dir/x%23y.png")!), "/Users/a/img dir/x#y.png")
expect("ace-file URL with host is refused", LocalImage.path(of: URL(string: "ace-file://evil/x.png")!), nil)
expect("MIME of svg", MIME.type(forPath: "x.SVG"), "image/svg+xml")
expect("MIME of html", MIME.type(forPath: "index.html"), "text/html; charset=utf-8")

// MARK: Links (ADR-009)

let base = "/Users/me/notes/sub"
let root = "/Users/me/notes"
expect("link: relative .md with fragment",
       LinkResolver.resolve(href: "other%20doc.md#Some%20Heading", baseDir: base, repoRoot: root),
       .openMarkdown(path: "/Users/me/notes/sub/other doc.md", fragment: "Some Heading"))
expect("link: ../ is resolved",
       LinkResolver.resolve(href: "../README.markdown", baseDir: base, repoRoot: root),
       .openMarkdown(path: "/Users/me/notes/README.markdown", fragment: nil))
expect("link: query is removed, empty fragment is nil",
       LinkResolver.resolve(href: "a.MD?plain=1#", baseDir: base, repoRoot: root),
       .openMarkdown(path: "/Users/me/notes/sub/a.MD", fragment: nil))
expect("link: /path is relative to the repository root",
       LinkResolver.resolve(href: "/docs/x.md", baseDir: base, repoRoot: root),
       .openMarkdown(path: "/Users/me/notes/docs/x.md", fragment: nil))
expect("link: /path without a repository is absolute",
       LinkResolver.resolve(href: "/tmp/x.md", baseDir: base, repoRoot: nil),
       .openMarkdown(path: "/tmp/x.md", fragment: nil))
expect("link: ../ cannot go above /",
       LinkResolver.resolve(href: "../../../../../../etc/x.md", baseDir: base, repoRoot: nil),
       .openMarkdown(path: "/etc/x.md", fragment: nil))
expect("link: https opens the browser",
       LinkResolver.resolve(href: "https://example.com/a?b=c#d", baseDir: base, repoRoot: root),
       .openExternal(url: "https://example.com/a?b=c#d"))
expect("link: HTTP scheme is case-insensitive",
       LinkResolver.resolve(href: "HTTP://example.com/", baseDir: nil, repoRoot: nil),
       .openExternal(url: "HTTP://example.com/"))
expect("link: other local file",
       LinkResolver.resolve(href: "img/a.png", baseDir: base, repoRoot: root),
       .openLocalFile(path: "/Users/me/notes/sub/img/a.png"))
expect("link: file URL to md",
       LinkResolver.resolve(href: "file:///tmp/a%20b.md#x", baseDir: nil, repoRoot: nil),
       .openMarkdown(path: "/tmp/a b.md", fragment: "x"))
expect("link: same-document fragment is ignored",
       LinkResolver.resolve(href: "#intro", baseDir: base, repoRoot: root), .ignore(reason: "fragment in the same document"))
expect("link: javascript: is ignored",
       LinkResolver.resolve(href: "javascript:alert(1)", baseDir: base, repoRoot: root), .ignore(reason: "scheme not allowed: javascript"))
expect("link: mailto: is ignored",
       LinkResolver.resolve(href: "mailto:a@b.c", baseDir: base, repoRoot: root), .ignore(reason: "scheme not allowed: mailto"))
expect("link: relative link in unsaved buffer is ignored",
       LinkResolver.resolve(href: "a.md", baseDir: nil, repoRoot: nil), .ignore(reason: "relative link in an unsaved buffer"))
expect("link: http without host is ignored",
       LinkResolver.resolve(href: "http:foo", baseDir: base, repoRoot: nil), .ignore(reason: "URL is not valid"))

// MARK: Window placement (ADR-008). Core Graphics coordinates: origin top-left, y down.

let screenMain = CGRect(x: 0, y: 25, width: 1440, height: 875)     // visible frame below the menu bar
let screenRight = CGRect(x: 1440, y: 0, width: 1920, height: 1080) // second display on the right
expect("attach right: next to the window",
       Placement.attachedFrame(target: CGRect(x: 100, y: 50, width: 700, height: 600), side: .right,
                               preferredWidth: 500, screens: [screenMain]),
       CGRect(x: 800, y: 50, width: 500, height: 600))
expect("attach left: next to the window",
       Placement.attachedFrame(target: CGRect(x: 700, y: 50, width: 700, height: 600), side: .left,
                               preferredWidth: 500, screens: [screenMain]),
       CGRect(x: 200, y: 50, width: 500, height: 600))
expect("attach right: no room, clamp to the screen edge (overlap)",
       Placement.attachedFrame(target: CGRect(x: 0, y: 25, width: 1300, height: 875), side: .right,
                               preferredWidth: 500, screens: [screenMain]),
       CGRect(x: 940, y: 25, width: 500, height: 875))
expect("attach left: no room, clamp to the screen edge (overlap)",
       Placement.attachedFrame(target: CGRect(x: 100, y: 25, width: 1300, height: 875), side: .left,
                               preferredWidth: 500, screens: [screenMain]),
       CGRect(x: 0, y: 25, width: 500, height: 875))
expect("attach: height is limited to the visible screen",
       Placement.attachedFrame(target: CGRect(x: 100, y: 0, width: 600, height: 1200), side: .right,
                               preferredWidth: 400, screens: [screenMain]),
       CGRect(x: 700, y: 25, width: 400, height: 875))
expect("attach: width below minimum is raised",
       Placement.attachedFrame(target: CGRect(x: 100, y: 50, width: 600, height: 600), side: .right,
                               preferredWidth: 50, screens: [screenMain]),
       CGRect(x: 700, y: 50, width: Placement.minWidth, height: 600))
expect("attach: the screen with the largest part of the window is used",
       Placement.attachedFrame(target: CGRect(x: 1500, y: 100, width: 800, height: 700), side: .right,
                               preferredWidth: 600, screens: [screenMain, screenRight]),
       CGRect(x: 2300, y: 100, width: 600, height: 700))
expect("attach: no screens, use the target as the screen",
       Placement.attachedFrame(target: CGRect(x: 0, y: 0, width: 1000, height: 800), side: .right,
                               preferredWidth: 400, screens: []),
       CGRect(x: 600, y: 0, width: 400, height: 800))
expect("flip CG <-> AppKit",
       Placement.flip(CGRect(x: 10, y: 20, width: 300, height: 200), primaryHeight: 900),
       CGRect(x: 10, y: 680, width: 300, height: 200))
expect("flip is its own inverse",
       Placement.flip(Placement.flip(CGRect(x: 10, y: 20, width: 300, height: 200), primaryHeight: 900), primaryHeight: 900),
       CGRect(x: 10, y: 20, width: 300, height: 200))
expect("differs: 0.4 pt is the same", Placement.differs(CGRect(x: 0, y: 0, width: 10, height: 10),
                                                        CGRect(x: 0.4, y: 0, width: 10, height: 10)), false)
expect("differs: 1 pt is different", Placement.differs(CGRect(x: 0, y: 0, width: 10, height: 10),
                                                       CGRect(x: 1, y: 0, width: 10, height: 10)), true)

// MARK: ace-file: reads (ADR-010, review of PR #4)

do {
    let fm = FileManager.default
    let dir = fm.temporaryDirectory.appendingPathComponent("ace-core-\(getpid())").path
    try? fm.removeItem(atPath: dir)
    try! fm.createDirectory(atPath: dir, withIntermediateDirectories: true)
    defer { try? fm.removeItem(atPath: dir) }
    func p(_ n: String) -> String { (dir as NSString).appendingPathComponent(n) }
    try! Data(repeating: 7, count: 100).write(to: URL(fileURLWithPath: p("ok.png")))
    try! Data(repeating: 7, count: 101).write(to: URL(fileURLWithPath: p("big.png")))
    try! Data("secret".utf8).write(to: URL(fileURLWithPath: p("secret.txt")))
    try! fm.createDirectory(atPath: p("dir.png"), withIntermediateDirectories: true)
    try! fm.createSymbolicLink(atPath: p("to-text.png"), withDestinationPath: "secret.txt")
    try! fm.createSymbolicLink(atPath: p("to-big.png"), withDestinationPath: "big.png")
    try! fm.createSymbolicLink(atPath: p("to-ok.png"), withDestinationPath: "ok.png")
    try! fm.createSymbolicLink(atPath: p("loop-a.png"), withDestinationPath: "loop-b.png")
    try! fm.createSymbolicLink(atPath: p("loop-b.png"), withDestinationPath: "loop-a.png")
    try! fm.createSymbolicLink(atPath: p("dangling.png"), withDestinationPath: "nothing.png")
    mkfifo(p("fifo.png"), 0o600)
    func outcome(_ path: String) -> String {
        switch LocalImage.read(path: path, maxBytes: 100) {
        case .success(let r): return "ok \(r.data.count)"
        case .failure(let e): return e.rawValue
        }
    }
    expect("ace-file read: image file", outcome(p("ok.png")), "ok 100")
    expect("ace-file read: symbolic link to an image", outcome(p("to-ok.png")), "ok 100")
    expect("ace-file read: symbolic link to a text file is refused", outcome(p("to-text.png")), "not an image file")
    expect("ace-file read: file over the limit is refused", outcome(p("big.png")), "file is too large")
    expect("ace-file read: symbolic link to a file over the limit is refused", outcome(p("to-big.png")), "file is too large")
    expect("ace-file read: symbolic link loop is refused", outcome(p("loop-a.png")), "symbolic link loop")
    expect("ace-file read: dangling symbolic link", outcome(p("dangling.png")), "file not found")
    expect("ace-file read: folder is refused", outcome(p("dir.png")), "not a regular file")
    expect("ace-file read: FIFO is refused without a block", outcome(p("fifo.png")), "not a regular file")
    expect("ace-file read: '..' to a text file is refused", outcome(p("sub/../secret.txt")), "not an image file")
    expect("ace-file read: '..' is resolved", outcome(dir + "/../" + (dir as NSString).lastPathComponent + "/ok.png"), "ok 100")
}

// MARK: Safe open allowlist (ADR-009, review of PR #4)

expect("safe open: allowlist types open",
       ["a.pdf", "b.PNG", "c.txt", "d.csv", "e.docx", "f.mov"].map {
           SafeOpen.canOpen(path: $0, isRegularFile: true, isPackage: false, isExecutable: false) },
       [true, true, true, true, true, true])
expect("safe open: active or unknown types are only shown in Finder",
       ["a.html", "b.htm", "c.svg", "d.xhtml", "e.webarchive", "f.jsx", "g.docm", "h.xlsm", "i.ics", "j.vcf",
        "k.command", "l.alfredworkflow", "m.xml", "noext"].map {
           SafeOpen.canOpen(path: $0, isRegularFile: true, isPackage: false, isExecutable: false) },
       Array(repeating: false, count: 14))
expect("safe open: executable, package or folder is never opened",
       [SafeOpen.canOpen(path: "a.pdf", isRegularFile: true, isPackage: false, isExecutable: true),
        SafeOpen.canOpen(path: "a.pdf", isRegularFile: true, isPackage: true, isExecutable: false),
        SafeOpen.canOpen(path: "a.pdf", isRegularFile: false, isPackage: false, isExecutable: false)],
       [false, false, false])
expect("link: protocol-relative //host/path is https",
       LinkResolver.resolve(href: "//example.com/a/b.html?x=1", baseDir: "/r/docs", repoRoot: "/r"),
       .openExternal(url: "https://example.com/a/b.html?x=1"))

exit(failures == 0 ? 0 : 1)
