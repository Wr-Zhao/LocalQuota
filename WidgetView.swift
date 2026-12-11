import AppKit
import Combine
import SwiftUI

let mint = Color(red: 0.37, green: 0.91, blue: 0.77)
let sky = Color(red: 0.45, green: 0.72, blue: 1)
let warm = Color(red: 1, green: 0.73, blue: 0.37)
struct Dial: View {
  let l: Limit?
  let title: String
  let color: Color
  let now: Double
  var body: some View {
    let pct = l.flatMap { $0.valid(now) ? $0.pct : nil }
    let tint = (pct ?? 100) <= 20 ? Color(red: 1, green: 0.42, blue: 0.4) : color
    VStack(spacing: 3) {
      ZStack {
        Circle().stroke(.white.opacity(0.1), lineWidth: 4)
        Circle().trim(from: 0, to: CGFloat((pct ?? 0) / 100))
          .stroke(
            AngularGradient(colors: [tint.opacity(0.62), tint, tint], center: .center),
            style: StrokeStyle(lineWidth: 4, lineCap: .round)
          )
          .rotationEffect(.degrees(-90))
        Text(pct == nil ? "—" : l?.percentage ?? "—")
          .font(.system(size: 14, weight: .bold, design: .rounded)).monospacedDigit()
      }.frame(width: 49, height: 49).padding(.bottom, 2)
      Text(title).font(.system(size: 11, weight: .medium))
      Text(l?.detail(now) ?? "暂无数据").font(.system(size: 10.5)).foregroundStyle(.white.opacity(0.69))
    }.frame(width: 70).lineLimit(1)
      .help(
        l?.reset.map {
          "重置时间  " + Date(timeIntervalSince1970: $0).formatted(date: .abbreviated, time: .shortened)
        } ?? "没有可用的重置时间")
  }
}
struct GroupPanel: View {
  let name: String
  let symbol: String
  let color: Color
  let pair: Pair?
  let now: Double
  let offline: Bool
  let loading: Bool
  var issue: String? = nil
  var syncing = false
  var synced = false
  var reservesRefreshSpace = false
  var scrollingWidth: CGFloat? = nil
  @State private var nearRefreshButton = false
  var retry: (() -> Void)? = nil
  var interval: Int = 10
  private static let clock: DateFormatter = {
    let f = DateFormatter()
    f.dateFormat = "HH:mm"
    return f
  }()
  private static let dated: DateFormatter = {
    let f = DateFormatter()
    f.dateFormat = "MM/dd HH:mm"
    return f
  }()
  private static let codexIcon: NSImage? = {
    for id in ["com.openai.codex", "com.openai.chat"] {
      guard let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) else {
        continue
      }
      let path = app.appendingPathComponent("Contents/Resources/icon-codex-dark-color.png")
      if let image = NSImage(contentsOf: path) { return image }
      if app.lastPathComponent == "Codex.app" { return NSWorkspace.shared.icon(forFile: app.path) }
    }
    return nil
  }()
  var status: String {
    if syncing { return "正在同步…" }
    if let issue, pair == nil { return issue }
    if symbol == "sparkles" && pair == nil { return name == "Gemini App" ? "右键绑定账号" : "等待浏览器同步" }
    if loading && pair == nil { return "读取中…" }
    guard let pair else { return offline ? "请打开 Antigravity" : "等待 Codex 用量记录" }
    let date = Date(timeIntervalSince1970: pair.at)
    let df = Calendar.current.isDateInToday(date) ? Self.clock : Self.dated
    if let issue {
      return issue + " · " + (pair.source == "web" ? "" : "快照 ") + df.string(from: date)
    }
    if symbol == "sparkles" {
      let late = pair.delayed(at: now, interval: interval)
      return (pair.source == "web" ? (late ? "同步延迟 " : synced ? "✓ 网页同步 " : "网页同步 ") : "快照 ") + df.string(from: date)
    }
    return (offline ? "离线 · 上次 " : "记录于 ") + df.string(from: date)
  }
  private var stale: Bool {
    guard let pair else { return false }
    if symbol == "sparkles" {
      return pair.delayed(at: now, interval: interval)
    }
    return now - pair.at > 900
  }
  private var statusLabel: some View {
    Text(status).font(.system(size: 10.5, weight: .medium)).monospacedDigit()
      .foregroundStyle(syncing || issue != nil || offline || stale ? warm : .white.opacity(0.62))
      .lineLimit(1).minimumScaleFactor(0.8)
  }
  var body: some View {
    VStack(spacing: 0) {
      HStack(spacing: 4) {
        if name == "Codex", let image = Self.codexIcon {
          Image(nsImage: image).resizable().interpolation(.high).scaledToFit().frame(
            width: 19, height: 19)
        } else {
          Image(systemName: symbol).foregroundStyle(color).font(.system(size: 12, weight: .bold))
        }
        Text(name).font(.system(size: 12.5, weight: .semibold)).lineLimit(1).minimumScaleFactor(
          0.76
        ).frame(maxWidth: symbol == "sparkles" ? 97 : nil)
      }.frame(height: 19).padding(.trailing, (reservesRefreshSpace || nearRefreshButton) ? 24 : 0)
      HStack(spacing: 4) {
        Dial(l: pair?.short, title: symbol == "sparkles" ? "当前" : "5 小时", color: color, now: now)
        Dial(l: pair?.week, title: "每周", color: color, now: now)
      }.padding(.top, 8).opacity(pair == nil ? 1 : issue != nil || (symbol == "sparkles" && stale) ? 0.55 : offline ? 0.68 : 1)
      Group {
        if let retry, issue != nil, !syncing {
          Button(action: retry) { statusLabel }.buttonStyle(.plain).help("仅刷新此账号")
        } else {
          statusLabel
        }
      }.padding(.top, 5)
    }.frame(width: 150)
      .onGeometryChange(for: Bool.self) { geometry in
        guard let scrollingWidth else { return false }
        let center = geometry.frame(in: .named("quotaViewport")).midX
        return center > scrollingWidth - 99 && center < scrollingWidth + 15
      } action: { nearRefreshButton = $0 }
  }
}
private struct RefreshButtonStyle: ButtonStyle {
  @State private var hovered = false

