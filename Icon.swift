import AppKit

let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let RGB: (Int) -> NSColor = { v in
  NSColor(
    srgbRed: CGFloat((v >> 16) & 255) / 255, green: CGFloat((v >> 8) & 255) / 255,
    blue: CGFloat(v & 255) / 255, alpha: 1)
}
for n in [16, 32, 128, 256, 512] {
  for m in [1, 2] {
    let px = n * m
    let rep = NSBitmapImageRep(
      bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
      hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    let gc = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = gc
    gc.cgContext.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
    let tile = NSBezierPath(
      roundedRect: NSRect(x: 94, y: 94, width: 836, height: 836), xRadius: 194, yRadius: 194)
    NSGradient(starting: RGB(0x121628), ending: RGB(0x263951))!.draw(in: tile, angle: 75)
    RGB(0x42566B).setStroke()
    tile.lineWidth = 5
    tile.stroke()
    for (i, c) in [0x65E7C4, 0x6AB4FF, 0xC1A2FF].enumerated() {
      let r = CGFloat(302 - 90 * i)
      let track = NSBezierPath(ovalIn: NSRect(x: 512 - r, y: 512 - r, width: 2 * r, height: 2 * r))
      track.lineWidth = 62
      RGB(0x3B485E).setStroke()
      track.stroke()
      let arc = NSBezierPath()
      arc.appendArc(
        withCenter: NSPoint(x: 512, y: 512), radius: r, startAngle: 90,
        endAngle: CGFloat(-214 + i * 55), clockwise: true)
      arc.lineWidth = 62
      arc.lineCapStyle = .round
      RGB(c).setStroke()
      arc.stroke()
    }
    NSGraphicsContext.restoreGraphicsState()
    let file = "icon_\(n)x\(n)" + (m == 2 ? "@2x" : "") + ".png"
    try rep.representation(using: .png, properties: [:])!.write(
      to: root.appendingPathComponent(file))
  }
}

func chunk(_ id: String, _ data: Data) -> Data {
  var length = UInt32(data.count + 8).bigEndian
  var result = Data(id.utf8)
  withUnsafeBytes(of: &length) { result.append(contentsOf: $0) }
  result.append(data)
  return result
}
var body = Data()
for (n, normal, retina) in [
  (16, "icp4", "ic11"), (32, "icp5", "ic12"), (128, "ic07", "ic13"), (256, "ic08", "ic14"),
  (512, "ic09", "ic10"),
] {
  for (id, suffix) in [(normal, ""), (retina, "@2x")] {
    let png = try Data(contentsOf: root.appendingPathComponent("icon_\(n)x\(n)\(suffix).png"))
    body.append(chunk(id, png))
  }
}
try chunk("icns", body).write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
