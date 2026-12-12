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

exit(failures == 0 ? 0 : 1)
