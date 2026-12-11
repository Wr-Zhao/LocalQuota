import AppKit
import ApplicationServices

struct WebAccount: Decodable, Identifiable {
    let account: String
    let label: String
    let slot: Int
    let enabled: Bool
    var pair: Pair? = nil
    var id: String { account }
}
struct Bindings: Decodable { let accounts: [WebAccount] }
enum GeminiPanel {
    static var file: URL {
        FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("LocalQuota/Gemini.json")
    }
    static func accounts() -> [WebAccount] {
        let dir=file.deletingLastPathComponent()
        guard let d=try? Data(contentsOf:dir.appendingPathComponent("binding.json")),
              var rows=try? JSONDecoder().decode(Bindings.self,from:d).accounts else { return [] }
        for i in rows.indices {
            let key=rows[i].account
            guard rows[i].enabled, key.count==64, key.allSatisfy({$0.isHexDigit}),
                  let data=try? Data(contentsOf:dir.appendingPathComponent("usage-"+key+".json")),
                  let pair=try? JSONDecoder().decode(Pair.self,from:data), pair.at>Date().timeIntervalSince1970-604800 else {continue}
            rows[i].pair=pair
        }
        return rows
    }
    static var bound: Bool { FileManager.default.fileExists(atPath:file.deletingLastPathComponent().appendingPathComponent("binding.json").path) }
    static func load() -> Pair? {
        guard let d=try? Data(contentsOf:file), let p=try? JSONDecoder().decode(Pair.self,from:d),
              p.at > Date().timeIntervalSince1970-7*86400 else { return nil }
        return p
    }
    static func save(_ p:Pair) throws {
        try FileManager.default.createDirectory(at:file.deletingLastPathComponent(),withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        try JSONEncoder().encode(p).write(to:file,options:.atomic)
    }
    static func parse(_ text:String, at date:Date = Date()) -> Pair? {
        let clean=text.replacingOccurrences(of:"\\s+",with:"",options:.regularExpression)
            .replacingOccurrences(of:"：",with:":").replacingOccurrences(of:"％",with:"%")
        guard let a=clean.range(of:"当前用量"), let b=clean.range(of:"每周限额"), a.upperBound<=b.lowerBound else {return nil}
        let cal=Calendar(identifier:.gregorian)
        func get(_ pattern:String,_ s:String) -> [Int]? {
            guard let re=try? NSRegularExpression(pattern:pattern), let match=re.firstMatch(in:s,range:NSRange(s.startIndex...,in:s)) else {return nil}
            return (1..<match.numberOfRanges).compactMap { i in Range(match.range(at:i),in:s).flatMap{Int(s[$0])} }
        }
        func read(_ s:String,_ weekly:Bool) -> Limit? {
            guard let used=get(#"已使用([0-9]{1,3})%"#,s)?.first, used<=100 else {return nil}
            var c=DateComponents()
            if let t=get(#"重置时间:([0-9]{1,2})月([0-9]{1,2})日?([0-9]{2}):([0-9]{2})"#,s), t.count==4 {
                c.month=t[0]; c.day=t[1]; c.hour=t[2]; c.minute=t[3]
            } else if !weekly, let t=get(#"重置时间:([0-9]{1,2}):([0-9]{2})"#,s), t.count==2 {
                c.hour=t[0]; c.minute=t[1]
            } else {return nil}
            c.second=0
            guard let next=cal.nextDate(after:date,matching:c,matchingPolicy:.strict), next.timeIntervalSince(date)<(weekly ? 8*86400 : 6*3600) else {return nil}
            return Limit(pct:Double(100-used),reset:next.timeIntervalSince1970)
        }
        guard let short=read(String(clean[a.upperBound..<b.lowerBound]),false),
              let week=read(String(clean[b.upperBound...]),true) else {return nil}
        return Pair(short:short,week:week,at:date.timeIntervalSince1970)
    }

    // Never open windows or trigger clicks. Only inspect the Gemini usage panel.
    static func readOpenPanel() -> Pair? {
        guard AXIsProcessTrusted(), let app=NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.GeminiMacOS").first else {return nil}
        let root=AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(root,0.4)
        func attr(_ e:AXUIElement,_ key:String) -> CFTypeRef? {
            var v:CFTypeRef?
            guard AXUIElementCopyAttributeValue(e,key as CFString,&v) == .success else {return nil}
            return v
        }
        guard let windows=attr(root,kAXWindowsAttribute) as? [AXUIElement] else {return nil}
        for win in windows where (attr(win,kAXTitleAttribute) as? String)=="用量限额" {
            var parts=[String](), budget=200
            func visit(_ element:AXUIElement,_ depth:Int) {
                guard depth<16, budget>0 else {return}
                budget-=1
                for key in [kAXTitleAttribute,kAXValueAttribute,kAXDescriptionAttribute] {
                    if let s=attr(element,key) as? String, !s.isEmpty {parts.append(s)}
                }
                for child in attr(element,kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child,depth+1) }
            }
            visit(win,0)
            let text=parts.joined(separator:" ")
            guard text.contains("刚刚") else {continue}
            if let p=parse(text) {return p}
        }
        return nil
    }
}
