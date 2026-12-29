import AppKit
import SwiftUI

private var stateRows: [(String, WritableKeyPath<Look.Led, [Int]>, String)] { [   // computed: the language can change
    (tr("等你批准", "Waiting for you"), \.perm, "perm"),
    (tr("进行中", "Working"), \.work, "work"),
    (tr("完成，未读", "Done, unread"), \.done, "done"),
    (tr("完成，已读", "Done, seen"), \.read, "read"),
    (tr("出错", "Error"), \.err, "err"),
    (tr("空闲", "Idle"), \.idle, "idle"),
] }

private var keyRows: [(String, WritableKeyPath<Look.Led, [Int]>, String)] { [
    (tr("说话：呼吸、按住", "Talk: breathing, held"), \.talkOn, "talkOn"),
    (tr("说话：麦克风开关关着", "Talk: mic switch off"), \.talk, "talk"),
    (tr("批准", "Approve"), \.approve, "approve"),
    (tr("拒绝", "Deny"), \.deny, "deny"),
    (tr("回车：平时", "Return: at rest"), \.enter, "enter"),
    (tr("回车：按下", "Return: pressed"), \.enterOn, "enterOn"),
    (tr("其他功能键、自定义按键", "Other function keys, custom keys"), \.other, "other"),
    (tr("没连上 Mac（1 号键慢闪）", "No Mac (key 1 blinks slowly)"), \.offline, "offline"),
] }

private var optRows: [(String, WritableKeyPath<Look.Led, [Int]?>, String)] { [
    ("Esc", \.esc, "esc"),
    (tr("删除", "Backspace"), \.backspace, "backspace"),
] }

private func color(_ rgb: [Int]) -> Color {
    Color(.sRGB, red: Double(rgb[0]) / 255, green: Double(rgb[1]) / 255, blue: Double(rgb[2]) / 255)
}

private func rgb(_ c: Color) -> [Int] {
    let ns = NSColor(c).usingColorSpace(.sRGB) ?? .black
    return [ns.redComponent, ns.greenComponent, ns.blueComponent].map { Int(($0 * 255).rounded()).clamped(0, 255) }
}

extension Int {
    func clamped(_ lo: Int, _ hi: Int) -> Int { Swift.min(Swift.max(self, lo), hi) }
}

struct ContentView: View {
    @EnvironmentObject var model: Model

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {   // the header: logo, name, the keypad's state as a pill
                AbraMark(size: 30)
                Text("Abra").font(.system(size: 20, weight: .bold)).foregroundStyle(Theme.text)
                Spacer()
                StatePill(text: model.keypadConnected ? tr("已连接 · 固件 ", "Connected · firmware ") + (model.status.fw ?? "?")
                                                      : model.daemonUp ? tr("键盘没连上", "Keypad not connected") : tr("服务没在运行", "Service not running"),
                          color: model.keypadConnected ? Theme.blue : Theme.idle)
            }
            .padding(.horizontal, 18).padding(.vertical, 10)
            .background(Theme.card)
            Rectangle().fill(model.keypadConnected ? Theme.blue : Theme.idle).frame(height: 3)   // the state line
            TabView {
                KeysView().tabItem { Text(tr("键位", "Keys")) }
                ColorsView().tabItem { Text(tr("颜色", "Colours")) }
                StatusView().tabItem { Text(tr("状态", "Status")) }
            }
            .padding(.top, 8)
            if let e = model.error {
                Text(e).font(.callout).foregroundStyle(Theme.red).lineLimit(2)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(10).background(Theme.card)
            }
        }
        .background(Theme.night)
    }

}

struct ColorsView: View {
    @EnvironmentObject var model: Model

    var body: some View {
        if model.look != nil {
            form
        } else {
            ContentUnavailableView(tr("没有设置可改", "No settings to change"), systemImage: "paintpalette", description: Text(model.error ?? tr("连接中…", "Connecting…")))
        }
    }

    private var form: some View {
        Form {
            Section {
                ForEach(stateRows, id: \.2) { row in colorRow(row.0, led: row.1, demo: row.2) }
            } header: {
                Text(tr("会话键：每种状态的颜色", "Session keys: a colour for each state"))
            } footer: {
                Text(tr("改颜色时，键盘上所有会话键会亮这个颜色几秒。屏幕用 Abra 自己的配色，不跟着改。", "While you change a colour, all session keys show it for a few seconds. The screen keeps Abra's own colours."))
            }
            Section(tr("功能键", "Function keys")) {
                ForEach(keyRows, id: \.2) { row in colorRow(row.0, led: row.1, demo: row.2) }
                ForEach(optRows, id: \.2) { row in optColorRow(row.0, led: row.1, demo: row.2) }
            }
            Section {
                level(tr("选中的会话键", "Selected session key"), 0)
                level(tr("其他会话键", "Other session keys"), 1)
                level(tr("功能键", "Function keys"), 2)
            } header: {
                Text(tr("亮度（0–255）", "Brightness (0–255)"))
            } footer: {
                Text(tr("这是房间亮时的亮度；光敏电阻觉得暗了，会再按比例调低。", "This is the brightness in a lit room; when the light sensor sees it get darker, everything dims in proportion."))
            }
            Section {
                Picker(tr("多久没碰就进入空闲", "Idle after untouched for"), selection: Binding {
                    model.look?.idle ?? 15
                } set: { v in
                    model.look?.idle = v
                    model.changed()
                }) {
                    Text(tr("从不", "Never")).tag(0)
                    ForEach([5, 10, 15, 30, 60, 120], id: \.self) { Text(tr("\($0) 分钟", "\($0) min")).tag($0) }
                }
            } header: {
                Text(tr("空闲", "Idle"))
            } footer: {
                Text(tr("空闲时灯全关、屏幕调到最暗。按任意键或转旋钮就醒，这第一下只唤醒、不执行；有新的请求等你批准时会自己醒。", "When idle the lights go off and the screen dims right down. Any key or a turn of the knob wakes it (that first touch only wakes it); a new request waiting for you wakes it too."))
            }
            Section {
                HStack {
                    Spacer()
                    Button(tr("颜色恢复默认", "Reset colours")) { model.reset() }
                }
            }
        }
        .formStyle(.grouped)
        .abraPage()
    }

