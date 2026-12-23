// Taos: native window around the local voice server. Starts the server when needed and stops it on quit.
import AVFoundation
import Cocoa
import WebKit

let origin = URL(string: "http://127.0.0.1:8770/")!
let repo = Bundle.main.object(forInfoDictionaryKey: "TaosRepo") as! String
let snapDir = ProcessInfo.processInfo.environment["TAOS_SNAP"]  // test mode: photograph the animation, then quit

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: NSWindow!, web: WKWebView!, server: Process?

    func applicationDidFinishLaunching(_ n: Notification) {
        let menu = NSMenu(), item = NSMenuItem(), sub = NSMenu()
        sub.addItem(withTitle: "Full Screen", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        sub.addItem(withTitle: "Hide Taos", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        sub.addItem(withTitle: "Quit Taos", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = sub; menu.addItem(item)
        let edit = NSMenuItem(), e = NSMenu(title: "Edit")
        for (t, s, k) in [("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] {
            e.addItem(withTitle: t, action: Selector((s)), keyEquivalent: k)
        }
        edit.submenu = e; menu.addItem(edit); NSApp.mainMenu = menu

        let conf = WKWebViewConfiguration()
        conf.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: .zero, configuration: conf)
        web.navigationDelegate = self; web.uiDelegate = self
        web.underPageBackgroundColor = .black
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.titlebarAppearsTransparent = true; window.titleVisibility = .hidden; window.title = "Taos"
        window.appearance = NSAppearance(named: .darkAqua); window.backgroundColor = .black
        window.minSize = NSSize(width: 640, height: 480); window.collectionBehavior = .fullScreenPrimary
        window.contentView = web; window.center(); if snapDir == nil { window.setFrameAutosaveName("Taos") }
        window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
        web.loadHTMLString("<body style='background:#02060c;color:#5fd4ff;font:15px -apple-system;display:grid;place-items:center;height:100vh;margin:0'>Waking up…", baseURL: nil)
        check { up in if !up { self.startServer() }; self.wait(120) }
    }

    func check(_ done: @escaping (Bool) -> Void) {
        var r = URLRequest(url: origin.appendingPathComponent("health")); r.timeoutInterval = 2
        URLSession.shared.dataTask(with: r) { _, a, _ in DispatchQueue.main.async { done((a as? HTTPURLResponse)?.statusCode == 200) } }.resume()
    }

    func startServer() {
        let p = Process(), log = NSHomeDirectory() + "/Library/Logs/Taos Voice.log"
        FileManager.default.createFile(atPath: log, contents: nil, attributes: [.posixPermissions: 0o600])
        p.executableURL = URL(fileURLWithPath: repo + "/.venv/bin/python")
        p.arguments = ["-u", repo + "/server.py"]; p.currentDirectoryURL = URL(fileURLWithPath: repo)
        p.environment = ["HOME": NSHomeDirectory(), "PATH": "/opt/homebrew/bin:/usr/bin:/bin", "LANG": "en_US.UTF-8", "HF_HUB_OFFLINE": "1", "TAOS_PARENT": "1"]
        let h = FileHandle(forWritingAtPath: log); p.standardOutput = h; p.standardError = h
        p.standardInput = Pipe()  // the server exits when this pipe closes, also after a crash of the app
        do { try p.run(); server = p } catch { fail("Could not start the voice server: \(error.localizedDescription)") }
    }

    func wait(_ left: Int) {
        check { up in
            if up { self.web.load(URLRequest(url: origin)) }
            else if left == 0 || (self.server != nil && !self.server!.isRunning) { self.fail("The voice server did not start. See ~/Library/Logs/Taos Voice.log") }
            else { DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { self.wait(left - 1) } }
        }
    }

    func fail(_ text: String) {
        if snapDir != nil { print("FAIL", text); exit(1) }
        let a = NSAlert(); a.messageText = "Taos"; a.informativeText = text; a.runModal(); NSApp.terminate(nil)
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        guard w.url?.port == origin.port else { return }
        if let d = snapDir { snap(d) } else {
            AVCaptureDevice.requestAccess(for: .audio) { _ in DispatchQueue.main.async { w.evaluateJavaScript("wake();0") } }
        }
    }

    // Only the local page may be shown, and only it may use the microphone.
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler d: @escaping (WKNavigationActionPolicy) -> Void) {
        let u = a.request.url
        d(u?.absoluteString == "about:blank" || (u?.host == origin.host && u?.port == origin.port) ? .allow : .cancel)
    }

    func webView(_ w: WKWebView, requestMediaCapturePermissionFor o: WKSecurityOrigin, initiatedByFrame f: WKFrameInfo, type: WKMediaCaptureType, decisionHandler d: @escaping (WKPermissionDecision) -> Void) {
        d(type == .microphone && o.host == origin.host && o.port == origin.port! ? .grant : .deny)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) { server?.terminate() }

    // ---- test mode
    func snap(_ dir: String) {
        func js(_ s: String, _ f: @escaping (String) -> Void = { _ in }) { web.evaluateJavaScript(s) { r, e in f(r.map { "\($0)" } ?? "ERR \(e.map { "\($0)" } ?? "nil")") } }
        func photo(_ name: String) {
            web.takeSnapshot(with: nil) { i, _ in
                if let t = i?.tiffRepresentation, let b = NSBitmapImageRep(data: t) { try? b.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir + "/" + name + ".png")) }
            }
        }
        func at(_ s: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: f) }
        js("mic=async()=>{};wake();window.__n=0;(function f(){window.__n++;requestAnimationFrame(f)})();[isSecureContext,!!(navigator.mediaDevices&&navigator.mediaDevices.getUserMedia),!!window.AudioWorkletNode].join()") { print("secure,getUserMedia,worklet:", $0) }
        at(2) { js("__n") { print("frames after 2 s:", $0) }; photo("1-idle"); js("send({t:'text',text:'How are my home servers doing?'});window.__l=[];setInterval(()=>__l.push(taos.state+' '+taos.level.toFixed(2)+' '+taos.band.map(v=>v.toFixed(2))),100);0") }
        at(2.5) { photo("2-thinking") }
        for i in 0..<4 { at(6 + Double(i) * 0.7) { photo("3-speaking\(i)") } }
        at(10) { js("__l.join('\\n')") { print($0) }; js("__n") { print("frames after 10 s:", $0) } }
        at(10.5) { js("silence();event({t:'session',host:'this Mac',title:'Taos voice',source:'cli',asks:true});event({t:'step',name:'terminal',text:'df -h /'});event({t:'ask',key:'demo',kind:'approval',text:'',detail:'rm -rf ~/.cache/old-models'});$('say').textContent='I need your permission. Shall I go ahead?';active=null;0") }
        at(12) { photo("4-ask") }
        at(13) { NSApp.terminate(nil) }
    }
}

let app = NSApplication.shared, delegate = App()
setvbuf(stdout, nil, _IONBF, 0)
app.setActivationPolicy(.regular); app.delegate = delegate; app.run()
