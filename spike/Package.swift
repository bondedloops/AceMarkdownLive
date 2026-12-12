// swift-tools-version:6.0
// Throwaway spike. Not production code. See spike/README.md.
import PackageDescription

let package = Package(
    name: "AceSpike",
    platforms: [.macOS("26.0")],
    targets: [
        .executableTarget(
            name: "AceSpike",
            path: "Sources/AceSpike",
            swiftSettings: [.swiftLanguageMode(.v5)]
        )
    ]
)
