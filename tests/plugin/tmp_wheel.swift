// TEMPORARY, CI only: scroll up at the screen center again and again.
import CoreGraphics
import Foundation

let bounds = CGDisplayBounds(CGMainDisplayID())
let center = CGPoint(x: bounds.midX, y: bounds.midY)
CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: center, mouseButton: .left)?
    .post(tap: .cghidEventTap)
let end = Date().addingTimeInterval(Double(CommandLine.arguments[1])!)
while Date() < end {
    CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: 4000, wheel2: 0, wheel3: 0)?
        .post(tap: .cghidEventTap)
    Thread.sleep(forTimeInterval: 0.15)
}
