// swift-tools-version:6.0
// AceMarkdownLive preview helper. See docs/architecture.md (ADR-003, ADR-005, ADR-007 to ADR-011).
// Builds with the Command Line Tools only: no XCTest, no asset catalogs, no Interface Builder files.
import PackageDescription

let v5: [SwiftSetting] = [.swiftLanguageMode(.v5)]

let package = Package(
    name: "AceMarkdownLivePreview",
    platforms: [.macOS("26.0")],
    products: [
        // The helper executable. helper/scripts/build.sh puts it into "AceMarkdownLive Preview.app".
        .executable(name: "AceMarkdownLivePreview", targets: ["AceMarkdownLivePreview"]),
        // Self-checks of the pure logic (no XCTest). helper/scripts/test.sh runs it. Not installed.
        .executable(name: "AceMarkdownLiveCoreChecks", targets: ["AceMarkdownLiveCoreChecks"]),
        // Renders helper/Resources/AppIcon.svg into an iconset. helper/scripts/build.sh runs it. Not installed.
        .executable(name: "AceMarkdownLiveIconRender", targets: ["AceMarkdownLiveIconRender"]),
    ],
    targets: [
        // Pure logic without AppKit or WebKit: protocol constants, CSP, links, window placement, revisions.
        .target(name: "AceMarkdownLiveCore", swiftSettings: v5),
        .executableTarget(
            name: "AceMarkdownLivePreview",
            dependencies: ["AceMarkdownLiveCore"],
            swiftSettings: v5,
            linkerSettings: [.linkedFramework("AppKit"), .linkedFramework("WebKit")]
        ),
        .executableTarget(
            name: "AceMarkdownLiveCoreChecks",
            dependencies: ["AceMarkdownLiveCore"],
            swiftSettings: v5
        ),
        .executableTarget(
            name: "AceMarkdownLiveIconRender",
            swiftSettings: v5,
            linkerSettings: [.linkedFramework("AppKit")]
        ),
    ]
)
