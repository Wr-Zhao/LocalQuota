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

enum WidgetCard: Identifiable {
  case codex, antigravity, gemini, web(WebAccount), claude

  var id: String {
    switch self {
    case .codex: return "codex"
    case .antigravity: return "antigravity"
    case .gemini: return "gemini"
    case .web(let row): return "web:" + row.account
    case .claude: return "claude"
    }
  }

  var title: String {
    switch self {
    case .codex: return "Codex"
    case .antigravity: return "Antigravity"
    case .gemini: return "Gemini App"
    case .web(let row): return "Gemini · " + row.label
    case .claude: return "Claude"
    }
  }

  var isGemini: Bool {
    switch self {
    case .gemini, .web: return true
    default: return false
    }
  }
  var shortTitle: String { isGemini ? "当前" : "5 小时" }

  func reading(in model: Model) -> Pair? {
    switch self {
    case .codex: return model.cx
    case .antigravity: return model.ag
    case .gemini: return model.bound ? nil : model.standalone
    case .web(let row): return row.pair
    case .claude: return model.claude
    }
  }
}

enum MenuPeriod: String, CaseIterable {
  case short, week, both

  var title: String {
    switch self {
    case .short: return "短周期（5 小时或当前）"
    case .week: return "每周"
    case .both: return "短周期 / 每周"
    }
  }

  func text(_ pair: Pair?, now: Double) -> String {
    let short = pair?.short?.summary(now) ?? "—"
    let week = pair?.week?.summary(now) ?? "—"
    switch self {
    case .short: return short
    case .week: return week
    case .both: return short + " / " + week
    }
  }
}

final class Model: ObservableObject {
  @Published var interval = GeminiPanel.interval
  @Published var accounts = GeminiPanel.accounts()
  var active: [WebAccount] { accounts.filter { $0.enabled } }
  private let preferences: UserDefaults
  private static let cardsKey = "VisibleWidgetCards"
  private static let menuKey = "MenuBarCards"
  @Published private var selection: Set<String>
  private(set) var menuIDs: Set<String>
  private(set) var menuPeriod: MenuPeriod

  init(preferences: UserDefaults = .standard) {
    self.preferences = preferences
    selection = Set(preferences.stringArray(forKey: Self.cardsKey) ?? [])
    let legacy = preferences.bool(forKey: "ShowInMenuBar") ? ["codex"] : []
    menuIDs = Set(preferences.stringArray(forKey: Self.menuKey) ?? legacy)
    menuPeriod = MenuPeriod(rawValue: preferences.string(forKey: "MenuBarPeriod") ?? "") ?? .short
  }

  var cards: [WidgetCard] {
    let gemini: [WidgetCard] = accounts.isEmpty ? [.gemini] : active.map(WidgetCard.web)
    return [.codex, .antigravity] + gemini + [.claude]
  }

  var visibleCards: [WidgetCard] {
    let available = cards
    if selection.contains("*") { return available }
    let chosen = available.filter { selection.contains($0.id) }
    return chosen.isEmpty ? available.filter { $0.id != WidgetCard.claude.id } : chosen
  }

  // Default follows new accounts, keeping Claude opt-in. Never allow a blank widget.
  func showCards(_ ids: Set<String>) {
    let available = Set(cards.map(\.id))
    let chosen = ids.intersection(available)
    guard !chosen.isEmpty else { return }
    if chosen == available { saveSelection(["*"]) }
    else if chosen == available.subtracting([WidgetCard.claude.id]) { saveSelection([]) }
    else { saveSelection(chosen) }
    updated?()
  }

  private func saveSelection(_ ids: Set<String>) {
    guard ids != selection else { return }
    selection = ids
    if ids.isEmpty { preferences.removeObject(forKey: Self.cardsKey) }
    else { preferences.set(ids.sorted(), forKey: Self.cardsKey) }
  }

  func showMenuCards(_ ids: Set<String>) {
    menuIDs = ids.intersection(cards.map(\.id))
    preferences.set(menuIDs.sorted(), forKey: Self.menuKey)
    updated?()
  }

