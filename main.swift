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
    var source: String? = nil
}
struct Reading: Decodable {
    let codex: Pair?
    let gemini: Pair?
}

final class Model: ObservableObject {
    @Published var accounts = GeminiPanel.accounts()
    var active: [WebAccount] { accounts.filter { $0.enabled } }
    var columns: Int { min(4,2+(accounts.isEmpty ? 1 : active.count)) }
    var width: CGFloat { CGFloat(columns*191+7) }
    @Published var standalone = GeminiPanel.load()
    @Published var cx: Pair?
    @Published var ag: Pair?
    @Published var online = false
    @Published var busy = false
    @Published var requested = false
    @Published var notice = ""
    func manualRefresh() {
        guard !requested else {return}
        requested=true
        let start=Date().timeIntervalSince1970
        let dir=GeminiPanel.file.deletingLastPathComponent()
        let web = !active.isEmpty
        if web { try? Data(UUID().uuidString.utf8).write(to:dir.appendingPathComponent("refresh.request"),options:.atomic) }
        notice = web ? "正在请求同步…" : "正在刷新…"
        refresh()
        let count=max(1,active.count)
        func check(_ step:Int) {
            DispatchQueue.main.asyncAfter(deadline:.now()+1) { [weak self] in
                guard let self else {return}
                if web {self.accounts=GeminiPanel.accounts()}
                let fresh=self.active.filter { ($0.pair?.at ?? 0) >= start }.count
                let ack=(try? dir.appendingPathComponent("refresh.ack").resourceValues(forKeys:[.contentModificationDateKey]).contentModificationDate?.timeIntervalSince1970) ?? 0
                if web && fresh<count && (step<3 || (ack>=start-0.1 && step<min(90,24*count))) {
                    check(step+1)
                    return
                }
                self.now=Date().timeIntervalSince1970
                self.notice = !web ? "已检查本机记录" : fresh==count ? "已同步" : ack<start-0.1 ? "请连接 Chrome 扩展" : "部分账号未更新"
                self.requested=false
                let message=self.notice
                DispatchQueue.main.asyncAfter(deadline:.now()+3) { if self.notice==message {self.notice=""} }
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
            let bound = GeminiPanel.bound
            let panel = bound ? nil : GeminiPanel.readOpenPanel()
            DispatchQueue.main.async {
                self.accounts = GeminiPanel.accounts()
                if !GeminiPanel.bound, let panel {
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
        if symbol == "sparkles" && pair == nil { return GeminiPanel.bound ? "等待 Chrome 同步" : "右键绑定账号" }
        if loading && pair == nil { return "读取中…" }
        guard let pair else { return offline ? "请打开 Antigravity" : "等待 Codex 用量记录" }
        let date = Date(timeIntervalSince1970:pair.at)
        let df = DateFormatter()
        df.dateFormat = Calendar.current.isDateInToday(date) ? "HH:mm" : "MM/dd HH:mm"
        if symbol == "sparkles" { return (pair.source == "web" ? (now-pair.at > 1200 ? "同步延迟 " : "网页同步 ") : "快照 ") + df.string(from:date) }
        return (offline ? "离线 · 上次 " : "记录于 ") + df.string(from:date)
    }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:6) {
                Image(systemName:symbol).foregroundStyle(color).font(.system(size:14,weight:.bold))
                Text(name).font(.system(size:14,weight:.semibold)).lineLimit(1).minimumScaleFactor(0.76).frame(maxWidth:symbol == "sparkles" ? 110 : nil)
            }
            HStack(spacing:4) {
                Dial(l:pair?.short,title:symbol == "sparkles" ? "当前" : "5 小时",color:color,now:now)
                Dial(l:pair?.week,title:"每周",color:color,now:now)
            }.padding(.top,15).opacity(offline && pair != nil ? 0.68 : 1)
            Text(status).font(.system(size:10.5,weight:.medium)).monospacedDigit()
                .foregroundStyle(offline || (now-(pair?.at ?? now)>900) ? warm : .white.opacity(0.60)).padding(.top,9)
        }.frame(width:174)
    }
}
struct Widget: View {
    @ObservedObject var model: Model
    var divider: some View { Rectangle().fill(.white.opacity(0.14)).frame(width:1,height:143) }
    func appPanel(_ title:String,_ pair:Pair?) -> some View {
        GroupPanel(name:title,symbol:"sparkles",color:Color(red:0.76,green:0.65,blue:1),pair:pair,now:model.now,offline:false,loading:false)
    }
    var contents: some View {
        HStack(spacing:8) {
            GroupPanel(name:"Codex",symbol:"chevron.left.forwardslash.chevron.right",color:mint,pair:model.cx,now:model.now,offline:false,loading:model.busy)
            divider
            GroupPanel(name:model.columns==2 ? "Antigravity" : "Gemini · Antigravity",symbol:"sparkle",color:sky,pair:model.ag,now:model.now,offline:!model.online,loading:model.busy)
            if model.accounts.isEmpty {
                divider
                appPanel("Gemini App",model.standalone)
            }
            ForEach(model.active) { row in
                divider
                appPanel("Gemini · "+row.label,row.pair)
            }
        }.padding(.horizontal,12).frame(height:190)
    }
    var body: some View {
        Group {
            if model.active.count>2 { ScrollView(.horizontal) { contents } }
            else { contents }
        }.foregroundStyle(.white).frame(width:model.width,height:190)
         .background(RoundedRectangle(cornerRadius:25,style:.continuous)
            .fill(LinearGradient(colors:[Color(red:0.105,green:0.14,blue:0.17),Color(red:0.065,green:0.073,blue:0.102)],startPoint:.topLeading,endPoint:.bottomTrailing)).opacity(0.96))
         .overlay(RoundedRectangle(cornerRadius:25,style:.continuous).strokeBorder(.white.opacity(0.17),lineWidth:1))
         .overlay(alignment:.topTrailing) {
            Button(action:{model.manualRefresh()}) {
                Image(systemName:"arrow.clockwise")
                    .font(.system(size:12,weight:.semibold)).foregroundStyle(.white.opacity(0.95))
                    .rotationEffect(.degrees(model.requested ? 360 : 0))
                    .animation(model.requested ? .linear(duration:0.85).repeatForever(autoreverses:false) : nil,value:model.requested)
                    .frame(width:25,height:25).background(.white.opacity(0.13),in:Circle())
            }.buttonStyle(.plain).accessibilityLabel("立即刷新").help("刷新本机记录，并请求已连接的 Chrome 扩展同步")
             .padding(.trailing,7).padding(.top,6)
         }
         .overlay(alignment:.bottomTrailing) {
            if !model.notice.isEmpty {
                Text(model.notice).font(.system(size:11,weight:.medium)).foregroundStyle(.white)
                    .padding(.vertical,5).frame(width:166).background(Color(white:0.18),in:Capsule())
                    .padding(.trailing,15).padding(.bottom,9)
            }
         }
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
        let size = NSSize(width:model.width,height:190)
        host.frame = NSRect(origin:.zero,size:size)
        win = NSWindow(contentRect:host.frame,styleMask:.borderless,backing:.buffered,defer:false)
        win.contentView = host
        win.isOpaque=false
        win.backgroundColor = .clear
        win.hasShadow=true
        win.level=desktop
        win.collectionBehavior=[.canJoinAllSpaces,.stationary,.ignoresCycle]
        if !win.setFrameUsingName("LocalQuotaSix",force:false) || !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) }) { place() }
        win.setFrameAutosaveName("LocalQuotaSix")
        resize()
        win.orderFrontRegardless()
        monitor = NSEvent.addLocalMonitorForEvents(matching:[.leftMouseDown,.rightMouseDown]) { [weak self] event in
            guard let self, event.window === self.win else { return event }
            if event.type == .rightMouseDown || event.modifierFlags.contains(.control) {
                NSMenu.popUpContextMenu(self.menu(),with:event,for:self.host)
            } else if event.locationInWindow.x >= self.win.frame.width-35 && event.locationInWindow.y >= self.win.frame.height-35 {
                self.model.manualRefresh()
            } else { self.win.performDrag(with:event) }
            return nil
        }
        NSWorkspace.shared.notificationCenter.addObserver(self,selector:#selector(refresh),name:NSWorkspace.didWakeNotification,object:nil)
        NotificationCenter.default.addObserver(self,selector:#selector(screen),name:NSApplication.didChangeScreenParametersNotification,object:nil)
        model.updated = { [weak self] in self?.resize(); self?.verify() }
        model.start()
    }
    func resize() {
        var r=win.frame
        guard r.width != model.width else { return }
        r.origin.x = r.maxX-model.width
        r.size.width=model.width
        win.setFrame(r,display:true)
        screen()
    }
    @objc func screen() {
        if !NSScreen.screens.contains(where: { $0.visibleFrame.contains(win.frame) }) { place() }
    }
    @objc func place() {
        if let r=NSScreen.main?.visibleFrame { win.setFrameOrigin(NSPoint(x:r.maxX-model.width-24,y:r.maxY-214)) }
    }
    func menu() -> NSMenu {
        let m=NSMenu()
        func item(_ title:String,_ action:Selector) {
            let it=NSMenuItem(title:title,action:action,keyEquivalent:"")
            it.target=self
            m.addItem(it)
        }
        item("立即刷新",#selector(manual))
        item(model.top ? "放回桌面" : "窗口置顶",#selector(pin))
        item("移到右上角",#selector(place))
        m.addItem(.separator())
        item("打开 Antigravity",#selector(openAG))
        item("打开 Gemini App",#selector(openNative))
        item("添加或更新 Gemini 账号…",#selector(bindWeb))
        if !model.accounts.isEmpty {
            for row in model.accounts {
                let account=NSMenuItem(title:"显示并同步 · "+row.label+"  (u/"+String(row.slot)+")",action:#selector(toggleAccount(_:)),keyEquivalent:"")
                account.state=row.enabled ? .on : .off
                account.target=self
                account.representedObject=row.account
                m.addItem(account)
            }
            let remove=NSMenuItem(title:"移除 Gemini 账号",action:nil,keyEquivalent:"")
            let sub=NSMenu()
            for row in model.accounts {
                let it=NSMenuItem(title:row.label,action:#selector(removeAccount(_:)),keyEquivalent:"")
                it.representedObject=row.account
                it.target=self
                sub.addItem(it)
            }
            remove.submenu=sub
            m.addItem(remove)
        }
        item("在访达中显示 Chrome 扩展",#selector(showExtension))
        if GeminiPanel.bound {
            item("停用同步并移除所有账号…",#selector(disconnect))
        } else {
            item("导入 Gemini App 用量…",#selector(importPanel))
            item("从用量面板自动读取（辅助功能）…",#selector(panelAccess))
        }
        if !GeminiPanel.bound { item("清除 Gemini App 快照",#selector(clearPanel)) }
        item("查看 Gemini 网页用量（核对账号）",#selector(openGemini))
        m.addItem(.separator())
        item("退出小组件",#selector(stop))
        return m
    }
    @objc func manual() { model.manualRefresh() }
    @objc func refresh() { model.refresh() }
    @objc func pin() { model.top.toggle(); win.level=model.top ? .floating : desktop; win.orderFrontRegardless() }
    @objc func openAG() { NSWorkspace.shared.open(URL(fileURLWithPath:"/Applications/Antigravity.app")) }
    @objc func openGemini() { NSWorkspace.shared.open(URL(string:"https://gemini.google.com/usage")!) }
    @objc func openNative() { NSWorkspace.shared.open(URL(fileURLWithPath:"/Applications/Gemini.app")) }
    @objc func showExtension() {
        if let url = Bundle.main.resourceURL?.appendingPathComponent("extension") {
            NSWorkspace.shared.activateFileViewerSelecting([url])
        }
    }
    func bridge(_ arg:String,_ data:Data = Data()) -> Bool {
        guard let url=Bundle.main.url(forResource:"native-host",withExtension:nil) else {return false}
        let proc=Process(), input=Pipe()
        proc.executableURL=url
        proc.arguments=[arg]
        proc.standardInput=input
        proc.standardError=FileHandle.nullDevice
        do {
            try proc.run()
            input.fileHandleForWriting.write(data)
            input.fileHandleForWriting.closeFile()
            proc.waitUntilExit()
            return proc.terminationStatus==0
        } catch {return false}
    }
    func reloadAccounts() {
        model.accounts=GeminiPanel.accounts()
        resize()
        model.refresh()
    }
    func changeAccount(_ sender:NSMenuItem,_ action:String) {
        guard let key=sender.representedObject as? String,
              let d=try? JSONSerialization.data(withJSONObject:["account":key]) else {return}
        if bridge(action,d) {reloadAccounts()} else {NSSound.beep()}
    }
    @objc func toggleAccount(_ sender:NSMenuItem) {changeAccount(sender,"--toggle")}
    @objc func removeAccount(_ sender:NSMenuItem) {changeAccount(sender,"--remove")}
    @objc func disconnect() {
        let alert=NSAlert()
        alert.messageText="移除所有 Gemini 账号及本机额度缓存？"
        alert.addButton(withTitle:"取消")
        alert.addButton(withTitle:"移除全部")
        NSApp.activate(ignoringOtherApps:true)
        guard alert.runModal() == .alertSecondButtonReturn else {return}
        if bridge("--disconnect") { model.standalone=nil; reloadAccounts() }
    }
    @objc func bindWeb() {
        let a=NSAlert()
        a.messageText="添加或更新 Gemini 账号"
        a.informativeText="请输入 Google 邮箱和 Chrome 的账号序号。默认账号填 0，网址含 /u/1/ 时填 1。同一邮箱再次添加会更新设置。本机保存昵称、邮箱摘要和序号。绑定后需在 Chrome 加载一次扩展，每 10 分钟会短暂打开后台用量页。"
        let label=NSTextField(frame:NSRect(x:0,y:68,width:310,height:24))
        label.placeholderString="显示昵称（最多 16 个字符）"
        let email=NSTextField(frame:NSRect(x:0,y:34,width:310,height:24))
        email.placeholderString="Google 账号邮箱"
        let slot=NSTextField(frame:NSRect(x:0,y:0,width:310,height:24))
        slot.placeholderString="Chrome 账号序号（0–99）"
        let view=NSView(frame:NSRect(x:0,y:0,width:310,height:94))
        view.addSubview(label); view.addSubview(email); view.addSubview(slot)
        label.nextKeyView=email; email.nextKeyView=slot
        a.accessoryView=view
        a.window.initialFirstResponder=label
        a.addButton(withTitle:"绑定并显示扩展")
        a.addButton(withTitle:"取消")
        NSApp.activate(ignoringOtherApps:true)
        while a.runModal() == .alertFirstButtonReturn {
            if let n=Int(slot.stringValue), (0...99).contains(n),
               let d=try? JSONSerialization.data(withJSONObject:["email":email.stringValue,"slot":n,"label":label.stringValue]),
               bridge("--bind",d) {
                try? FileManager.default.removeItem(at:GeminiPanel.file)
                model.standalone=nil
                reloadAccounts()
                showExtension()
                return
            }
            a.messageText="检查邮箱，昵称和账号序号不能重复"
        }
    }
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
