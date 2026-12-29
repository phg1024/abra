import AppKit
import ServiceManagement
import SwiftUI

@main
struct AbraApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = Model()

    var body: some Scene {
        Window("Abra", id: "main") {
            ContentView()
                .environmentObject(model)
                .frame(minWidth: 760, minHeight: 640)
                .preferredColorScheme(.dark)
                .tint(Theme.amber)
                .background(Theme.night)
        }
        .windowResizability(.contentMinSize)

        MenuBarExtra {   // the menu bar: the logo drawn in colour, its dots the sessions in keypad order (docs/visual-language.md)
            MenuBarMenu().environmentObject(model)
        } label: {
            Image(nsImage: menuBarImage(lights: model.status.lights, waiting: !model.status.waiting.isEmpty,
                                        connected: model.keypadConnected))
                .renderingMode(.original)
        }
    }
}

/// Open at login (user, 12-27): registered as the app's own login item (SMAppService) the first time Abra runs, and
/// switchable on the Status page. Started at login it stays in the menu bar: the window closes right away.
enum LoginItem {
    static var on: Bool { SMAppService.mainApp.status == .enabled }
    static var needsApproval: Bool { SMAppService.mainApp.status == .requiresApproval }

    static func set(_ on: Bool) throws {
        if on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
    }

    /// the first run turns it on; after that only the switch changes it
    static func firstRun() {
        let key = "loginItemSet"
        guard !UserDefaults.standard.bool(forKey: key) else { return }
        UserDefaults.standard.set(true, forKey: key)
        try? set(true)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationWillFinishLaunching(_ notification: Notification) {
        DaemonHost.shared.start()   // the agentdeck daemon runs in the app (the hooks and the keypad talk to it)
        // read now: the launch event is gone once launching finishes
        let ev = NSAppleEventManager.shared().currentAppleEvent
        launchedAtLogin = ev?.eventID == kAEOpenApplication &&
            ev?.paramDescriptor(forKeyword: keyAEPropData)?.enumCodeValue == keyAELaunchedAsLogInItem
    }

    private var launchedAtLogin = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        LoginItem.firstRun()
        // started at login, or restarted by app/build.sh (--menu-bar): stay in the menu bar
        if launchedAtLogin || CommandLine.arguments.contains("--menu-bar") {
            DispatchQueue.main.async {
                for w in NSApp.windows where w.identifier?.rawValue.contains("main") == true { w.close() }
            }
        }
    }
}

/// The menu bar icon (user, 12-27: in colour, following the sessions): the logo's screen over six dots. Each dot is
/// one of the first six sessions in keypad order, in its state colour (amber waiting, blue working, violet done, dim
/// violet done and read, red-orange error, grey idle); a slot with no session is faint. The screen's outline follows
/// the menu bar (black or white) and fills amber while a session waits. Keypad not connected: hollow grey dots.
func menuBarImage(lights: [SessionLight], waiting: Bool, connected: Bool) -> NSImage {
    let img = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
        let s: CGFloat = 18 / 64
        let screen = NSBezierPath(roundedRect: NSRect(x: 6 * s, y: 6 * s, width: 52 * s, height: 22 * s), xRadius: 5 * s, yRadius: 5 * s)
        if waiting {
            NSColor(Theme.amber).setFill()
            screen.fill()
        } else {
            NSColor.labelColor.setStroke()
            screen.lineWidth = 5 * s
            screen.stroke()
        }
        for (i, (x, y)) in ([(15, 40), (32, 40), (49, 40), (15, 55), (32, 55), (49, 55)] as [(CGFloat, CGFloat)]).enumerated() {
            let r: CGFloat = 6.5
            let dot = NSBezierPath(ovalIn: NSRect(x: (x - r) * s, y: (y - r) * s, width: 2 * r * s, height: 2 * r * s))
            if !connected {
                NSColor.tertiaryLabelColor.setStroke()
                dot.lineWidth = 3 * s
                dot.stroke()
                continue
            }
            if i < lights.count {
                lightColor(lights[i]).setFill()
            } else {
                NSColor.quaternaryLabelColor.setFill()
            }
            dot.fill()
        }
        return true
    }
    img.isTemplate = false
    return img
}

func lightColor(_ l: SessionLight) -> NSColor {
    switch l.state {
    case "perm": return NSColor(Theme.amber)
    case "work": return NSColor(Theme.blue)
    case "done": return NSColor(Theme.violet).withAlphaComponent(l.unread ? 1 : 0.45)
    case "err": return NSColor(Theme.red)
    default: return NSColor.secondaryLabelColor   // idle
    }
}