  func setMenuPeriod(_ period: MenuPeriod) {
    menuPeriod = period
    preferences.set(period.rawValue, forKey: "MenuBarPeriod")
    updated?()
  }

  func updateAccounts(_ rows: [WebAccount]) {
    accounts = rows
    let available = Set(cards.map(\.id))
    func reconcile(_ ids: Set<String>) -> Set<String> {
      var kept = ids.intersection(available)
      if ids.contains("gemini"), let first = active.first {
        kept.insert(WidgetCard.web(first).id)
      } else if rows.isEmpty && ids.contains(where: { $0.hasPrefix("web:") }) {
        kept.insert("gemini")
      }
      return kept
    }
    if !selection.contains("*") { saveSelection(reconcile(selection)) }
    let menu = reconcile(menuIDs)
    if menu != menuIDs { showMenuCards(menu) }
  }

  var width: CGFloat { CGFloat(min(4, visibleCards.count) * 167 + 7) }
  @Published var bound = GeminiPanel.bound
  @Published var standalone = GeminiPanel.bound ? nil : GeminiPanel.load()
  @Published var cx: Pair?
  @Published var ag: Pair?
  @Published var claude: Pair?
  @Published var online = false
  @Published var busy = false
  @Published private(set) var webPending: Set<String> = []
  @Published private var webFailures: [String: WebFailure] = [:]
  @Published private(set) var webSucceeded: Set<String> = []
  @Published private(set) var refreshTurns = 0

  private struct WebRefresh: Encodable {
    let id: String
    let account: String?
    let wakeSlot: Int?
  }
  private struct WebFailure {
    let message: String
    let at: Double
  }
  private struct WebProgress {
    let id: String
    let started: Double
    let timeout: Double
  }
  private var webProgress: WebProgress?
  private var webTimeout: DispatchWorkItem?
  private var directorySource: DispatchSourceFileSystemObject?
  private var directoryReload: DispatchWorkItem?
  private var pendingRefresh = false
  private var lastUnacknowledged: String?

  func webIssue(_ row: WebAccount) -> String? {
    webFailures[row.account]?.message ?? row.issue
  }

  func manualRefresh(account: String? = nil) {
    refreshTurns += 1
    if account == nil { refresh(manual: true) }
    reloadWeb()
    let rows = active.filter { account == nil || $0.account == account }
    guard let first = rows.first else { return }
    let start = Date().timeIntervalSince1970
    if let progress = webProgress, !webPending.isEmpty, start - progress.started < 3 { return }

    let unacknowledged = lastUnacknowledged.map { !acknowledged($0) } ?? false
    let wake = !GeminiPanel.connected || unacknowledged
    let id = UUID().uuidString.lowercased()
    let keys = Set(rows.map(\.account))
    webTimeout?.cancel()
    webProgress = nil
    webPending = []
    for key in keys { webFailures.removeValue(forKey: key) }
    webSucceeded.subtract(keys)
    if !GeminiPanel.browserRunning {
      failWeb(keys, "请先打开 " + GeminiPanel.browser)
      return
    }
    let request = WebRefresh(id: id, account: account, wakeSlot: wake ? first.slot : nil)
    do {
      try ensureDirectory()
      try JSONEncoder().encode(request).write(
        to: GeminiPanel.dir.appendingPathComponent("refresh.request"), options: .atomic)
    } catch {
      failWeb(keys, "无法写入同步请求")
      return
    }
    lastUnacknowledged = id
    webProgress = WebProgress(id: id, started: start, timeout: Double((rows.count + 1) / 2) * 84 + 5)
    webPending = keys
    scheduleWebCheck(id, in: wake ? 20 : 6)
    if wake {
      let command = Process()
      command.executableURL = URL(fileURLWithPath: "/usr/bin/open")
      command.arguments = ["-g", "-b", GeminiPanel.browserID,
        "https://gemini.google.com/u/\(first.slot)/usage?hl=zh-CN#lq-sync=\(id)"]
      command.terminationHandler = { [weak self] process in
        guard process.terminationStatus != 0 else { return }
        DispatchQueue.main.async { self?.wakeFailed(id) }
      }
      do { try command.run() } catch { wakeFailed(id) }
    }
  }

