import CoreGraphics
import Foundation

public enum AttachSide: String {
    case left, right
}

/// Window placement math for the attach modes (ADR-008).
///
/// All rectangles in `attachedFrame` use the Core Graphics global coordinates of
/// `CGWindowListCopyWindowInfo`: the origin is the top-left corner of the primary display,
/// and `y` increases downward. AppKit uses the bottom-left corner and `y` increases upward.
/// `flip` converts between the two systems.
public enum Placement {
    public static let minWidth: CGFloat = 320
    public static let minHeight: CGFloat = 200

    /// Converts a rectangle between Core Graphics (top-left) and AppKit (bottom-left) coordinates.
    /// The conversion is its own inverse. `primaryHeight` is the height of the primary screen.
    public static func flip(_ r: CGRect, primaryHeight: CGFloat) -> CGRect {
        CGRect(x: r.minX, y: primaryHeight - r.minY - r.height, width: r.width, height: r.height)
    }

    /// The screen (visible frame) that has the largest intersection with `target`.
    /// If no screen intersects, the screen nearest to the center of `target`.
    public static func screen(for target: CGRect, screens: [CGRect]) -> CGRect? {
        guard !screens.isEmpty else { return nil }
        var best: CGRect?
        var bestArea: CGFloat = 0
        for s in screens {
            let i = s.intersection(target)
            let area = i.isNull ? 0 : i.width * i.height
            if area > bestArea { bestArea = area; best = s }
        }
        if let best { return best }
        let c = CGPoint(x: target.midX, y: target.midY)
        return screens.min { distance(c, $0) < distance(c, $1) }
    }

    static func distance(_ p: CGPoint, _ r: CGRect) -> CGFloat {
        let dx = max(r.minX - p.x, 0, p.x - r.maxX)
        let dy = max(r.minY - p.y, 0, p.y - r.maxY)
        return (dx * dx + dy * dy).squareRoot()
    }

    /// The frame of the preview window next to `target` (the Sublime Text window).
    ///
    /// Rules:
    /// - The preview has the same top and height as `target`, limited to the screen.
    /// - The width is `preferredWidth`, limited to the range `minWidth` to the screen width.
    /// - `right`: the left edge of the preview is the right edge of `target`.
    ///   If the preview does not fit on the screen, it moves left and overlaps `target`.
    /// - `left`: the right edge of the preview is the left edge of `target`.
    ///   If the preview does not fit on the screen, it moves right and overlaps `target`.
    /// - The function never changes `target` (REQ-64).
    public static func attachedFrame(target: CGRect, side: AttachSide, preferredWidth: CGFloat,
                                     screens: [CGRect]) -> CGRect {
        let scr = screen(for: target, screens: screens) ?? target
        let width = min(max(preferredWidth, minWidth), max(scr.width, minWidth))
        var top = max(target.minY, scr.minY)
        var bottom = min(target.maxY, scr.maxY)
        if bottom - top < minHeight {
            bottom = min(top + minHeight, scr.maxY)
            top = max(min(top, bottom - minHeight), scr.minY)
        }
        var x: CGFloat
        switch side {
        case .right:
            x = target.maxX
            if x + width > scr.maxX { x = scr.maxX - width }
            if x < scr.minX { x = scr.minX }
        case .left:
            x = target.minX - width
            if x < scr.minX { x = scr.minX }
            if x + width > scr.maxX { x = scr.maxX - width }
        }
        return CGRect(x: x, y: top, width: width, height: bottom - top).integral
    }

    /// `true` if the two frames differ by more than half a point on any edge.
    public static func differs(_ a: CGRect, _ b: CGRect) -> Bool {
        abs(a.minX - b.minX) > 0.5 || abs(a.minY - b.minY) > 0.5
            || abs(a.width - b.width) > 0.5 || abs(a.height - b.height) > 0.5
    }
}
