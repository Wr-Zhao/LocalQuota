import Foundation

@main
struct TestLimits {
  static func main() {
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
}