  func makeBody(configuration: Configuration) -> some View {
    configuration.label.frame(width: 28, height: 28)
      .background(.white.opacity(hovered ? 0.24 : 0.13), in: Circle())
      .contentShape(Circle())
      .scaleEffect(configuration.isPressed ? 0.90 : 1)
      .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
      .animation(.easeOut(duration: 0.12), value: hovered)
      .onHover { hovered = $0 }
  }
}

private struct RefreshGlyph: View {
  let spinning: Bool
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @State private var started: Date?
  @State private var stopped: Date?
  private let stopDuration = 0.45
  private let speed = 360.0 / 0.85

  private func angle(_ date: Date) -> Double {
    guard let started else { return 0 }
    guard let stopped else { return max(0, date.timeIntervalSince(started)) * speed }
    let last = stopped.timeIntervalSince(started) * speed
    let end = ceil(last / 360) * 360
    let fraction = min(1, max(0, date.timeIntervalSince(stopped) / stopDuration))
    return last + (end - last) * (1 - pow(1 - fraction, 3))
  }

  var body: some View {
    TimelineView(.animation(paused: started == nil || reduceMotion)) { timeline in
      Image(systemName: "arrow.clockwise")
        .font(.system(size: 12, weight: .semibold)).foregroundStyle(.white.opacity(0.95))
        .rotationEffect(.degrees(reduceMotion ? 0 : angle(timeline.date)))
    }.onChange(of: spinning, initial: true) { _, active in
      if active {
        stopped = nil
        started = Date()
      } else if started != nil {
        let end = Date()
        stopped = end
        DispatchQueue.main.asyncAfter(deadline: .now() + stopDuration) {
          if stopped == end { started = nil }
        }
      }
    }
  }
}

struct Widget: View {
  @ObservedObject var model: Model
  var divider: some View { Rectangle().fill(.white.opacity(0.14)).frame(width: 1, height: 115) }
  func appPanel(_ title: String, _ pair: Pair?, _ issue: String? = nil,
    account: String? = nil, rightmost: Bool = true) -> some View {
    let key = account ?? ""
    let retry: (() -> Void)? = account.map { id in { model.manualRefresh(account: id) } }
    return
    GroupPanel(
      name: title, symbol: "sparkles", color: Color(red: 0.76, green: 0.65, blue: 1), pair: pair,
      now: model.now, offline: false, loading: false, issue: issue,
      syncing: model.webPending.contains(key), synced: model.webSucceeded.contains(key),
      reservesRefreshSpace: rightmost, scrollingWidth: model.active.count > 2 ? model.width : nil,
      retry: retry, interval: model.interval)
  }
  var contents: some View {
    HStack(spacing: 8) {
      GroupPanel(
        name: "Codex", symbol: "chevron.left.forwardslash.chevron.right", color: mint,
        pair: model.cx, now: model.now, offline: false, loading: model.busy)
      divider
      GroupPanel(
        name: model.columns == 2 ? "Antigravity" : "Gemini · Antigravity", symbol: "sparkle",
        color: sky, pair: model.ag, now: model.now, offline: !model.online, loading: model.busy,
        reservesRefreshSpace: model.columns == 2)
      if model.accounts.isEmpty {
        divider
        if model.bound {
          appPanel("Gemini", nil, "绑定异常 · 请检查配置")
        } else {
          appPanel("Gemini App", model.standalone)
        }
      }
      ForEach(model.active) { row in
        divider
        appPanel("Gemini · " + row.label, row.pair, model.webIssue(row), account: row.account,
          rightmost: model.active.count <= 2 && row.id == model.active.last?.id)
      }
    }.padding(.horizontal, 12).frame(height: 146)
  }
  var body: some View {
    Group {
      if model.active.count > 2 { ScrollView(.horizontal) { contents } } else { contents }
    }.foregroundStyle(.white).frame(width: model.width, height: 146)
      .coordinateSpace(name: "quotaViewport")
      .background(
        RoundedRectangle(cornerRadius: 21, style: .continuous)
          .fill(
            LinearGradient(
              colors: [
                Color(red: 0.105, green: 0.14, blue: 0.17),
                Color(red: 0.065, green: 0.073, blue: 0.102),
              ], startPoint: .topLeading, endPoint: .bottomTrailing)
          ).opacity(0.96)
      )
      .overlay(
        RoundedRectangle(cornerRadius: 21, style: .continuous).strokeBorder(
          .white.opacity(0.17), lineWidth: 1)
      )
      .overlay(alignment: .topTrailing) {
        Button(action: { model.manualRefresh() }) {
          RefreshGlyph(spinning: model.refreshing)
        }.buttonStyle(RefreshButtonStyle()).accessibilityLabel("立即刷新")
          .help("刷新本机额度和 Gemini 网页额度").padding(.trailing, 6).padding(.top, 6)
      }
      .environment(\.colorScheme, .dark)
  }
}
