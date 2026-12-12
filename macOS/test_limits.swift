import Foundation

@main
struct TestLimits {
  static func main() {
    testDisplayChoices()
    let legacy = #"{"accounts":[{"label":"Example","slot":1,"enabled":true,"account":"abc"}]}"#
    let bindings = try! JSONDecoder().decode(Bindings.self, from: Data(legacy.utf8))
    precondition(bindings.accounts.first?.slot == 1 && bindings.browser == nil)
    precondition(Limit(pct: 0.2, reset: nil).percentage == "<1%")
    precondition(Limit(pct: 99.8, reset: nil).percentage == ">99%")
    precondition(Limit(pct: 75, reset: 100).summary(100) == "待更新")
    let web = Pair(short: nil, week: nil, at: 0, source: "web")
    precondition(!web.delayed(at: 3600, interval: 0))
    precondition(!web.delayed(at: 2100, interval: 30) && web.delayed(at: 2101, interval: 30))
    precondition(!Pair(short: nil, week: nil, at: 0).delayed(at: 9999, interval: 10))
    let cal = Calendar(identifier: .gregorian)
    let now = cal.date(from: DateComponents(year: 2026, month: 12, day: 31, hour: 22))!
    func parse(_ short: String, _ week: String, _ pct: Int = 23) -> Pair? {
      GeminiPanel.parse("当前用量 已使用 \(pct)% 重置时间：\(short) 每周限额 已使用 7% 重置时间：\(week)", at: now)
    }
    let p = parse("06:00", "21:57")!
    precondition(p.short?.pct == 77 && p.week?.pct == 93)
    precondition(p.short?.reset == now.timeIntervalSince1970 + 28800)
    precondition(p.week?.reset == now.timeIntervalSince1970 + 86400 - 180)
    let q = parse("21:59", "1月1日6:00")!
    precondition(q.week?.reset == now.timeIntervalSince1970 + 28800)
    precondition(q.short?.valid(now.timeIntervalSince1970) == false)
    precondition(parse("12:00", "22:30") == nil && parse("23:00", "23:20", 101) == nil)
    print("Swift date and quota tests passed")
  }

  static func testDisplayChoices() {
    let suite = "LocalQuotaTests." + UUID().uuidString
    let defaults = UserDefaults(suiteName: suite)!
    defer { defaults.removePersistentDomain(forName: suite) }
    defaults.set(true, forKey: "ShowInMenuBar")
    let model = Model(preferences: defaults)
    func account(_ n: Int, _ name: String, _ enabled: Bool = true) -> WebAccount {
      WebAccount(account: String(n), label: name, slot: n, enabled: enabled)
    }
    model.updateAccounts([])
    precondition(model.visibleCards.map(\.id) == ["codex", "antigravity", "gemini"])
    precondition(model.width == 508 && model.menuIDs == ["codex"])
    for card in model.cards {
      model.showCards([card.id])
      precondition(model.width == 174 && model.visibleCards.first?.id == card.id)
      model.showCards([])
      precondition(model.visibleCards.count == 1)
    }
    model.showCards(["gemini"])
    model.showMenuCards(["gemini", "claude"])
    model.setMenuPeriod(.both)
    let rows = (1...4).map { account($0, "Account \($0)") }
    model.updateAccounts(rows)
    precondition(model.visibleCards.map(\.id) == ["web:1"])
    precondition(model.menuIDs == ["web:1", "claude"])
    model.showCards(["antigravity", "web:2"])
    let restored = Model(preferences: defaults)
    restored.updateAccounts([account(2, "Renamed"), account(1, "Disabled", false)])
    precondition(restored.width == 341 && restored.visibleCards.last?.title == "Gemini · Renamed")
    precondition(restored.menuIDs == ["claude"] && restored.menuPeriod == .both)
    restored.showCards(["web:2"])
    restored.updateAccounts([account(2, "Off", false)])
    precondition(restored.visibleCards.map(\.id) == ["codex", "antigravity"])
    restored.updateAccounts(rows)
    precondition(restored.visibleCards.count == 6 && restored.width == 675)
    restored.showCards(Set(restored.cards.map(\.id)))
    precondition(restored.visibleCards.count == 7)
    restored.showMenuCards([])
    precondition(Model(preferences: defaults).menuIDs.isEmpty)
    let file = FileManager.default.temporaryDirectory.appendingPathComponent(suite)
    defer { try? FileManager.default.removeItem(at: file) }
    let pair = Pair(short: Limit(pct: 75, reset: 110), week: Limit(pct: 45, reset: 220),
                    at: 90, source: "claude")
    try! JSONEncoder().encode(pair).write(to: file)
    let cached = Model.loadClaude(from: file, now: 100)
    precondition(MenuPeriod.both.text(cached, now: 100) == "75% / 45%")
    precondition(MenuPeriod.short.text(cached, now: 110) == "待更新")
    precondition(MenuPeriod.week.text(cached, now: 110) == "45%")
    precondition(Model.loadClaude(from: file, now: 700000) == nil)
    print("Desktop and menu selections, persistence and Claude cache passed")
  }
}
