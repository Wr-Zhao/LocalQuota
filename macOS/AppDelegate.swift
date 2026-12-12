import AppKit
import Combine
import SwiftUI

final class WidgetWindow: NSWindow {
  override var canBecomeKey: Bool { true }
}

final class WidgetHost: NSHostingView<Widget> {
  override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

final class Delegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
  let model = Model()
  var win: NSWindow!
  var host: NSHostingView<Widget>!
  var monitor: Any?
  var statusItems: [String: NSStatusItem] = [:]
  #if DEBUG
    var snapshots = 0
  #endif
  func applicationDidFinishLaunching(_ note: Notification) {
    host = WidgetHost(rootView: Widget(model: model))
    let size = NSSize(width: model.width, height: 146)
    host.frame = NSRect(origin: .zero, size: size)
    win = WidgetWindow(
      contentRect: host.frame, styleMask: .borderless, backing: .buffered, defer: false)
    win.contentView = host
    win.isMovableByWindowBackground = true
    win.isOpaque = false
    win.backgroundColor = .clear
    win.hasShadow = true
    win.level = .normal
    // Move with the owning desktop during Spaces transitions, like a normal window.
    win.collectionBehavior = [.managed, .ignoresCycle, .fullScreenNone]
    if !win.setFrameUsingName("LocalQuotaCompact", force: false)
      || !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) })
    {
      place()
    }
    win.setFrameAutosaveName("LocalQuotaCompact")
    resize()
    win.orderFrontRegardless()
    monitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) {
      [weak self] event in
      guard let self, event.window === self.win else { return event }
      if event.type == .leftMouseDown && !event.modifierFlags.contains(.control) {
        self.bringForward()
        return event
      }
      NSMenu.popUpContextMenu(self.menu(), with: event, for: self.host)
      return nil
    }
    NSWorkspace.shared.notificationCenter.addObserver(
      self, selector: #selector(refresh), name: NSWorkspace.didWakeNotification, object: nil)
    NotificationCenter.default.addObserver(
      self, selector: #selector(screen), name: NSApplication.didChangeScreenParametersNotification,
      object: nil)
    updateStatus()
    model.updated = { [weak self] in
      self?.resize()
      self?.updateStatus()
      #if DEBUG
        self?.verify()
      #endif
    }
    model.start()
  }
  func resize() {
    var r = win.frame
    guard r.width != model.width else { return }
    let oldRight = r.maxX
    let screenFrame = win.screen?.visibleFrame
    r.origin.x = oldRight - model.width
    if let area = screenFrame {
      r.origin.x = max(area.minX, min(r.origin.x, area.maxX - model.width))
    }
    r.size.width = model.width
    win.setFrame(r, display: true)
    screen()
  }
  @objc func screen() {
    if !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) }) { place() }
  }
  @objc func place() {
    if let r = NSScreen.main?.visibleFrame {
      win.setFrameOrigin(NSPoint(x: r.maxX - model.width - 24, y: r.maxY - 212))
    }
  }
  func menu() -> NSMenu {
    let m = NSMenu()
    func item(_ title: String, _ action: Selector) {
      let it = NSMenuItem(title: title, action: action, keyEquivalent: "")
      it.target = self
      m.addItem(it)
    }
    item("立即刷新", #selector(manual))
    item(model.top ? "取消置顶" : "窗口置顶", #selector(pin))
    item("移到右上角", #selector(place))
    m.addItem(.separator())
    m.addItem(withTitle: "显示内容", action: nil, keyEquivalent: "").submenu = cardMenu()
    m.addItem(withTitle: "菜单栏显示", action: nil, keyEquivalent: "").submenu = menuBarOptions()
    item("登录时启动", #selector(toggleLogin))
    m.items.last?.state = loginEnabled ? .on : .off
    let interval = NSMenuItem(title: "网页同步频率", action: nil, keyEquivalent: "")
    let options = NSMenu()
    let minutes = model.interval
    for n in [3, 5, 10, 15, 30, 0] {
      let it = NSMenuItem(
        title: n == 0 ? "仅手动" : "每 " + String(n) + " 分钟", action: #selector(setInterval(_:)),
        keyEquivalent: "")
      it.tag = n
      it.target = self
      it.state = n == minutes ? .on : .off
      options.addItem(it)
    }
    interval.submenu = options
    m.addItem(interval)
    m.addItem(.separator())
    item("设置 Claude Code…", #selector(claudeSetup))
    item("打开 Antigravity", #selector(openAG))
    item("打开 Gemini App", #selector(openNative))
    item("添加或更新 Gemini 账号…", #selector(bindWeb))
    if !model.accounts.isEmpty {
      for row in model.accounts {
        let account = NSMenuItem(
          title: "同步 · " + row.label + "  (u/" + String(row.slot) + ")",
          action: #selector(toggleAccount(_:)), keyEquivalent: "")
        account.state = row.enabled ? .on : .off
        account.target = self
        account.representedObject = row.account
        m.addItem(account)
      }
      if !model.active.isEmpty {
        let refresh = NSMenuItem(title: "仅刷新此账号", action: nil, keyEquivalent: "")
        let sub = NSMenu()
        for row in model.active {
          let it = NSMenuItem(title: row.label, action: #selector(refreshAccount(_:)), keyEquivalent: "")
          it.representedObject = row.account
          it.target = self
          sub.addItem(it)
        }
        refresh.submenu = sub
        m.addItem(refresh)
      }
      let remove = NSMenuItem(title: "移除 Gemini 账号", action: nil, keyEquivalent: "")
      let sub = NSMenu()
      for row in model.accounts {
        let it = NSMenuItem(
          title: row.label, action: #selector(removeAccount(_:)), keyEquivalent: "")
        it.representedObject = row.account
        it.target = self
        sub.addItem(it)
      }
      remove.submenu = sub
      m.addItem(remove)
    }
    item("Gemini 网页同步诊断…", #selector(diagnose))
    item("在访达中显示浏览器扩展", #selector(showExtension))
    if GeminiPanel.bound {
      item("停用同步并移除所有账号…", #selector(disconnect))
    } else {
      item("导入 Gemini App 用量…", #selector(importPanel))
      item("从用量面板自动读取（辅助功能）…", #selector(panelAccess))
    }
    if !GeminiPanel.bound { item("清除 Gemini App 快照", #selector(clearPanel)) }
    item("查看 Gemini 网页用量（核对账号）", #selector(openGemini))
    m.addItem(.separator())
    item("退出小组件", #selector(stop))
    return m
  }
  var intervalFile: URL {
    GeminiPanel.file.deletingLastPathComponent().appendingPathComponent("interval")
  }
  @objc func setInterval(_ sender: NSMenuItem) {
    do {
      try FileManager.default.createDirectory(
        at: intervalFile.deletingLastPathComponent(), withIntermediateDirectories: true,
        attributes: [.posixPermissions: 0o700])
      try String(sender.tag).write(to: intervalFile, atomically: true, encoding: .utf8)
      model.interval = sender.tag
    } catch { showError("暂时无法保存同步频率") }
  }
  func showError(_ title: String) {
    let a = NSAlert()
    a.messageText = title
    NSApp.activate(ignoringOtherApps: true)
    a.runModal()
  }
  var loginEnabled: Bool {
    FileManager.default.fileExists(
      atPath: NSString(string: "~/Library/LaunchAgents/local.mac.LocalQuota.plist")
        .expandingTildeInPath)
  }
  @objc func toggleLogin() {
    guard let url = Bundle.main.url(forResource: "login", withExtension: "sh") else { return }
    let task = Process()
    task.executableURL = URL(fileURLWithPath: "/bin/bash")
    task.arguments = [url.path, loginEnabled ? "disable" : "enable"]
    task.terminationHandler = { [weak self] p in
      if p.terminationStatus != 0 {
        DispatchQueue.main.async { self?.showError("无法修改登录启动，请检查应用安装位置。") }
      }
    }
    do { try task.run() } catch { showError("无法启动登录项设置脚本") }
  }
  private func cardItem(_ card: WidgetCard, _ action: Selector, prefix: String = "") -> NSMenuItem {
    let item = NSMenuItem(title: prefix + card.title, action: action, keyEquivalent: "")
    item.target = self
    item.image = card.image(size: 17)
    item.representedObject = card.id
    return item
  }

  func cardMenu() -> NSMenu {
    let menu = NSMenu()
    menu.autoenablesItems = false
    let visible = Set(model.visibleCards.map(\.id))
    for card in model.cards {
      let item = cardItem(card, #selector(onlyCard(_:)), prefix: "只看 ")
      item.state = visible == [card.id] ? .on : .off
      menu.addItem(item)
    }
    menu.addItem(.separator())
    menu.addItem(.sectionHeader(title: "自由组合"))
    for card in model.cards {
      let item = cardItem(card, #selector(toggleCard(_:)))
      item.state = visible.contains(card.id) ? .on : .off
      item.isEnabled = visible != [card.id]
      menu.addItem(item)
    }
    menu.addItem(.separator())
    menu.addItem(withTitle: "显示全部", action: #selector(showAll), keyEquivalent: "").target = self
    menu.addItem(withTitle: "恢复默认（收起 Claude）", action: #selector(showDefault), keyEquivalent: "").target = self
    return menu
  }

  @objc func onlyCard(_ sender: NSMenuItem) {
    if let id = sender.representedObject as? String { model.showCards([id]) }
  }
  @objc func toggleCard(_ sender: NSMenuItem) {
    guard let id = sender.representedObject as? String else { return }
    model.showCards(Set(model.visibleCards.map(\.id)).symmetricDifference([id]))
  }
  @objc func showAll() { model.showCards(Set(model.cards.map(\.id))) }
  @objc func showDefault() { model.showCards(Set(model.cards.map(\.id)).subtracting(["claude"])) }

  func menuBarOptions() -> NSMenu {
    let menu = NSMenu()
    menu.addItem(.sectionHeader(title: "显示来源（可多选）"))
    for card in model.cards {
      let item = cardItem(card, #selector(toggleMenuCard(_:)))
      item.state = model.menuIDs.contains(card.id) ? .on : .off
      menu.addItem(item)
    }
    menu.addItem(withTitle: "全部隐藏", action: #selector(hideMenuCards), keyEquivalent: "").target = self
    menu.addItem(.separator())
    menu.addItem(.sectionHeader(title: "显示周期"))
    for period in MenuPeriod.allCases {
      let item = menu.addItem(withTitle: period.title, action: #selector(selectPeriod(_:)), keyEquivalent: "")
      item.target = self
      item.representedObject = period.rawValue
      item.state = model.menuPeriod == period ? .on : .off
    }
    return menu
  }

  @objc func toggleMenuCard(_ sender: NSMenuItem) {
    guard let id = sender.representedObject as? String else { return }
    model.showMenuCards(model.menuIDs.symmetricDifference([id]))
  }
  @objc func hideMenuCards() { model.showMenuCards([]) }
  @objc func selectPeriod(_ sender: NSMenuItem) {
    if let name = sender.representedObject as? String, let period = MenuPeriod(rawValue: name) {
      model.setMenuPeriod(period)
    }
  }

  func updateStatus() {
    let selected = model.cards.filter { model.menuIDs.contains($0.id) }
    for id in Set(statusItems.keys).subtracting(selected.map(\.id)) {
      if let item = statusItems.removeValue(forKey: id) { NSStatusBar.system.removeStatusItem(item) }
    }
    for card in selected {
      if statusItems[card.id] == nil {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItems[card.id] = item
        item.button?.image = card.image(size: 18)
        item.button?.imagePosition = .imageLeading
        item.button?.target = self
        item.button?.action = #selector(openMenu(_:))
      }
      guard let button = statusItems[card.id]?.button else { continue }
      let pair = card.reading(in: model)
      let short = pair?.short?.summary(model.now) ?? "—"
      let week = pair?.week?.summary(model.now) ?? "—"
      var tip = "\(card.title) · \(card.shortTitle)剩余 \(short) · 每周剩余 \(week)"
      var warning: String?
      switch card {
      case .web(let row):
        if let issue = model.webIssue(row) { warning = issue }
        else if pair?.delayed(at: model.now, interval: model.interval) == true { warning = "同步延迟" }
        else if let pair, pair.source != "web" { warning = "快照" }
      case .gemini where pair != nil: warning = "快照"
      case .antigravity where !model.online: warning = "离线"
      case .claude where pair == nil: tip += " · 等待 Claude Code 额度"
      default: break
      }
      button.title = " " + model.menuPeriod.text(pair, now: model.now) + (warning == nil ? "" : " ⚠︎")
      if let warning { tip += " · " + warning }
      if let pair {
        let recorded = Date(timeIntervalSince1970: pair.at)
        tip += " · " + recorded.formatted(date: .abbreviated, time: .shortened)
      }
      button.toolTip = tip
      button.setAccessibilityLabel(tip)
    }
  }

  @objc func openMenu(_ button: NSStatusBarButton) {
    let m = menu()
    var summary: [NSMenuItem] = []
    let now = Date().timeIntervalSince1970
    func addSummary(_ title: String, _ pair: Pair?, period: String = "5 小时", issue: String? = nil) {
      let shortText = pair?.short?.summary(now) ?? "—"
      let weekText = pair?.week?.summary(now) ?? "—"
      let note = issue.map { " · " + $0 } ?? ""
      let it = NSMenuItem(
        title: "\(title)  \(period) \(shortText) · 每周 \(weekText)\(note)", action: nil,
        keyEquivalent: "")
      it.isEnabled = false
      summary.append(it)
    }
    addSummary("Codex", model.cx)
    addSummary("Antigravity", model.ag, issue: model.online ? nil : "离线")
    if !model.bound, let snapshot = model.standalone {
      addSummary("Gemini App", snapshot, period: "当前", issue: "快照")
    }
    for row in model.active {
      let delayed = row.pair?.delayed(at: now, interval: model.interval) == true
      let snapshot = row.pair != nil && row.pair?.source != "web"
      let note = [model.webIssue(row), snapshot ? "快照" : nil, delayed ? "同步延迟" : nil].compactMap { $0 }
        .joined(separator: " · ")
      addSummary("Gemini · " + row.label, row.pair, period: "当前", issue: note.isEmpty ? nil : note)
    }
    if model.menuIDs.contains("claude") || model.visibleCards.contains(where: { $0.id == "claude" }) {
      addSummary("Claude", model.claude, issue: model.claude == nil ? "等待 Claude Code 额度" : nil)
    }
    for (index, item) in summary.enumerated() { m.insertItem(item, at: index) }
    m.insertItem(.separator(), at: summary.count)
    m.popUp(positioning: nil, at: NSPoint(x: 0, y: button.bounds.maxY + 4), in: button)
  }
  @objc func manual() { model.manualRefresh() }
  @objc func refreshAccount(_ sender: NSMenuItem) {
    if let account = sender.representedObject as? String { model.manualRefresh(account: account) }
  }
  @objc func refresh() { model.refresh() }
  private func bringForward() {
    NSApp.activate()
    win.makeKeyAndOrderFront(nil)
    win.orderFrontRegardless()
  }
  @objc func pin() {
    model.top.toggle()
    win.level = model.top ? .floating : .normal
    win.orderFrontRegardless()
  }
  func launch(_ id: String, fallback: String? = nil) {
    if let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) {
      NSWorkspace.shared.open(url)
      return
    }
    if let fallback, Bundle(path: fallback)?.bundleIdentifier == id {
      NSWorkspace.shared.open(URL(fileURLWithPath: fallback))
      return
    }
    showError("未找到该应用，请确认已经安装")
  }
  @objc func openAG() {
    launch("com.google.antigravity", fallback: "/Applications/Antigravity.app")
  }
  @objc func openGemini() {
    let slot = model.active.first?.slot ?? 0
    NSWorkspace.shared.open(
      URL(string: "https://gemini.google.com/usage?authuser=" + String(slot))!)
  }
  @objc func openNative() {
    launch("com.google.GeminiMacOS", fallback: "/Applications/Gemini.app")
  }
  @objc func diagnose() {
    let a = NSAlert()
    let name = GeminiPanel.bindings?.browser ?? "Chrome"
    let rows = GeminiPanel.accounts().filter { $0.enabled }
    a.messageText = rows.isEmpty ? "未启用网页同步" : name + (GeminiPanel.connected ? " 扩展已连接" : " 扩展未连接")
    var lines = rows.map { row in
      row.label + " (u/" + String(row.slot) + ") · "
        + (row.issue ?? (row.pair?.source == "web" ? "已收到网页数据" : "等待同步"))
    }
    lines.append("在同一浏览器用户配置中登录所选账号，至少保留一个普通窗口。若登录顺序改变，请核对用量页的账号序号。")
    lines.append("首次连接请进入扩展管理页，开启开发者模式，加载下方文件夹。升级后请重新加载扩展，点击扩展图标同步。")
    if let path = Bundle.main.resourceURL?.appendingPathComponent("extension").path {
      lines.append((path as NSString).abbreviatingWithTildeInPath)
    }
    a.informativeText = lines.joined(separator: "\n")
    a.addButton(withTitle: "关闭")
    a.addButton(withTitle: "显示扩展文件夹")
    NSApp.activate(ignoringOtherApps: true)
    if a.runModal() == .alertSecondButtonReturn { showExtension() }
  }
  @objc func showExtension() {
    if let url = Bundle.main.resourceURL?.appendingPathComponent("extension") {
      NSWorkspace.shared.activateFileViewerSelecting([url])
    }
  }
  var bridgeError = ""
  func bridge(_ arg: String, _ data: Data = Data()) -> Bool {
    guard let url = Bundle.main.url(forResource: "native-host", withExtension: nil) else {
      return false
    }
    let proc = Process()
    let input = Pipe()
    proc.executableURL = url
    proc.arguments = [arg]
    proc.standardInput = input
    let errors = Pipe()
    bridgeError = "请检查应用安装位置和写入权限"
    proc.standardError = errors
    do {
      try proc.run()
      input.fileHandleForWriting.write(data)
      input.fileHandleForWriting.closeFile()
      let errorText = String(
        decoding: errors.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self
      ).trimmingCharacters(in: .whitespacesAndNewlines)
      proc.waitUntilExit()
      if !errorText.isEmpty && errorText.count < 80 { bridgeError = errorText }
      return proc.terminationStatus == 0
    } catch { return false }
  }
  func reloadAccounts() {
    model.reloadWeb()
    model.refresh()
  }
  func changeAccount(_ sender: NSMenuItem, _ action: String) {
    guard let key = sender.representedObject as? String,
      let d = try? JSONSerialization.data(withJSONObject: ["account": key])
    else { return }
    if bridge(action, d) { reloadAccounts() } else { NSSound.beep() }
  }
  @objc func toggleAccount(_ sender: NSMenuItem) { changeAccount(sender, "--toggle") }
  @objc func removeAccount(_ sender: NSMenuItem) { changeAccount(sender, "--remove") }
  @objc func disconnect() {
    let alert = NSAlert()
    alert.messageText = "移除所有 Gemini 账号及本机额度缓存？"
    alert.addButton(withTitle: "取消")
    alert.addButton(withTitle: "移除全部")
    NSApp.activate(ignoringOtherApps: true)
    guard alert.runModal() == .alertSecondButtonReturn else { return }
    if bridge("--disconnect") {
      model.standalone = nil
      reloadAccounts()
    }
  }
  @objc func bindWeb() {
    let a = NSAlert()
    a.messageText = "添加或更新 Gemini 账号"
    a.informativeText =
      "请输入 Google 邮箱和浏览器账号序号。默认账号填 0，网址含 /u/1/ 时填 1。同一邮箱再次添加会更新设置。本机保存昵称、邮箱摘要和序号。所选浏览器用于全部账号，需加载一次扩展，按设定频率短暂打开后台用量页。"
    let label = NSTextField(frame: NSRect(x: 0, y: 68, width: 310, height: 24))
    label.placeholderString = "显示昵称（最多 16 个字符）"
    let email = NSTextField(frame: NSRect(x: 0, y: 34, width: 310, height: 24))
    email.placeholderString = "Google 账号邮箱"
    let slot = NSTextField(frame: NSRect(x: 0, y: 0, width: 310, height: 24))
    slot.placeholderString = "浏览器账号序号（0–99）"
    let browser = NSPopUpButton(frame: NSRect(x: 0, y: 102, width: 310, height: 26))
    browser.addItems(withTitles: [
      "Chrome", "Edge", "Brave", "Arc", "Chromium", "Chrome Beta", "Chrome Canary",
    ])
    browser.selectItem(withTitle: GeminiPanel.bindings?.browser ?? "Chrome")
    let view = NSView(frame: NSRect(x: 0, y: 0, width: 310, height: 132))
    view.addSubview(browser)
    view.addSubview(label)
    view.addSubview(email)
    view.addSubview(slot)
    label.nextKeyView = email
    email.nextKeyView = slot
    a.accessoryView = view
    a.window.initialFirstResponder = label
    a.addButton(withTitle: "绑定并显示扩展")
    a.addButton(withTitle: "取消")
    NSApp.activate(ignoringOtherApps: true)
    while a.runModal() == .alertFirstButtonReturn {
      guard let n = Int(slot.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)),
        (0...99).contains(n)
      else {
        a.messageText = "账号序号应为 0 到 99"
        continue
      }
      if let d = try? JSONSerialization.data(withJSONObject: [
        "email": email.stringValue, "slot": n, "label": label.stringValue,
        "browser": browser.titleOfSelectedItem ?? "Chrome",
      ]),
        bridge("--bind", d)
      {
        try? FileManager.default.removeItem(at: GeminiPanel.file)
        model.standalone = nil
        reloadAccounts()
        showExtension()
        return
      }
      a.messageText = bridgeError
    }
  }
  @objc func claudeSetup() {
    let alert = NSAlert()
    alert.messageText = "接入 Claude Code 额度"
    alert.informativeText = "接入会在 Claude Code 的 settings.json 中添加 statusLine，不覆盖已有的自定义状态栏。收到回复且账号提供额度后，仅在本机保存剩余额度、重置时间和记录时间。断开会移除此设置并清除 Claude 缓存。"
    alert.addButton(withTitle: "接入")
    alert.addButton(withTitle: "取消")
    alert.addButton(withTitle: "断开接入")
    NSApp.activate()
    let response = alert.runModal()
    guard response == .alertFirstButtonReturn || response == .alertThirdButtonReturn,
      let script = Bundle.main.url(forResource: "claude_status", withExtension: "py") else { return }
    let task = Process()
    let output = Pipe()
    task.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
    task.arguments = ["-I", "-B", script.path, response == .alertFirstButtonReturn ? "--enable" : "--disable"]
    task.standardOutput = output
    task.standardError = FileHandle.nullDevice
    do {
      try task.run()
      let result = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
      task.waitUntilExit()
      if task.terminationStatus == 0 && response == .alertFirstButtonReturn {
        model.showCards(Set(model.visibleCards.map(\.id)).union(["claude"]))
      }
      model.reloadWeb()
      showError(result.isEmpty ? "未能更新 Claude Code 设置" : result.trimmingCharacters(in: .newlines))
    } catch { showError("无法启动 Claude Code 设置脚本") }
  }

  @objc func panelAccess() {
    let a = NSAlert()
    a.messageText = AXIsProcessTrusted() ? "辅助功能已授权" : "允许读取 Gemini 用量面板？"
    a.informativeText =
      "可选。macOS 的辅助功能权限允许访问其他应用的界面。此版本仅读取 Gemini 中已打开、刚更新的中文「用量限额」窗口。打开该面板后右键刷新小组件即可。也可以不授权，改用手动导入。"
    a.addButton(withTitle: AXIsProcessTrusted() ? "立即刷新" : "打开系统设置")
    a.addButton(withTitle: "取消")
    NSApp.activate(ignoringOtherApps: true)
    if a.runModal() == .alertFirstButtonReturn {
      if AXIsProcessTrusted() {
        refresh()
      } else {
        NSWorkspace.shared.open(
          URL(
            string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!
        )
      }
    }
  }
  @objc func clearPanel() {
    try? FileManager.default.removeItem(at: GeminiPanel.file)
    model.standalone = nil
  }
  @objc func importPanel() {
    let a = NSAlert()
    a.messageText = "导入独立 Gemini 用量"
    a.informativeText = "请先核对账号。粘贴中文用量页的两个周期，或按示例修改已用百分比和重置时间。"
    let field = NSTextField(wrappingLabelWithString: "")
    field.isEditable = true
    field.isSelectable = true
    field.isBordered = true
    field.drawsBackground = true
    field.backgroundColor = .textBackgroundColor
    field.frame = NSRect(x: 0, y: 0, width: 340, height: 86)
    field.stringValue = "当前用量 已使用 __% 重置时间：__:__\n每周限额 已使用 __% 重置时间：__月__日__:__"
    a.accessoryView = field
    a.window.initialFirstResponder = field
    a.addButton(withTitle: "保存快照")
    a.addButton(withTitle: "取消")
    NSApp.activate(ignoringOtherApps: true)
    while a.runModal() == .alertFirstButtonReturn {
      if let p = GeminiPanel.parse(field.stringValue), (try? GeminiPanel.save(p)) != nil {
        model.standalone = p
        model.now = Date().timeIntervalSince1970
        return
      }
      a.messageText = "未保存，请检查已用百分比和重置时间"
    }
  }
  @objc func stop() { NSApp.terminate(nil) }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    bringForward()
    refresh()
    return true
  }
  #if DEBUG
    func verify() {
      guard CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--verify", snapshots < 2
      else { return }
      let dir = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)
      guard dir.path.hasPrefix("/private/tmp/LocalQuota.") else { return }
      snapshots += 1
      let index = snapshots
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
        let v = self.host!
        guard self.win.isVisible, self.win.isOnActiveSpace,
          let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds)
        else { return }
        v.cacheDisplay(in: v.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(
          to: dir.appendingPathComponent("live\(index).png"), options: .withoutOverwriting)
      }
    }
  #endif
}
