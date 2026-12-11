import AppKit
import Combine
import SwiftUI

struct Limit: Codable {
  let pct: Double
  let reset: Double?
  func valid(_ now: Double) -> Bool { (reset ?? .infinity) > now }
  var percentage: String {
    if pct > 0 && pct < 1 { return "<1%" }
    if pct > 99 && pct < 100 { return ">99%" }
    return "\(Int(pct.rounded()))%"
  }
  func summary(_ now: Double) -> String { valid(now) ? percentage : "待更新" }
  func detail(_ now: Double) -> String {
    guard let t = reset else { return "暂无时间" }
    guard t > now else { return "待更新" }
    let m = Int(ceil((t - now) / 60))
    if m >= 1440 { return "\(m/1440)天\(m%1440/60)时后" }
    if m >= 60 { return "\(m/60)时\(m%60)分后" }
    return "\(m)分后"
  }
}
struct Pair: Codable {
  let short: Limit?
  let week: Limit?
  let at: Double
  var source: String? = nil
  func delayed(at now: Double, interval: Int) -> Bool {
    source == "web" && interval > 0 && now - at > Double(interval * 60 + 300)
  }
}
struct Reading: Decodable {
  let codex: Pair?
  let gemini: Pair?
}

final class Model: ObservableObject {
  @Published var interval = GeminiPanel.interval
  @Published var accounts = GeminiPanel.accounts()
  var active: [WebAccount] { accounts.filter { $0.enabled } }
  var columns: Int { min(4, 2 + (accounts.isEmpty ? 1 : active.count)) }
  var width: CGFloat { CGFloat(columns * 167 + 7) }
  @Published var bound = GeminiPanel.bound
  @Published var standalone = GeminiPanel.bound ? nil : GeminiPanel.load()
  @Published var cx: Pair?
  @Published var ag: Pair?
  @Published var online = false
  @Published var busy = false
  @Published var requested = false
  @Published var notice = ""
  func manualRefresh() {
    guard !requested else { return }
    requested = true
    let start = Date().timeIntervalSince1970
    let dir = GeminiPanel.file.deletingLastPathComponent()
    let web = !active.isEmpty
    if web {
      try? Data(UUID().uuidString.utf8).write(
        to: dir.appendingPathComponent("refresh.request"), options: .atomic)
    }
    notice = web ? "正在请求同步…" : "正在刷新…"
    refresh()

    func check(_ step: Int) {
      DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
        guard let self else { return }
        if web { self.accounts = GeminiPanel.accounts() }
        let count = self.active.count
        let fresh = self.active.filter { ($0.pair?.at ?? 0) >= start }.count
        let failed = self.active.filter { $0.issueAt >= start }
        let ack =
          (try? dir.appendingPathComponent("refresh.ack").resourceValues(forKeys: [
            .contentModificationDateKey
          ]).contentModificationDate?.timeIntervalSince1970) ?? 0
        if web && fresh + failed.count < count
          && (step < 3 || (ack >= start - 0.1 && step < min(360, 85 * count)))
        {
          check(step + 1)
          return
        }
        self.now = Date().timeIntervalSince1970
        self.notice =
          !web || count == 0
          ? "已检查本机记录"
          : fresh == count
            ? "已同步" : ack < start - 0.1 ? "扩展未连接 · 右键查看" : (failed.first?.issue ?? "部分账号未更新")
        self.requested = false
        let message = self.notice
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
          if self?.notice == message { self?.notice = "" }
        }
      }
    }
    check(1)
  }
  @Published var now = Date().timeIntervalSince1970
  @Published var top = false
  var updated: (() -> Void)?
  var timer: Timer?
  func start() {
    refresh()
    timer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in
      self?.refresh()
    }
    timer?.tolerance = 4
  }
  private var generation = 0
  func refresh() {
    guard !busy, let url = Bundle.main.url(forResource: "usage", withExtension: "py") else {
      return
    }
    generation += 1
    let round = generation
    busy = true
    DispatchQueue.main.asyncAfter(deadline: .now() + 21) { [weak self] in
      guard let self, self.busy, self.generation == round else { return }
      self.generation += 1
      self.busy = false
      self.online = false
      self.updated?()
    }
    now = Date().timeIntervalSince1970
    DispatchQueue.global(qos: .utility).async {
      let p = Process()
      let pipe = Pipe()
      p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
      p.arguments = ["-I", "-B", url.path]
      p.standardOutput = pipe
      p.standardError = FileHandle.nullDevice
      var value: Reading?
      do {
        try p.run()
        let watchdog = DispatchWorkItem {
          if p.isRunning {
            p.terminate()
            DispatchQueue.global().asyncAfter(deadline: .now() + 1) {
              if p.isRunning { kill(p.processIdentifier, SIGKILL) }
            }
          }
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 18, execute: watchdog)
        defer { watchdog.cancel() }
        let d = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        value = try JSONDecoder().decode(Reading.self, from: d)
      } catch {}
      let result = value
      let bound = GeminiPanel.bound
      let panel = bound ? nil : GeminiPanel.readOpenPanel()
      DispatchQueue.main.async {
        guard self.generation == round else { return }
        self.accounts = GeminiPanel.accounts()
        self.bound = GeminiPanel.bound
        if !self.bound, let panel {
          self.standalone = panel
          try? GeminiPanel.save(panel)
        }
        if let result { self.cx = result.codex }
        self.online = result?.gemini != nil
        if let ag = result?.gemini { self.ag = ag }
        self.now = Date().timeIntervalSince1970
        self.busy = false
        self.updated?()
      }
    }
  }
}
