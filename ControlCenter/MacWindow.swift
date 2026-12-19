import AppKit
import Darwin
import Foundation
import WebKit

@MainActor
final class MikaMemoryWindow: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private static let initialWindowSize = NSSize(width: 1360, height: 900)
    private static let preferencePrefix = "mikamemory.control-center.last-page."
    private let startURL: URL
    private let preferences: URL
    private var window: NSWindow?
    private var web: WKWebView?
    private var quitting = false

    init(startURL: URL, preferences: URL) {
        self.startURL = startURL
        self.preferences = preferences
    }

    private func cleanPreferences(_ value: Any?) -> [String: String] {
        let map = value as? [String: String] ?? [:]
        return map.filter {
            $0.key.hasPrefix(Self.preferencePrefix) && $0.key.utf8.count <= 200 && $0.value.utf8.count <= 200
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let config = WKWebViewConfiguration()
        // Keep WebKit's cookies ephemeral. Only the app's navigation choices are saved in Runtime.
        config.websiteDataStore = .nonPersistent()
        if let data = try? Data(contentsOf: preferences), data.count <= 16_384,
           let saved = try? JSONSerialization.jsonObject(with: data),
           let cleaned = try? JSONSerialization.data(withJSONObject: cleanPreferences(saved)),
           let literal = String(data: cleaned, encoding: .utf8), let port = startURL.port {
            let code = """
                if (location.origin === "http://127.0.0.1:\(port)") {
                    try {
                        for (const [k,v] of Object.entries(\(literal))) {
                            if (localStorage.getItem(k) === null) localStorage.setItem(k,v);
                        }
                    } catch (_) {}
                }
                """
            config.userContentController.addUserScript(WKUserScript(
                source: code, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        self.web = web

        let style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable, .resizable]
        let wanted = NSRect(origin: .zero, size: Self.initialWindowSize)
        let frame = NSWindow.frameRect(forContentRect: wanted, styleMask: style)
        var size = wanted.size
        if let available = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame {
            size.width = min(size.width, available.width)
            size.height = min(size.height, max(1, available.height - (frame.height - wanted.height)))
        }
        let window = NSWindow(
            contentRect: NSRect(origin: .zero, size: size),
            styleMask: style,
            backing: .buffered,
            defer: false
        )
        window.title = "MikaMemory"
        window.minSize = NSSize(width: 720, height: 480)
        window.isReleasedWhenClosed = false
        window.contentView = web
        self.window = window
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        web.load(URLRequest(url: startURL))
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if url.scheme == startURL.scheme, url.host == startURL.host, url.port == startURL.port {
            if action.targetFrame == nil {
                decisionHandler(.cancel)
                webView.load(action.request)
            } else {
                decisionHandler(.allow)
            }
        } else {
            decisionHandler(.cancel)
            if action.navigationType == .linkActivated, ["http", "https"].contains(url.scheme ?? "") {
                NSWorkspace.shared.open(url)
            }
        }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard (error as NSError).code != NSURLErrorCancelled, let window = window else { return }
        let alert = NSAlert()
        alert.messageText = "MikaMemory couldn’t load Control Center."
        alert.informativeText = error.localizedDescription
        alert.addButton(withTitle: "OK")
        alert.beginSheetModal(for: window, completionHandler: nil)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let web = web else { return .terminateNow }
        if quitting { return .terminateLater }
        quitting = true
        // Exiting WebKit disconnects the browser stream. Python owns the one-minute countdown;
        // it must not be stopped from this native window, nor should any MCP be signalled.
        let code = """
            (() => {
                const state = {};
                for (let i=0; i<localStorage.length; i++) {
                    const key = localStorage.key(i);
                    if (key && key.startsWith("\(Self.preferencePrefix)")) state[key] = localStorage.getItem(key);
                }
                return state;
            })()
            """
        web.evaluateJavaScript(code) { [weak self] value, _ in
            guard let self = self, self.quitting else { return }
            if let value = value {
                let chosen = self.cleanPreferences(value)
                if !chosen.isEmpty, let data = try? JSONSerialization.data(withJSONObject: chosen, options: [.sortedKeys]) {
                    try? data.write(to: self.preferences, options: .atomic)
                }
            }
            self.finishQuit()
        }
        // A suspended or unresponsive web process must not hold the native window open.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.75) { [weak self] in self?.finishQuit() }
        return .terminateLater
    }

    private func finishQuit() {
        guard quitting else { return }
        quitting = false
        NSApp.reply(toApplicationShouldTerminate: true)
    }
}

@main
struct MikaMemoryMacLauncher {
    @MainActor
    static func main() {
        let args = CommandLine.arguments
        guard args.count == 2, let line = readLine(), let url = URL(string: line),
              url.scheme == "http", url.host == "127.0.0.1",
              url.port != nil, url.path == "/_open", url.fragment != nil else {
            FileHandle.standardError.write(Data("Expected a loopback Control Center handoff.\n".utf8))
            exit(2)
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let menu = NSMenu()
        let appItem = NSMenuItem()
        menu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Quit MikaMemory", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        let editItem = NSMenuItem()
        menu.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        for (title, action, key) in [
            ("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"),
            ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")
        ] {
            edit.addItem(withTitle: title, action: NSSelectorFromString(action), keyEquivalent: key)
        }
        editItem.submenu = edit
        app.mainMenu = menu
        let controller = MikaMemoryWindow(startURL: url, preferences: URL(fileURLWithPath: args[1]))
        app.delegate = controller
        withExtendedLifetime(controller) { app.run() }
    }
}
