import Foundation

/// Protocol constants (ADR-003).
public enum AceProtocol {
    /// The protocol version. Both sides must have the same value. There is no negotiation.
    public static let version = 1

    /// The page URL (ADR-011).
    public static let pageURL = "ace-app:///index.html"

    /// The message that the helper shows when it starts without `--stdio` (ADR-007).
    /// It names the key binding and the command caption of ADR-012.
    public static let finderLaunchMessage =
        "AceMarkdownLive Preview starts from Sublime Text. Open a Markdown file in Sublime Text and push ⌘K, then M, or select \"Markdown Preview: Open in AceMarkdownLive\" in the Command Palette."
}

/// Values of the `preview_position` setting (ADR-008).
public enum PreviewPosition: String, CaseIterable {
    case free
    case attachRight = "attach_right"
    case attachLeft = "attach_left"

    public var attachSide: AttachSide? {
        switch self {
        case .free: return nil
        case .attachRight: return .right
        case .attachLeft: return .left
        }
    }
}

/// The stale-revision gate (ADR-003, "Revisions and stale messages").
/// It accepts a `rev` only if it is larger than the last accepted `rev`.
public struct RevisionGate {
    public private(set) var last: Int?

    public init() {}

    /// Returns `true` and records `rev` if `rev` is newer than the last accepted value.
    public mutating func accept(_ rev: Int) -> Bool {
        if let last, rev <= last { return false }
        last = rev
        return true
    }
}

/// Reads an integer from a decoded JSON value. JSON numbers decode as `NSNumber`.
/// A value with a fractional part, a Boolean or a string is not an integer.
public func jsonInt(_ value: Any?) -> Int? {
    // Do not test `value is Bool`: in Swift, NSNumber 0 and 1 also match `Bool`. Test the CF type.
    guard let n = value as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID() else { return nil }
    let d = n.doubleValue
    guard d.isFinite, d == d.rounded(), abs(d) < 9.0e15 else { return nil }
    return Int(d)
}

/// Reads a number from a decoded JSON value. A Boolean is not a number.
public func jsonDouble(_ value: Any?) -> Double? {
    guard let n = value as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID() else { return nil }
    let d = n.doubleValue
    return d.isFinite ? d : nil
}