  private func acknowledged(_ id: String) -> Bool {
    guard let data = try? Data(contentsOf: GeminiPanel.dir.appendingPathComponent("refresh.ack")),
      let ack = try? JSONDecoder().decode([String: String].self, from: data)
    else { return false }
    return ack["id"] == id
  }

  private func wakeFailed(_ id: String) {
    guard webProgress?.id == id else { return }
    failWeb(webPending, "无法打开 " + GeminiPanel.browser)
  }

  private func failWeb(_ keys: Set<String>, _ issue: String) {
    let failure = WebFailure(message: issue, at: Date().timeIntervalSince1970)
    for key in keys { webFailures[key] = failure }
    webPending.subtract(keys)
    if webPending.isEmpty {
      webTimeout?.cancel()
      webTimeout = nil
      webProgress = nil
    }
  }

  private func scheduleWebCheck(_ id: String, in delay: Double) {
    let work = DispatchWorkItem { [weak self] in
      guard let self, let progress = self.webProgress, progress.id == id else { return }
      self.reloadWeb()
      guard !self.webPending.isEmpty else { return }
      let remaining = progress.timeout - (Date().timeIntervalSince1970 - progress.started)
      if !self.acknowledged(id) {
        self.failWeb(self.webPending, "扩展未响应 · 点击重试")
      } else if remaining <= 0 {
        self.failWeb(self.webPending, "网页超时")
      } else {
        self.scheduleWebCheck(id, in: remaining)
      }
    }
    webTimeout = work
    DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
  }

  private func ensureDirectory() throws {
    try FileManager.default.createDirectory(at: GeminiPanel.dir, withIntermediateDirectories: true,
      attributes: [.posixPermissions: 0o700])
  }

