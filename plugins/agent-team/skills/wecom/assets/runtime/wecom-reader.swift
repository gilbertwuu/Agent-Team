import AppKit
import CryptoKit
import ApplicationServices
typealias AX = AXUIElement
func read(_ e:AX,_ attr:String)->CFTypeRef? {
    var v:CFTypeRef?
    guard AXUIElementCopyAttributeValue(e,attr as CFString,&v) == .success else{return nil}
    return v
}
func str(_ e:AX,_ attr:String)->String {read(e,attr) as? String ?? ""}
func role(_ e:AX)->String {str(e,"AXRole")}
func kids(_ e:AX)->[AX]{read(e,"AXChildren") as? [AX] ?? []}
func fail(_ reason:String)->Never{print(reason);exit(2)}
guard AXIsProcessTrusted() else {fail("not_trusted")}
let apps=NSRunningApplication.runningApplications(withBundleIdentifier:"com.tencent.WeWorkMac")
guard apps.count==1,let app=apps.first,app.bundleURL?.standardizedFileURL.path=="/Applications/企业微信.app" else{fail("app_unavailable")}
let root=AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetMessagingTimeout(root,0.8)
guard let v=read(root,"AXMainWindow"),CFGetTypeID(v)==AXUIElementGetTypeID() else{fail("window_unavailable")}
let win=v as! AX
struct Request:Decodable{let anchor:String;let check:Bool;let bot:String}
guard let input=try? JSONDecoder().decode(Request.self,from:FileHandle.standardInput.readDataToEndOfFile()), !input.bot.isEmpty else {fail("request")}
let title=input.bot
func hasTitle(_ e:AX)->Bool{role(e)=="AXStaticText" && (str(e,"AXValue")==title || str(e,"AXTitle")==title)}
let top=kids(win)
guard str(win,"AXTitle")=="企业微信",let split=top.first(where:{role($0)=="AXSplitGroup"}) else{fail("layout")}
let panel=kids(split)
guard let area=panel.first(where:{role($0)=="AXSplitGroup"}) else{fail("wrong_window")}
let chat=kids(area)
guard chat.filter(hasTitle).count==1,let left=chat.first(where:{role($0)=="AXScrollArea"}),let table=kids(left).first(where:{role($0)=="AXTable"}),let right=chat.first(where:{role($0)=="AXSplitGroup"}) else{fail("wrong_title")}
guard let chosen=read(table,"AXSelectedRows") as? [AX],chosen.count==1 else{fail("no_selected_row")}
func tree(_ e:AX,_ depth:Int)->[AX]{if depth<1{return [e]};return [e]+kids(e).flatMap{tree($0,depth-1)}}
func selectedBot()->Bool{
    guard let rows=read(table,"AXSelectedRows") as? [AX],rows.count==1,CFEqual(rows[0],chosen[0]),kids(area).filter(hasTitle).count==1 else{return false}
    let nodes=tree(rows[0],3)
    return nodes.contains{role($0)=="AXStaticText" && (str($0,"AXValue")==title || str($0,"AXValue").hasPrefix(title+"\n") || str($0,"AXValue").split(whereSeparator:{$0.isWhitespace}).first==Substring(title))} && nodes.contains{role($0)=="AXTextArea" && str($0,"AXValue").replacingOccurrences(of:"\u{200B}",with:"")=="BOT"}
}
guard selectedBot() else{fail("not_bot")}
guard let body=kids(right).first(where:{role($0)=="AXSplitGroup"}),let history=kids(body).first(where:{role($0)=="AXScrollArea"}),let list=kids(history).first(where:{role($0)=="AXTable"}) else {fail("missing_table")}
func rect(_ e:AX)->CGRect{
 var pt=CGPoint.zero,sz=CGSize.zero
 guard let p=read(e,"AXPosition"),let s=read(e,"AXSize"),CFGetTypeID(p)==AXValueGetTypeID(),CFGetTypeID(s)==AXValueGetTypeID(),AXValueGetValue(p as! AXValue,.cgPoint,&pt),AXValueGetValue(s as! AXValue,.cgSize,&sz) else{return .zero}
 return CGRect(origin:pt,size:sz)
}
func digest(_ text:String)->String{
    SHA256.hash(data:Data(text.utf8)).map{String(format:"%02x",$0)}.joined()
}
let frame=rect(list), rows=kids(list).filter{role($0)=="AXRow"}
guard frame.width>250,rows.count>0,rows.count<1000 else{fail("layout")}
var found=false, outgoing=[String](), incoming=0, sent=0, missing=0

for row in rows.suffix(40).reversed(){
    guard selectedBot() else{fail("changed")}
    let cells=tree(row,2).filter{role($0)=="AXTextArea"}
    guard cells.count==1,let e=cells.first else{missing+=1;continue}
    let box=rect(e)
    guard box.width>0,box.height>0 else{missing+=1;continue}
    let a=box.minX-frame.minX,b=frame.maxX-box.maxX
    if a>=0 && a<=60 && b>75 {
        incoming+=1
        continue
    }
    guard b>=0,b<=60,a>75 else {missing+=1;continue}
    sent+=1
    let t=str(e,"AXValue").trimmingCharacters(in:.whitespacesAndNewlines)
    if digest(t)==input.anchor {found=true;break}
    guard t.count<=500,!t.isEmpty else{missing+=1;continue}
    outgoing.append(t)
}
guard selectedBot(),CFEqual(win,read(root,"AXMainWindow") ?? kCFNull),rows.elementsEqual(kids(list).filter{role($0)=="AXRow"},by:{CFEqual($0,$1)}) else{fail("changed")}
if input.check {
    print("verified_bot anchor=\(found) outgoing=\(sent) incoming=\(incoming) unresolved=\(missing)")
    exit(found ? 0:2)
}
guard found,missing==0,outgoing.count<=5 else {fail("incomplete")}
let output=try JSONEncoder().encode(Array(outgoing.reversed()))
FileHandle.standardOutput.write(output)