    private func colorRow(_ title: String, led kp: WritableKeyPath<Look.Led, [Int]>, demo: String) -> some View {
        HStack {
            ColorPicker(title, selection: Binding {
                color(model.look?.led[keyPath: kp] ?? [0, 0, 0])
            } set: { c in
                let v = rgb(c)
                guard model.look?.led[keyPath: kp] != v else { return }
                model.look?.led[keyPath: kp] = v
                model.changed(demo: demo)
            }, supportsOpacity: false)
            demoButton(demo)
        }
    }

    private func optColorRow(_ title: String, led kp: WritableKeyPath<Look.Led, [Int]?>, demo: String) -> some View {
        HStack {
            ColorPicker(title, selection: Binding {
                color(model.look?.led[keyPath: kp] ?? [0, 0, 0])
            } set: { c in
                let v = rgb(c)
                guard model.look?.led[keyPath: kp] != v else { return }
                model.look?.led[keyPath: kp] = v
                model.changed(demo: demo)
            }, supportsOpacity: false)
            demoButton(demo)
        }
    }

    private func demoButton(_ demo: String) -> some View {
        Button {
            model.demo(demo)
        } label: {
            Image(systemName: "eye")
        }
        .buttonStyle(.borderless)
        .help(tr("在键盘上看这个颜色", "Show this colour on the keypad"))
    }

    private func level(_ title: String, _ i: Int) -> some View {
        let b = Binding<Double> {
            Double(model.look?.led.lv[i] ?? 0)
        } set: { v in
            model.look?.led.lv[i] = Int(v.rounded())
            model.changed()
        }
        return HStack {
            Text(title).frame(width: 120, alignment: .leading)
            Slider(value: b, in: 0...255, step: 1)
            Text("\(model.look?.led.lv[i] ?? 0)")
                .font(.body.monospacedDigit())
                .frame(width: 36, alignment: .trailing)
        }
    }
}

struct StatusView: View {
    @State private var loginOn = LoginItem.on
    @State private var loginError: String?
    @EnvironmentObject var model: Model

    var body: some View {
        Form {
            Section(tr("键盘", "Keypad")) {
                row(tr("连接", "Connection"), model.keypadConnected ? tr("已连接", "Connected") : (model.daemonUp ? tr("没连上", "Not connected") : tr("服务没在运行", "Service not running")))
                if !model.daemonUp, let p = DaemonHost.shared.problem {   // another daemon holds the port
                    Text(tr("服务没启动：\(p)。退出别的 Abra 或旧的 agentdeck 服务（sh install/install.sh 会移除它），Abra 每 5 秒重试。",
                            "The service did not start: \(p). Quit the other Abra or the old agentdeck service (sh install/install.sh removes it); Abra tries again every 5 s."))
                        .font(.caption).foregroundStyle(Theme.red)
                }
                row(tr("固件", "Firmware"), model.status.fw ?? "—")
                row(tr("供电", "Supply"), model.status.vsys.map { String(format: "%.2f V", Double($0) / 1000) } ?? "—")
                row(tr("麦克风开关", "Mic switch"), model.status.mic.map { $0 ? tr("开", "On") : tr("关", "Off") } ?? "—")
                row(tr("房间亮度", "Room light"), model.status.amb.map { "\(Int(Double($0) / 255 * 100))%" } ?? "—")
            }
            Section(tr("会话", "Sessions")) {
                row(tr("键盘上的会话", "Sessions on the keypad"), "\(model.status.sessions)")
                row(tr("其中 Codex", "Of them Codex"), "\(model.status.codex)")
            }
            Section("Abra") {
                Picker(tr("语言", "Language"), selection: Binding { model.lang } set: { model.setLang($0) }) {
                    Text(tr("跟随系统", "Same as the system")).tag(Lang.system)
                    Text("中文").tag(Lang.zh)
                    Text("English").tag(Lang.en)
                }
                Toggle(tr("开机时启动（只在菜单栏）", "Open at login (menu bar only)"), isOn: Binding {
                    loginOn
                } set: { on in
                    do { try LoginItem.set(on); loginError = nil } catch { loginError = error.localizedDescription }
                    loginOn = LoginItem.on
                })
                if LoginItem.needsApproval {
                    Text(tr("要在 系统设置 › 通用 › 登录项 里允许 Abra。", "Allow Abra in System Settings › General › Login Items."))
                        .font(.caption).foregroundStyle(Theme.amber)
                }
                if let e = loginError { Text(e).font(.caption).foregroundStyle(Theme.red) }
            }
        }
        .formStyle(.grouped)
        .abraPage()
    }

    private func row(_ k: String, _ v: String) -> some View {
        LabeledContent(k) { Text(v).monospacedDigit() }
    }
}
