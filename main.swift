import SwiftUI
import AppKit
import Combine

struct Limit: Codable {
    let pct: Double
    let reset: Double?
    func valid(_ now: Double) -> Bool { (reset ?? .infinity) > now }
    func detail(_ now: Double) -> String {
        guard let t = reset else { return "暂无时间" }
        guard t > now else { return "待更新" }
        let m = Int(ceil((t-now)/60))
        if m >= 1440 { return "\(m/1440)天\(m%1440/60)时后" }
        if m >= 60 { return "\(m/60)时\(m%60)分后" }
        return "\(m)分后"
    }
}
struct Pair: Codable {
    let short: Limit?
    let week: Limit?
    let at: Double
}
struct Reading: Decodable {
    let codex: Pair?
    let gemini: Pair?
}

final class Model: ObservableObject {
    @Published var standalone = GeminiPanel.load()
    @Published var cx: Pair?
    @Published var ag: Pair?
    @Published var online = false
    @Published var busy = false
    @Published var now = Date().timeIntervalSince1970
    @Published var top = false
    var updated: (() -> Void)?
    var timer: Timer?
    func start() {
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval:60,repeats:true) { [weak self] _ in self?.refresh() }
        timer?.tolerance = 4
    }
    func refresh() {
        guard !busy, let url = Bundle.main.url(forResource:"usage",withExtension:"py") else { return }
        busy = true
        now = Date().timeIntervalSince1970
        DispatchQueue.global(qos:.utility).async {
            let p = Process(), pipe = Pipe()
            p.executableURL = URL(fileURLWithPath:"/usr/bin/python3")
            p.arguments = ["-I","-B",url.path]
            p.standardOutput = pipe
            p.standardError = FileHandle.nullDevice
            var value: Reading?
            do {
                try p.run()
                let d = pipe.fileHandleForReading.readDataToEndOfFile()
                p.waitUntilExit()
                value = try JSONDecoder().decode(Reading.self,from:d)
            } catch {}
            let result = value
            let panel = GeminiPanel.readOpenPanel()
            DispatchQueue.main.async {
                if let panel {
                    self.standalone = panel
                    try? GeminiPanel.save(panel)
                }
                self.cx = result?.codex
                self.online = result?.gemini != nil
                if let ag = result?.gemini { self.ag = ag }
                self.now = Date().timeIntervalSince1970
                self.busy = false
                self.updated?()
            }
        }
    }
}
let mint = Color(red:0.37,green:0.91,blue:0.77)
let sky = Color(red:0.45,green:0.72,blue:1)
let warm = Color(red:1,green:0.73,blue:0.37)
struct Dial: View {
    let l: Limit?
    let title: String
    let color: Color
    let now: Double
    var body: some View {
        let pct = l.flatMap { $0.valid(now) ? $0.pct : nil }
        let tint = (pct ?? 100) <= 20 ? Color(red:1,green:0.42,blue:0.4) : color
        VStack(spacing:6) {
            ZStack {
                Circle().stroke(.white.opacity(0.1),lineWidth:5)
                Circle().trim(from:0,to:CGFloat((pct ?? 0)/100))
                    .stroke(AngularGradient(colors:[tint.opacity(0.62),tint,tint],center:.center),style:StrokeStyle(lineWidth:5,lineCap:.round))
                    .rotationEffect(.degrees(-90))
                Text(pct.map { $0 > 0 && $0 < 1 ? "<1%" : $0 > 99 && $0 < 100 ? ">99%" : "\(Int($0.rounded()))%" } ?? "—")
                    .font(.system(size:16,weight:.bold,design:.rounded)).monospacedDigit()
            }.frame(width:58,height:58).padding(.bottom,3)
            Text(title).font(.system(size:12,weight:.medium))
            Text(l?.detail(now) ?? "暂无数据").font(.system(size:10.5)).foregroundStyle(.white.opacity(0.69))
        }.frame(width:81).lineLimit(1)
        .help(l?.reset.map { "重置时间  " + Date(timeIntervalSince1970:$0).formatted(date:.abbreviated,time:.shortened) } ?? "没有可用的重置时间")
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
    var status: String {
        if name == "Gemini App" && pair == nil { return "右键导入用量" }
        if loading && pair == nil { return "读取中…" }
        guard let pair else { return offline ? "请打开 Antigravity" : "等待 Codex 用量记录" }
        let date = Date(timeIntervalSince1970:pair.at)
        let df = DateFormatter()
        df.dateFormat = Calendar.current.isDateInToday(date) ? "HH:mm" : "MM/dd HH:mm"
        if name == "Gemini App" { return "快照 " + df.string(from:date) }
        return (offline ? "离线 · 上次 " : "记录于 ") + df.string(from:date)
    }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:6) {
                Image(systemName:symbol).foregroundStyle(color).font(.system(size:14,weight:.bold))
                Text(name).font(.system(size:14,weight:.semibold))
            }
            HStack(spacing:4) {
                Dial(l:pair?.short,title:name == "Gemini App" ? "当前" : "5 小时",color:color,now:now)
                Dial(l:pair?.week,title:"每周",color:color,now:now)
            }.padding(.top,15).opacity(offline && pair != nil ? 0.68 : 1)
            Text(status).font(.system(size:10.5,weight:.medium)).monospacedDigit()
                .foregroundStyle(offline || (now-(pair?.at ?? now)>900) ? warm : .white.opacity(0.60)).padding(.top,9)
        }.frame(width:174)
    }
}
struct Widget: View {
    @ObservedObject var model: Model
    var body: some View {
        HStack(spacing:8) {
            GroupPanel(name:"Codex",symbol:"chevron.left.forwardslash.chevron.right",color:mint,pair:model.cx,now:model.now,offline:false,loading:model.busy)
            Rectangle().fill(.white.opacity(0.14)).frame(width:1,height:143)
            GroupPanel(name:"Gemini · Antigravity",symbol:"sparkle",color:sky,pair:model.ag,now:model.now,offline:!model.online,loading:model.busy)
            Rectangle().fill(.white.opacity(0.14)).frame(width:1,height:143)
            GroupPanel(name:"Gemini App",symbol:"sparkles",color:Color(red:0.76,green:0.65,blue:1),pair:model.standalone,now:model.now,offline:false,loading:false)
        }.foregroundStyle(.white).frame(width:580,height:190)
         .background(RoundedRectangle(cornerRadius:25,style:.continuous)
            .fill(LinearGradient(colors:[Color(red:0.105,green:0.14,blue:0.17),Color(red:0.065,green:0.073,blue:0.102)],startPoint:.topLeading,endPoint:.bottomTrailing)).opacity(0.96))
         .overlay(RoundedRectangle(cornerRadius:25,style:.continuous).strokeBorder(.white.opacity(0.17),lineWidth:1))
         .environment(\.colorScheme,.dark)
    }
}
final class Delegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let model = Model()
    var win: NSWindow!
    var host: NSHostingView<Widget>!
    var monitor: Any?
    var snapshots = 0
    let desktop = NSWindow.Level(rawValue:Int(CGWindowLevelForKey(.desktopIconWindow))+1)
    func applicationDidFinishLaunching(_ note: Notification) {
        host = NSHostingView(rootView:Widget(model:model))
        let size = NSSize(width:580,height:190)
        host.frame = NSRect(origin:.zero,size:size)
        win = NSWindow(contentRect:host.frame,styleMask:.borderless,backing:.buffered,defer:false)
        win.contentView = host
        win.isOpaque=false
        win.backgroundColor = .clear
        win.hasShadow=true
        win.level=desktop
        win.collectionBehavior=[.canJoinAllSpaces,.stationary,.ignoresCycle]
        if !win.setFrameUsingName("LocalQuotaSix") || !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) }) { place() }
        win.setFrameAutosaveName("LocalQuotaSix")
        win.orderFrontRegardless()
        monitor = NSEvent.addLocalMonitorForEvents(matching:[.leftMouseDown,.rightMouseDown]) { [weak self] event in
            guard let self, event.window === self.win else { return event }
            if event.type == .rightMouseDown || event.modifierFlags.contains(.control) {
                NSMenu.popUpContextMenu(self.menu(),with:event,for:self.host)
            } else { self.win.performDrag(with:event) }
            return nil
        }
        NSWorkspace.shared.notificationCenter.addObserver(self,selector:#selector(refresh),name:NSWorkspace.didWakeNotification,object:nil)
        NotificationCenter.default.addObserver(self,selector:#selector(screen),name:NSApplication.didChangeScreenParametersNotification,object:nil)
        model.updated = { [weak self] in self?.verify() }
        model.start()
    }
    @objc func screen() {
        if !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) }) { place() }
    }
    @objc func place() {
        if let r=NSScreen.main?.visibleFrame { win.setFrameOrigin(NSPoint(x:r.maxX-604,y:r.maxY-214)) }
    }
    func menu() -> NSMenu {
        let m=NSMenu()
        func item(_ title:String,_ action:Selector) {
            let it=NSMenuItem(title:title,action:action,keyEquivalent:"")
            it.target=self
            m.addItem(it)
        }
        item("立即刷新",#selector(refresh))
        item(model.top ? "放回桌面" : "窗口置顶",#selector(pin))
        item("移到右上角",#selector(place))
        m.addItem(.separator())
        item("打开 Antigravity",#selector(openAG))
        item("打开 Gemini App",#selector(openNative))
        item("导入 Gemini App 用量…",#selector(importPanel))
        item("从用量面板自动读取（辅助功能）…",#selector(panelAccess))
        item("清除 Gemini App 快照",#selector(clearPanel))
        item("查看 Gemini 网页用量（核对账号）",#selector(openGemini))
        m.addItem(.separator())
        item("退出小组件",#selector(stop))
        return m
    }
    @objc func refresh() { model.refresh() }
    @objc func pin() { model.top.toggle(); win.level=model.top ? .floating : desktop; win.orderFrontRegardless() }
    @objc func openAG() { NSWorkspace.shared.open(URL(fileURLWithPath:"/Applications/Antigravity.app")) }
    @objc func openGemini() { NSWorkspace.shared.open(URL(string:"https://gemini.google.com/usage")!) }
    @objc func openNative() { NSWorkspace.shared.open(URL(fileURLWithPath:"/Applications/Gemini.app")) }
    @objc func panelAccess() {
        let a=NSAlert()
        a.messageText = AXIsProcessTrusted() ? "辅助功能已授权" : "允许读取 Gemini 用量面板？"
        a.informativeText = "可选。macOS 的辅助功能权限允许访问其他应用的界面。此版本仅读取 Gemini 中已打开、刚更新的中文「用量限额」窗口。打开该面板后右键刷新小组件即可。也可以不授权，改用手动导入。"
        a.addButton(withTitle:AXIsProcessTrusted() ? "立即刷新" : "打开系统设置")
        a.addButton(withTitle:"取消")
        NSApp.activate(ignoringOtherApps:true)
        if a.runModal() == .alertFirstButtonReturn {
            if AXIsProcessTrusted() {refresh()} else {
                NSWorkspace.shared.open(URL(string:"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!)
            }
        }
    }
    @objc func clearPanel() {
        try? FileManager.default.removeItem(at:GeminiPanel.file)
        model.standalone=nil
    }
    @objc func importPanel() {
        let a=NSAlert()
        a.messageText="导入独立 Gemini 用量"
        a.informativeText="请先核对账号。粘贴中文用量页的两个周期，或按示例修改已用百分比和重置时间。"
        let field=NSTextField(wrappingLabelWithString:"")
        field.isEditable=true
        field.isSelectable=true
        field.isBordered=true
        field.drawsBackground=true
        field.backgroundColor = .textBackgroundColor
        field.frame=NSRect(x:0,y:0,width:340,height:86)
        field.stringValue="当前用量 已使用 __% 重置时间：__:__\n每周限额 已使用 __% 重置时间：__月__日__:__"
        a.accessoryView=field
        a.window.initialFirstResponder=field
        a.addButton(withTitle:"保存快照")
        a.addButton(withTitle:"取消")
        NSApp.activate(ignoringOtherApps:true)
        while a.runModal() == .alertFirstButtonReturn {
            if let p=GeminiPanel.parse(field.stringValue), (try? GeminiPanel.save(p)) != nil {
                model.standalone=p
                model.now=Date().timeIntervalSince1970
                return
            }
            a.messageText="未保存，请检查已用百分比和重置时间"
        }
    }
    @objc func stop() { NSApp.terminate(nil) }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows flag:Bool) -> Bool {
        place(); win.orderFrontRegardless(); refresh(); return true
    }
    func verify() {
        guard CommandLine.arguments.count == 3, CommandLine.arguments[1]=="--verify", snapshots < 2 else { return }
        let dir=URL(fileURLWithPath:CommandLine.arguments[2],isDirectory:true)
        guard dir.path.hasPrefix("/private/tmp/LocalQuota.") else {return}
        snapshots += 1
        let index=snapshots
        DispatchQueue.main.asyncAfter(deadline:.now()+0.8) {
            let v=self.host!
            guard self.win.isVisible, self.win.isOnActiveSpace, let rep=v.bitmapImageRepForCachingDisplay(in:v.bounds) else { return }
            v.cacheDisplay(in:v.bounds,to:rep)
            try? rep.representation(using:.png,properties:[:])?.write(to:dir.appendingPathComponent("live\(index).png"),options:.withoutOverwriting)
        }
    }
}
let app=NSApplication.shared
let delegate=Delegate()
app.delegate=delegate
app.setActivationPolicy(.accessory)
app.run()