  private func watchDirectory() {
    try? ensureDirectory()
    let fd = open(GeminiPanel.dir.path, O_EVTONLY)
    guard fd >= 0 else { return }
    let source = DispatchSource.makeFileSystemObjectSource(
      fileDescriptor: fd, eventMask: [.write, .rename, .delete], queue: .main)
    source.setCancelHandler { close(fd) }
    source.setEventHandler { [weak self] in
      guard let self, let current = self.directorySource else { return }
      if current.data.contains(.delete) || current.data.contains(.rename) {
        current.cancel()
        self.directorySource = nil
        self.watchDirectory()
      }
      self.directoryReload?.cancel()
      let work = DispatchWorkItem { [weak self] in self?.reloadWeb() }
      self.directoryReload = work
      DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(150), execute: work)
    }
    directorySource = source
    source.resume()
  }

  func reloadWeb() {
    let rows = GeminiPanel.accounts()
    bound = GeminiPanel.bound
    updateAccounts(rows)
    claude = Self.loadClaude(from: GeminiPanel.dir.appendingPathComponent("claude.json"))
    interval = GeminiPanel.interval
    let enabled = Set(active.map(\.account))
    webPending.formIntersection(enabled)
    webSucceeded.formIntersection(enabled)
    webFailures = webFailures.filter { pair in
      guard let row = rows.first(where: { $0.enabled && $0.account == pair.key }) else { return false }
      return (row.pair?.at ?? 0) <= pair.value.at && row.issueAt <= pair.value.at
    }
    if let progress = webProgress {
      for row in active where webPending.contains(row.account) {
        if (row.pair?.at ?? 0) >= progress.started && row.issueAt <= (row.pair?.at ?? 0) {
          webPending.remove(row.account)
          webSucceeded.insert(row.account)
        } else if row.issueAt >= progress.started {
          webPending.remove(row.account)
        }
      }
      if webPending.isEmpty {
        webTimeout?.cancel()
        webTimeout = nil
        webProgress = nil
      }
    }
    now = Date().timeIntervalSince1970
    updated?()
  }

  static func loadClaude(from url: URL, now: Double = Date().timeIntervalSince1970) -> Pair? {
    guard let data = try? Data(contentsOf: url), data.count < 4096,
      let pair = try? JSONDecoder().decode(Pair.self, from: data), pair.source == "claude",
      (0...604800).contains(now - pair.at) else { return nil }
    let limits = [pair.short, pair.week].compactMap { $0 }
    guard !limits.isEmpty, limits.allSatisfy({ limit in
      (0...100).contains(limit.pct) && limit.reset.map { $0 > 0 && $0 < 1e11 } == true
    }) else { return nil }
    return pair
  }

  deinit {
    timer?.invalidate()
    directorySource?.cancel()
    directoryReload?.cancel()
    webTimeout?.cancel()
  }
  @Published var now = Date().timeIntervalSince1970
  @Published var top = false
  var updated: (() -> Void)?
  var timer: Timer?
  func start() {
    watchDirectory()
    reloadWeb()
    refresh()
    timer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in
      if self?.directorySource == nil { self?.watchDirectory() }
      self?.reloadWeb()
      self?.refresh()
    }
    timer?.tolerance = 4
  }
  private var generation = 0
  func refresh(manual: Bool = false) {
    guard let url = Bundle.main.url(forResource: "usage", withExtension: "py") else { return }
    if busy {
      if manual { pendingRefresh = true }
      return
    }
    generation += 1
    let round = generation
    busy = true
    DispatchQueue.main.asyncAfter(deadline: .now() + 21) { [weak self] in
      guard let self, self.busy, self.generation == round else { return }
      self.generation += 1
      self.online = false
      self.finishLocalRefresh()
    }
    now = Date().timeIntervalSince1970
    if !bound {
      DispatchQueue.global(qos: .utility).async { [weak self] in
        guard let panel = GeminiPanel.readOpenPanel() else { return }
        DispatchQueue.main.async {
          guard let self, !self.bound, (self.standalone?.at ?? 0) <= panel.at else { return }
          self.standalone = panel
          try? GeminiPanel.save(panel)
          self.updated?()
        }
      }
    }
    let jobs = DispatchGroup()
    for source in ["codex", "gemini"] {
      jobs.enter()
      DispatchQueue.global(qos: .utility).async {
        let result = Self.readLocal(source, script: url)
        DispatchQueue.main.async {
          defer { jobs.leave() }
          guard self.generation == round else { return }
          if source == "codex" {
            if let result { self.cx = result.codex }
          } else {
            self.online = result?.gemini != nil
            if let ag = result?.gemini { self.ag = ag }
          }
          self.now = Date().timeIntervalSince1970
          self.updated?()
        }
      }
    }
    jobs.notify(queue: .main) {
      if self.generation == round { self.finishLocalRefresh() }
    }
  }

  private static func readLocal(_ source: String, script: URL) -> Reading? {
    let process = Process()
    let pipe = Pipe()
    process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
    process.arguments = ["-I", "-B", script.path, source]
    process.standardOutput = pipe
    process.standardError = FileHandle.nullDevice
    do {
      try process.run()
      let watchdog = DispatchWorkItem {
        if process.isRunning {
          process.terminate()
          DispatchQueue.global().asyncAfter(deadline: .now() + 1) {
            if process.isRunning { kill(process.processIdentifier, SIGKILL) }
          }
        }
      }
      DispatchQueue.global().asyncAfter(deadline: .now() + 18, execute: watchdog)
      defer { watchdog.cancel() }
      let data = pipe.fileHandleForReading.readDataToEndOfFile()
      process.waitUntilExit()
      return try JSONDecoder().decode(Reading.self, from: data)
    } catch {
      return nil
    }
  }

  private func finishLocalRefresh() {
    busy = false
    if pendingRefresh {
      pendingRefresh = false
      refresh()
    }
    updated?()
  }
}
