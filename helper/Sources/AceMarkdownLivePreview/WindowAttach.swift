import AceMarkdownLiveCore
import AppKit
import CoreGraphics
import Darwin

/// Finds the Sublime Text window for the attach modes (ADR-008).
/// It uses `CGWindowListCopyWindowInfo`. Window bounds, owner PID and owner name need no permission.
enum WindowAttach {
    static let sublimeOwnerName = "Sublime Text"

    /// The parent process ID of `pid`, or `nil`.
    static func parentPID(of pid: pid_t) -> pid_t? {
        var info = kinfo_proc()
        var size = MemoryLayout<kinfo_proc>.stride
        var mib: [Int32] = [CTL_KERN, KERN_PROC, KERN_PROC_PID, pid]
        guard sysctl(&mib, u_int(mib.count), &info, &size, nil, 0) == 0, size > 0 else { return nil }
        let ppid = info.kp_eproc.e_ppid
        return ppid > 0 ? ppid : nil
    }

    /// The ancestors of this process, nearest first, without launchd (PID 1).
    /// The helper is a child of the Sublime Text plugin host. The plugin host is a child of Sublime Text.
    static func ancestorPIDs() -> [pid_t] {
        var out: [pid_t] = []
        var pid = getpid()
        while let p = parentPID(of: pid), p > 1, !out.contains(p), out.count < 16 {
            out.append(p)
            pid = p
        }
        return out
    }

    /// The frame (Core Graphics coordinates) of the frontmost normal window of one of `pids`.
    /// If `pids` has no window and `allowNameFallback` is `true`, the frontmost "Sublime Text" window.
    static func targetFrame(pids: [pid_t], allowNameFallback: Bool) -> CGRect? {
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]] else { return nil }
        let me = getpid()
        func usable(_ w: [String: Any]) -> CGRect? {
            guard (w[kCGWindowLayer as String] as? Int) == 0,
                  let owner = w[kCGWindowOwnerPID as String] as? Int32, owner != me,
                  (w[kCGWindowAlpha as String] as? Double ?? 1) > 0,
                  let b = w[kCGWindowBounds as String] as? NSDictionary,
                  let r = CGRect(dictionaryRepresentation: b as CFDictionary),
                  r.width >= 100, r.height >= 100 else { return nil }
            return r
        }
        for w in list {  // front to back
            if let owner = w[kCGWindowOwnerPID as String] as? Int32, pids.contains(owner), let r = usable(w) { return r }
        }
        guard allowNameFallback else { return nil }
        for w in list where (w[kCGWindowOwnerName as String] as? String) == sublimeOwnerName {
            if let r = usable(w) { return r }
        }
        return nil
    }

    /// Visible frames of all screens in Core Graphics coordinates, and the primary screen height.
    static func screensCG() -> (screens: [CGRect], primaryHeight: CGFloat)? {
        let screens = NSScreen.screens
        guard let primary = screens.first else { return nil }
        let h = primary.frame.height
        return (screens.map { Placement.flip($0.visibleFrame, primaryHeight: h) }, h)
    }
}
