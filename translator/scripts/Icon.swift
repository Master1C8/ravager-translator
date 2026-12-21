import AppKit

let output = CommandLine.arguments[1]
let image = NSImage(size: NSSize(width: 1024, height: 1024), flipped: false) { _ in
    let tile = NSBezierPath(roundedRect: NSRect(x: 58, y: 58, width: 908, height: 908),
                            xRadius: 196, yRadius: 196)
    NSGradient(starting: NSColor(srgbRed: 0.13, green: 0.24, blue: 0.20, alpha: 1),
               ending: NSColor(srgbRed: 0.06, green: 0.10, blue: 0.09, alpha: 1))!
        .draw(in: tile, angle: -65)

    NSColor(srgbRed: 0.91, green: 0.79, blue: 0.53, alpha: 1).setStroke()
    let bubble = NSBezierPath()
    bubble.move(to: NSPoint(x: 351, y: 346))
    bubble.line(to: NSPoint(x: 270, y: 271))
    bubble.line(to: NSPoint(x: 270, y: 594))
    bubble.curve(to: NSPoint(x: 388, y: 712), controlPoint1: NSPoint(x: 270, y: 668),
                 controlPoint2: NSPoint(x: 314, y: 712))
    bubble.line(to: NSPoint(x: 635, y: 712))
    bubble.curve(to: NSPoint(x: 753, y: 594), controlPoint1: NSPoint(x: 709, y: 712),
                 controlPoint2: NSPoint(x: 753, y: 668))
    bubble.line(to: NSPoint(x: 753, y: 464))
    bubble.curve(to: NSPoint(x: 635, y: 346), controlPoint1: NSPoint(x: 753, y: 390),
                 controlPoint2: NSPoint(x: 709, y: 346))
    bubble.close()
    bubble.lineWidth = 34
    bubble.lineJoinStyle = .round
    bubble.stroke()

    NSColor(srgbRed: 0.91, green: 0.79, blue: 0.53, alpha: 1).setFill()
    for center in [420, 512, 604] {
        NSBezierPath(ovalIn: NSRect(x: center - 24, y: 505, width: 48, height: 48)).fill()
    }
    return true
}
let bitmap = NSBitmapImageRep(data: image.tiffRepresentation!)!
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: output))

// Small nine-slice backgrounds for the native version of the CoC2 panel.
let manifest = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))) as! [String: Any]
let theme = manifest["theme"] as! [String: String]
func color(_ name: String) -> NSColor {
    let value = Int(theme[name]!.dropFirst(), radix: 16)!
    return NSColor(srgbRed: CGFloat(value >> 16) / 255, green: CGFloat((value >> 8) & 255) / 255,
                   blue: CGFloat(value & 255) / 255, alpha: 1)
}
for (name, fill, outline, radius) in [
    ("panel", "background", true, 16), ("button", "surface", false, 8),
    ("select", "field", true, 8), ("hover", "surface", true, 8),
    ("input", "field", true, 8),
    ("on", "accent", false, 12), ("off", "field", true, 12)
] {
    let tile = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 40, pixelsHigh: 40,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: tile)
    let path = NSBezierPath(roundedRect: NSRect(x: 1, y: 1, width: 38, height: 38),
                            xRadius: CGFloat(radius), yRadius: CGFloat(radius))
    color(fill).setFill()
    path.fill()
    if outline {
        color(name == "input" ? "accent" : "border").setStroke()
        path.lineWidth = 2
        path.stroke()
    }
    NSGraphicsContext.restoreGraphicsState()
    let file = URL(fileURLWithPath: output).deletingLastPathComponent().appendingPathComponent("vn_ravager_\(name).png")
    try tile.representation(using: .png, properties: [:])!.write(to: file)
}
