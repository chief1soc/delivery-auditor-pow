import AppKit
import Foundation

guard CommandLine.arguments.count >= 3 else {
    fputs("usage: render_text.swift <output.png> <text>\n", stderr)
    exit(2)
}

let output = CommandLine.arguments[1]
let text = CommandLine.arguments.dropFirst(2).joined(separator: "\n")
let size = NSSize(width: 900, height: 520)
let image = NSImage(size: size)
image.lockFocus()
NSColor.white.setFill()
NSBezierPath(rect: NSRect(origin: .zero, size: size)).fill()
let attrs: [NSAttributedString.Key: Any] = [
    .font: NSFont.monospacedSystemFont(ofSize: 28, weight: .medium),
    .foregroundColor: NSColor.black,
]
let rect = NSRect(x: 36, y: 36, width: 828, height: 448)
(text as NSString).draw(in: rect, withAttributes: attrs)
image.unlockFocus()

guard
    let tiff = image.tiffRepresentation,
    let bitmap = NSBitmapImageRep(data: tiff),
    let png = bitmap.representation(using: .png, properties: [:])
else {
    fputs("could not render png\n", stderr)
    exit(1)
}

do {
    try png.write(to: URL(fileURLWithPath: output))
} catch {
    fputs("could not write png: \(error)\n", stderr)
    exit(1)
}
