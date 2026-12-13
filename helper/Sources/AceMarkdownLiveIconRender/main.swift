// Renders the application icon (SVG) into an iconset folder for iconutil (ADR-005, D-34).
// Used only by helper/scripts/build.sh. Not installed. Needs only the Command Line Tools:
// NSImage reads SVG, and NSBitmapImageRep writes PNG. No window server connection is necessary.
//
// Usage: AceMarkdownLiveIconRender <icon.svg> <output.iconset>
import AppKit

/// The iconset entries that iconutil expects: file name and edge length in pixels.
let entries: [(name: String, pixels: Int)] = [16, 32, 128, 256, 512].flatMap { points in
    [("icon_\(points)x\(points).png", points), ("icon_\(points)x\(points)@2x.png", points * 2)]
}

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data("AceMarkdownLiveIconRender: \(message)\n".utf8))
    exit(1)
}

let args = CommandLine.arguments
guard args.count == 3 else { fail("usage: AceMarkdownLiveIconRender <icon.svg> <output.iconset>") }
let source = URL(fileURLWithPath: args[1])
let output = URL(fileURLWithPath: args[2], isDirectory: true)

guard let image = NSImage(contentsOf: source), image.isValid, image.size.width > 0 else {
    fail("cannot read the image \(source.lastPathComponent)")
}
do {
    try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
} catch {
    fail("cannot make the folder \(output.lastPathComponent): \(error.localizedDescription)")
}

for entry in entries {
    let px = entry.pixels
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
        hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    )?.retagging(with: .sRGB) else { fail("cannot make a \(px) x \(px) bitmap") }
    rep.size = NSSize(width: px, height: px)
    guard let context = NSGraphicsContext(bitmapImageRep: rep) else { fail("no graphics context") }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = context
    context.imageInterpolation = .high
    NSColor.clear.set()
    NSRect(x: 0, y: 0, width: px, height: px).fill(using: .copy)
    image.draw(in: NSRect(x: 0, y: 0, width: px, height: px), from: .zero, operation: .sourceOver, fraction: 1)
    context.flushGraphics()
    NSGraphicsContext.restoreGraphicsState()
    guard let png = rep.representation(using: .png, properties: [:]) else { fail("cannot encode \(entry.name)") }
    do {
        try png.write(to: output.appendingPathComponent(entry.name))
    } catch {
        fail("cannot write \(entry.name): \(error.localizedDescription)")
    }
}
print("AceMarkdownLiveIconRender: \(entries.count) images in \(output.lastPathComponent)")
