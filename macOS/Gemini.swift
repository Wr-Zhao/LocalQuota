import AppKit
import ApplicationServices

struct WebAccount: Decodable, Identifiable {
  enum CodingKeys: String, CodingKey { case account, label, slot, enabled }
  let account: String
  let label: String
  let slot: Int
  let enabled: Bool
  var pair: Pair? = nil
  var issue: String? = nil
  var issueAt: Double = 0
  var id: String { account }
}
struct Bindings: Decodable {
  let accounts: [WebAccount]
  let browser: String?
}
enum GeminiPanel {
  static var file: URL {
    FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
      .appendingPathComponent("LocalQuota/Gemini.json")
  }
  static var dir: URL { file.deletingLastPathComponent() }
  static var bindings: Bindings? {
    guard let data = try? Data(contentsOf: dir.appendingPathComponent("binding.json")) else {
      return nil
    }
    return try? JSONDecoder().decode(Bindings.self, from: data)
  }
  static var browser: String { bindings?.browser ?? "Chrome" }
  static var browserID: String {
    [
      "Chrome": "com.google.Chrome", "Chrome Beta": "com.google.Chrome.beta",
      "Chrome Canary": "com.google.Chrome.canary", "Chromium": "org.chromium.Chromium",
      "Edge": "com.microsoft.edgemac", "Brave": "com.brave.Browser", "Arc": "company.thebrowser.Browser",
    ][browser] ?? "com.google.Chrome"
  }
  static var browserRunning: Bool {
    !NSRunningApplication.runningApplications(withBundleIdentifier: browserID).isEmpty
  }
  static var interval: Int {
    Int((try? String(contentsOf: dir.appendingPathComponent("interval"), encoding: .utf8)) ?? "")
      ?? 10
  }
  static var connected: Bool {
    let fd = open(dir.appendingPathComponent("watch.lock").path, O_RDONLY)
    guard fd >= 0 else { return false }
    defer { close(fd) }
    return flock(fd, LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK
  }
  static let messages = [
    "no_window": "请打开普通窗口", "account": "请核对账号", "login": "请重新登录", "redirect": "请检查登录或网络",
    "timeout": "网页超时", "dom_miss": "未识别用量", "email_miss": "未识别账号",
    "format": "重置格式异常", "interrupted": "读取中断", "page": "网页未就绪",
  ]
  static func accounts() -> [WebAccount] {
    let dir = file.deletingLastPathComponent()
    guard var rows = bindings?.accounts else { return [] }
    let live = connected
    for i in rows.indices {
      let key = rows[i].account
      guard rows[i].enabled, key.count == 64, key.allSatisfy({ $0.isHexDigit }) else { continue }
      let problem = dir.appendingPathComponent("usage-" + key + ".issue")
      if let raw = try? Data(contentsOf: problem),
        let code = try? JSONDecoder().decode(String.self, from: raw)
      {
        rows[i].issue = messages[code]
        rows[i].issueAt =
          (try? problem.resourceValues(forKeys: [.contentModificationDateKey])
            .contentModificationDate?.timeIntervalSince1970) ?? 0
      }
      if !live && rows[i].issue == nil { rows[i].issue = "扩展未连接" }
      guard let data = try? Data(contentsOf: dir.appendingPathComponent("usage-" + key + ".json")),
        let pair = try? JSONDecoder().decode(Pair.self, from: data),
        pair.at > Date().timeIntervalSince1970 - 604800
      else { continue }
      rows[i].pair = pair
    }
    return rows
  }
  static var bound: Bool {
    FileManager.default.fileExists(
      atPath: file.deletingLastPathComponent().appendingPathComponent("binding.json").path)
  }
  static func load() -> Pair? {
    guard let d = try? Data(contentsOf: file),
      let p = try? JSONDecoder().decode(Pair.self, from: d),
      p.at > Date().timeIntervalSince1970 - 7 * 86400
    else { return nil }
    return p
  }
  static func save(_ p: Pair) throws {
    try FileManager.default.createDirectory(
      at: file.deletingLastPathComponent(), withIntermediateDirectories: true,
      attributes: [.posixPermissions: 0o700])
    try JSONEncoder().encode(p).write(to: file, options: .atomic)
  }
  static func parse(_ text: String, at date: Date = Date()) -> Pair? {
    let clean = text.replacingOccurrences(of: "\\s+", with: "", options: .regularExpression)
      .replacingOccurrences(of: "：", with: ":").replacingOccurrences(of: "％", with: "%")
    guard let a = clean.range(of: "当前用量"), let b = clean.range(of: "每周限额"),
      a.upperBound <= b.lowerBound
    else { return nil }
    let cal = Calendar(identifier: .gregorian)
    func get(_ pattern: String, _ s: String) -> [Int]? {
      guard let re = try? NSRegularExpression(pattern: pattern),
        let match = re.firstMatch(in: s, range: NSRange(s.startIndex..., in: s))
      else { return nil }
      return (1..<match.numberOfRanges).compactMap { i in
        Range(match.range(at: i), in: s).flatMap { Int(s[$0]) }
      }
    }
    func read(_ s: String, _ weekly: Bool) -> Limit? {
      guard let used = get(#"已使用([0-9]{1,3})%"#, s)?.first, used <= 100 else { return nil }
      var c = DateComponents()
      if let t = get(#"重置时间:([0-9]{1,2})月([0-9]{1,2})日([0-9]{1,2}):([0-9]{2})"#, s), t.count == 4 {
        c.month = t[0]
        c.day = t[1]
        c.hour = t[2]
        c.minute = t[3]
      } else if let t = get(#"重置时间:([0-9]{1,2}):([0-9]{2})"#, s), t.count == 2 {
        c.hour = t[0]
        c.minute = t[1]
      } else {
        return nil
      }
      c.second = 0
      guard
        let next = cal.nextDate(
          after: date.addingTimeInterval(-121), matching: c, matchingPolicy: .strict),
        next.timeIntervalSince(date) < (weekly ? 8 * 86400 : 12 * 3600)
      else { return nil }
      return Limit(pct: Double(100 - used), reset: max(next, date).timeIntervalSince1970)
    }
    guard let short = read(String(clean[a.upperBound..<b.lowerBound]), false),
      let week = read(String(clean[b.upperBound...]), true)
    else { return nil }
    return Pair(short: short, week: week, at: date.timeIntervalSince1970)
  }

  // Never open windows or trigger clicks. Only inspect the Gemini usage panel.
  static func readOpenPanel() -> Pair? {
    guard AXIsProcessTrusted(),
      let app = NSRunningApplication.runningApplications(
        withBundleIdentifier: "com.google.GeminiMacOS"
      ).first
    else { return nil }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 0.4)
    func attr(_ e: AXUIElement, _ key: String) -> CFTypeRef? {
      var v: CFTypeRef?
      guard AXUIElementCopyAttributeValue(e, key as CFString, &v) == .success else { return nil }
      return v
    }
    guard let windows = attr(root, kAXWindowsAttribute) as? [AXUIElement] else { return nil }
    for win in windows where (attr(win, kAXTitleAttribute) as? String) == "用量限额" {
      var parts = [String]()
      var budget = 200
      func visit(_ element: AXUIElement, _ depth: Int) {
        guard depth < 16, budget > 0 else { return }
        budget -= 1
        for key in [kAXTitleAttribute, kAXValueAttribute, kAXDescriptionAttribute] {
          if let s = attr(element, key) as? String, !s.isEmpty { parts.append(s) }
        }
        for child in attr(element, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
          visit(child, depth + 1)
        }
      }
      visit(win, 0)
      let text = parts.joined(separator: " ")
      guard text.contains("刚刚") else { continue }
      if let p = parse(text) { return p }
    }
    return nil
  }
}
