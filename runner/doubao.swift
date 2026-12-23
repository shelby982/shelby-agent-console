// macOS Accessibility only. Never send global keystrokes or touch the clipboard.
import Cocoa

func fail(_ message:String) -> Never {
    FileHandle.standardError.write(Data(message.utf8))
    exit(1)
}
guard AXIsProcessTrusted(), let client = NSRunningApplication.runningApplications(withBundleIdentifier:"com.bot.pc.doubao").first else {
    fail("请检查豆包登录状态和调度宿主的辅助功能权限")
}
let app = AXUIElementCreateApplication(client.processIdentifier)
func get(_ a:AXUIElement,_ k:String)->AnyObject? {
    var v:CFTypeRef?
    AXUIElementCopyAttributeValue(a,k as CFString,&v)
    return v
}
func attr(_ a:AXUIElement,_ key:String)->String { get(a,"AX"+key) as? String ?? "" }
func nodes()->[AXUIElement] {
    var result=[AXUIElement]()
    func visit(_ a:AXUIElement) {
        if ["AXButton","AXTextArea","AXStaticText"].contains(attr(a,"Role")) { result.append(a) }
        for x in get(a,"AXChildren") as? [AXUIElement] ?? [] { visit(x) }
    }
    if let w=(get(app,"AXWindows") as? [AXUIElement])?.first { visit(w) }
    return result
}
func waitFor(_ check:([AXUIElement])->Bool)->[AXUIElement] {
    for _ in 0..<15 {
        let list=nodes()
        if check(list) { return list }
        Thread.sleep(forTimeInterval:0.35)
    }
    fail("未找到可操作的新对话或发送按钮")
}
func editor(_ list:[AXUIElement])->AXUIElement? {
    let fields=list.filter{attr($0,"Role")=="AXTextArea"}
    return fields.count==1 ? fields.first : nil
}
func button(_ list:[AXUIElement],_ label:String)->AXUIElement? {
    list.first{attr($0,"Role")=="AXButton" && (attr($0,"Title").hasPrefix(label) || attr($0,"Description")==label)}
}
func press(_ a:AXUIElement?) {
    guard let a=a, AXUIElementPerformAction(a,"AXPress" as CFString) == .success else { fail("豆包按钮不可操作") }
}
func compact(_ s:String)->String { s.filter{!$0.isWhitespace} }
AXUIElementSetAttributeValue(app,"AXManualAccessibility" as CFString,kCFBooleanTrue)
let prompt=String(decoding:FileHandle.standardInput.readDataToEndOfFile(),as:UTF8.self)
let id=UUID().uuidString.prefix(10).replacingOccurrences(of:"-",with:"")
let start="BEGIN"+id, end="END"+id
let msg=prompt+"\n回答格式要求：首行仅写 "+start+"，末行仅写 "+end+"，两行之间写完整答案。只用纯文本，所有段落间的空行均用单独一行 BLANK\(id) 表示，由调用方恢复为空行。不要重复问题。"
let initial=waitFor{button($0,"新对话") != nil}
for down in [true,false] {
    let event=CGEvent(keyboardEventSource:nil,virtualKey:40,keyDown:down)!
    event.flags=[.maskCommand,.maskShift]
    event.postToPid(client.processIdentifier)
}
Thread.sleep(forTimeInterval:0.6)
let blank=waitFor{list in
    guard let e=editor(list) else{return false}
    return attr(e,"Value").hasPrefix("发消息") && button(list,"发送")==nil && list.contains{attr($0,"Value")=="为你推荐"}
}
let field=editor(blank)!
AXUIElementSetAttributeValue(field,"AXFocused" as CFString,kCFBooleanTrue)
guard AXUIElementSetAttributeValue(field,"AXValue" as CFString,msg as CFString) == .success else {fail("无法填写豆包输入框")}
let ready=waitFor{button($0,"发送") != nil}
guard editor(ready)==field,compact(attr(field,"Value"))==compact(msg) else {fail("输入内容已改变，未发送")}
press(button(ready,"发送"))
var last=""
for _ in 0..<150 {
    Thread.sleep(forTimeInterval:0.8)
    let strings=nodes().filter{attr($0,"Role")=="AXStaticText"}.map{attr($0,"Value")}
    let text=strings.joined(separator:"\n")
    guard let a=text.range(of:start,options:.backwards),let b=text.range(of:end,range:a.upperBound..<text.endIndex),
          text[..<a.lowerBound].contains(end) else {continue}
    let result=text[a.upperBound..<b.lowerBound].trimmingCharacters(in:.whitespacesAndNewlines)
        .replacingOccurrences(of:"BLANK"+id,with:"")
    if !result.isEmpty && result==last {print(result);exit(0)}
    last=result
}
fail("未收到带完整标识的豆包答复，请核对后手动回填")