/// what the menu bar icon opens: the keypad's state, who waits, open the window, quit
struct MenuBarMenu: View {
    @EnvironmentObject var model: Model
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        Text(model.keypadConnected ? tr("Abra 已连接 · 固件 ", "Abra connected · firmware ") + (model.status.fw ?? "?")
                                   : model.daemonUp ? tr("键盘没连上", "Keypad not connected") : tr("服务没在运行", "Service not running"))
        Text(tr("\(model.status.sessions) 个会话", "\(model.status.sessions) sessions")
             + (model.status.codex > 0 ? tr("（Codex \(model.status.codex) 个）", " (\(model.status.codex) Codex)") : ""))
        if !model.status.waiting.isEmpty {
            Divider()
            Text(tr("等你：", "Waiting for you:"))
            ForEach(model.status.waiting, id: \.self) { Text("  " + $0) }
        }
        Divider()
        Button(tr("打开 Abra…", "Open Abra…")) {
            openWindow(id: "main")
            NSApp.activate(ignoringOtherApps: true)
        }
        .keyboardShortcut(",")
        Divider()
        Button(tr("退出 Abra（键盘随之断开）", "Quit Abra (the keypad disconnects)")) { NSApp.terminate(nil) }.keyboardShortcut("q")
    }
}

/// The settings being edited. Every change goes to the daemon (and so the keypad) after a short pause.
@MainActor
final class Model: ObservableObject {
    @Published var look: Look?
    @Published var keymap: Keymap?
    @Published var status = KeypadStatus()
    @Published var daemonUp = false
    @Published var error: String?
    @Published var lang: Lang = appLang
    private var sendTask: Task<Void, Never>?
    private var lastSent: Look?

    init() {
        Task { await load() }
        Task {
            while !Task.isCancelled {
                await refreshStatus()
                try? await Task.sleep(for: .seconds(2))
            }
        }
    }

    var keypadConnected: Bool { status.port != nil }

    func setLang(_ l: Lang) {
        appLang = l
        if l == .system { UserDefaults.standard.removeObject(forKey: "lang") } else { UserDefaults.standard.set(l.rawValue, forKey: "lang") }
        lang = l
        Task { try? await Daemon.setLang(l.rawValue) }   // the keypad's words follow the app's language
    }

    func load() async {
        do {
            let l = try await Daemon.look()
            lastSent = l
            look = l
            keymap = try await Daemon.keymap()
            try? await Daemon.setLang(appLang.rawValue)      // the keypad speaks the app's language
            error = nil
        } catch {
            self.error = error.localizedDescription
        }
    }

    func refreshStatus() async {
        do {
            let s = try await Daemon.status()
            let reconnected = s.port != nil && status.port == nil
            status = s
            daemonUp = true
            if look == nil || reconnected { await load() }
        } catch {
            daemonUp = false
            status = KeypadStatus()
        }
    }

    /// called on every colour edit: send the whole look 0.12 s after the last change, then show it on the keys
    func changed(demo: String? = nil) {
        sendTask?.cancel()
        sendTask = Task {
            try? await Task.sleep(for: .milliseconds(120))
            guard !Task.isCancelled, let l = look, l != lastSent else { return }
            do {
                lastSent = try await Daemon.save(l)
                error = nil
                if let demo { await Daemon.demo(demo) }
            } catch {
                self.error = error.localizedDescription
            }
        }
    }

    func reset() {
        Task {
            do {
                let l = try await Daemon.reset()
                lastSent = l
                look = l
            } catch {
                self.error = error.localizedDescription
            }
        }
    }

    func demo(_ what: String) {
        Task { await Daemon.demo(what) }
    }

    /// set key i's action and send the whole key map
    func setAction(_ i: Int, _ action: String) {
        guard var km = keymap, km.keys.indices.contains(i), km.keys[i] != action else { return }
        km.keys[i] = action
        keymap = km
        Task {
            do {
                keymap = try await Daemon.saveKeys(km.keys)
                error = nil
            } catch {
                self.error = error.localizedDescription
                keymap = try? await Daemon.keymap()
            }
        }
    }

    func resetKeys() {
        guard let km = keymap else { return }
        Task {
            do {
                keymap = try await Daemon.resetKeys(km.keys)
                error = nil
            } catch {
                self.error = error.localizedDescription
            }
        }
    }

    /// key i's own colour (nil: the colour its action gives it)
    func ownColor(_ i: Int) -> [Int]? {
        guard let ks = look?.led.keys, ks.indices.contains(i) else { return nil }
        return ks[i]
    }

    func setOwnColor(_ i: Int, _ rgb: [Int]?) {
        guard look != nil else { return }
        var ks = look?.led.keys ?? []
        while ks.count <= i { ks.append(nil) }
        ks[i] = rgb
        while let last = ks.last, last == nil { ks.removeLast() }
        look?.led.keys = ks
        changed()
    }
}
