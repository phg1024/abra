import AppKit
import SwiftUI

/// One key of the v2 board as it sits in the case: matrix index, row, column, width in key units.
struct KeySpot: Identifiable {
    let id: Int
    let row: Int
    let col: Double
    let u: Double
}

/// The 15-key v2 layout (matrix order 1 2 3 4 Esc / 5 6 7 8 删除 / 批准 拒绝 下一个 / 说话 (2u) 回车), knob lower right.
let v2Layout: [KeySpot] = [
    KeySpot(id: 0, row: 0, col: 0, u: 1), KeySpot(id: 1, row: 0, col: 1, u: 1), KeySpot(id: 2, row: 0, col: 2, u: 1),
    KeySpot(id: 3, row: 0, col: 3, u: 1), KeySpot(id: 4, row: 0, col: 4, u: 1),
    KeySpot(id: 5, row: 1, col: 0, u: 1), KeySpot(id: 6, row: 1, col: 1, u: 1), KeySpot(id: 7, row: 1, col: 2, u: 1),
    KeySpot(id: 8, row: 1, col: 3, u: 1), KeySpot(id: 9, row: 1, col: 4, u: 1),
    KeySpot(id: 10, row: 2, col: 0, u: 1), KeySpot(id: 11, row: 2, col: 1, u: 1), KeySpot(id: 12, row: 2, col: 2, u: 1),
    KeySpot(id: 13, row: 3, col: 0, u: 2), KeySpot(id: 14, row: 3, col: 2, u: 1),
]

/// What an action is called in the app.
func actionName(_ a: String) -> String {
    if a.hasPrefix("slot"), let n = Int(a.dropFirst(4)) { return tr("会话 \(n)", "Session \(n)") }
    if a.hasPrefix("key:") { return comboLabel(String(a.dropFirst(4))) }
    return [
        "approve": tr("批准", "Approve"), "deny": tr("拒绝", "Deny"), "next": tr("下一个", "Next"), "talk": tr("说话", "Talk"), "enter": tr("回车", "Return"), "esc": "Esc",
        "backspace": tr("删除", "Backspace"), "seen": tr("标为已读", "Mark seen"), "none": tr("不做事", "Nothing"), "interrupt": tr("打断", "Interrupt"), "prev": tr("上一个", "Previous"),
        "nextperm": tr("下一个等批准的", "Next waiting"),
    ][a] ?? a
}

func actionHelp(_ a: String) -> String {
    if a.hasPrefix("slot") { return tr("按一下放大看这个会话，再按一下回总览；灯色是会话的状态。没连 Mac 时打出数字。", "Press to show this session full screen, again to go back to the overview; the light is the session's state. With no Mac it types the number.") }
    if a.hasPrefix("key:") { return tr("按下就发这个组合键，连不连 Mac 都一样。", "Sends this key combination, with or without the Mac.") }
    return [
        "approve": tr("批准选中会话的请求；没有请求在等时打 Tab。", "Approves the selected session's request; types Tab when nothing waits."),
        "deny": tr("拒绝选中会话的请求；没有请求在等时打 Esc（会打断 Claude Code 正在跑的任务）。", "Denies the selected session's request; types Esc when nothing waits (which stops a running Claude Code turn)."),
        "next": tr("跳到下一个会话。", "Moves to the next session."),
        "talk": tr("按住 = 按住右 Control，配合任何「按住右 Control 说话」的听写软件。平时紫色呼吸，麦克风开关关着时暗紫。", "Hold = hold right Control, for any dictation app set to \"hold right Control to talk\". Breathes violet; dim violet with the mic switch off."),
        "enter": tr("回车（Return）；有选项时确认已选中的那项。", "Return; confirms the choice you picked."),
        "esc": tr("Esc 键。", "The Esc key."),
        "backspace": tr("删除键（Backspace）。", "The Backspace key."),
        "seen": tr("把选中的会话标为已读。", "Marks the selected session as seen."),
        "none": tr("这个键什么也不做。", "This key does nothing."),
    ][a] ?? ""
}

/// "cmd+shift+4" -> "⌘⇧4"
func comboLabel(_ combo: String) -> String {
    var parts = combo.split(separator: "+", omittingEmptySubsequences: false).map(String.init)
    if combo.hasSuffix("++") { parts = Array(parts.dropLast(2)) + ["+"] }
    let sym = ["cmd": "⌘", "command": "⌘", "gui": "⌘", "ctrl": "⌃", "control": "⌃", "rctrl": tr("右⌃", "R⌃"), "alt": "⌥",
               "opt": "⌥", "option": "⌥", "shift": "⇧"]
    let keys = ["backspace": "⌫", "tab": "⇥", "return": "↩", "enter": "↩", "esc": "Esc", "escape": "Esc",
                "space": tr("空格", "Space"), "delete": "⌦", "up": "↑", "down": "↓", "left": "←", "right": "→", "home": "Home",
                "end": "End", "pageup": "PgUp", "pagedown": "PgDn"]
    guard let key = parts.last else { return combo }
    let mods = parts.dropLast().map { sym[$0.lowercased()] ?? $0 }.joined()
    let k = keys[key.lowercased()] ?? (key.count == 1 ? key.uppercased() : key.uppercased())
    return mods + k
}

/// A key press -> "key:..." (nil for a key the keypad cannot send)
func comboFor(_ e: NSEvent) -> String? {
    let special: [UInt16: String] = [
        51: "backspace", 48: "tab", 36: "return", 76: "enter", 53: "esc", 49: "space", 117: "delete",
        123: "left", 124: "right", 125: "down", 126: "up", 115: "home", 119: "end", 116: "pageup", 121: "pagedown",
        122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6", 98: "f7", 100: "f8", 101: "f9", 109: "f10",
        103: "f11", 111: "f12", 105: "f13", 107: "f14", 113: "f15", 106: "f16", 64: "f17", 79: "f18", 80: "f19",
        90: "f20",
    ]
    var key = special[e.keyCode]
    if key == nil, let ch = e.characters(byApplyingModifiers: [])?.lowercased(), ch.count == 1,
       let sc = ch.unicodeScalars.first, sc.value > 32, sc.value < 127 {
        key = ch
    }
    guard let key else { return nil }
    var mods: [String] = []
    let f = e.modifierFlags
    if f.contains(.control) { mods.append("ctrl") }
    if f.contains(.option) { mods.append("alt") }
    if f.contains(.shift) { mods.append("shift") }
    if f.contains(.command) { mods.append("cmd") }
    return "key:" + (mods + [key]).joined(separator: "+")
}

private func color(_ rgb: [Int]) -> Color {
    Color(.sRGB, red: Double(rgb[0]) / 255, green: Double(rgb[1]) / 255, blue: Double(rgb[2]) / 255)
}

struct KeysView: View {
    @EnvironmentObject var model: Model
    @State private var selected = 0
    @State private var recording = false
    @State private var monitor: Any?
    @State private var comboText = ""

    private let unit: CGFloat = 64, gap: CGFloat = 8

    var body: some View {
        if let km = model.keymap {
            HStack(alignment: .top, spacing: 20) {
                VStack(alignment: .leading, spacing: 12) {
                    board(km)
                    Text(tr("点一个键，在右边改它做什么、亮什么颜色。改了立刻发到键盘，不用刷固件。", "Click a key, then choose on the right what it does and how it lights. Changes go to the keypad at once, no flashing."))
                        .font(.callout)
                        .foregroundStyle(Theme.muted)
                    HStack {
                        Button(tr("键位恢复默认", "Reset keys")) { model.resetKeys() }
                        Spacer()
                    }
                }
                .padding(.leading, 20)
                Divider()
                editor(km)
                    .frame(width: 280)
                    .padding(.trailing, 20)
            }
            .padding(.vertical, 20)
            .onDisappear { stopRecording() }
        } else {
            ContentUnavailableView(tr("读不到键位", "Can't read the key map"), systemImage: "keyboard", description: Text(model.error ?? tr("连接守护进程…", "Connecting to the daemon…")))
        }
    }

    // ---- the board ----

    private func board(_ km: Keymap) -> some View {
        let layout = km.keys.count == 15 ? v2Layout
            : km.keys.indices.map { KeySpot(id: $0, row: $0 / 5, col: Double($0 % 5), u: 1) }
        let rows = (layout.map(\.row).max() ?? 0) + 1
        return ZStack(alignment: .topLeading) {
            RoundedRectangle(cornerRadius: 18)
                .fill(Theme.card)
                .overlay(RoundedRectangle(cornerRadius: 18).stroke(Theme.edge))
            ForEach(layout) { spot in
                keyCap(spot, km)
                    .offset(x: 16 + spot.col * (unit + gap), y: 16 + CGFloat(spot.row) * (unit + gap))
            }
            if km.keys.count == 15 {
                Circle()
                    .fill(Theme.raised)
                    .overlay(Circle().stroke(Theme.edge, lineWidth: 8))
                    .overlay(Text(tr("旋钮", "Knob")).font(.caption).foregroundStyle(Theme.muted))
                    .frame(width: unit * 1.6, height: unit * 1.6)
                    .offset(x: 16 + 3.15 * (unit + gap), y: 16 + 2.15 * (unit + gap))
            }
        }
        .frame(width: 32 + 5 * unit + 4 * gap, height: 32 + CGFloat(rows) * unit + CGFloat(rows - 1) * gap)
    }

    private func keyCap(_ spot: KeySpot, _ km: Keymap) -> some View {
        let a = km.keys[spot.id]
        let w = unit * spot.u + gap * (spot.u - 1)
        let own = model.ownColor(spot.id)
        let tint = own.map(color) ?? defaultTint(a)
        return Button {
            stopRecording()
            selected = spot.id
            comboText = a.hasPrefix("key:") ? String(a.dropFirst(4)) : ""
        } label: {
            VStack(spacing: 2) {   // a key: dark, edged in its light's colour; the selected one filled with it
                Text(actionName(a))
                    .font(.system(size: a.hasPrefix("key:") ? 15 : 14, weight: .semibold))
                    .foregroundStyle(selected == spot.id ? (isLight(a, own) ? Theme.night : .white) : Theme.text)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if own != nil {
                    Circle().fill(selected == spot.id ? Theme.night : tint).frame(width: 6, height: 6)
                }
            }
            .frame(width: w, height: unit)
            .background(RoundedRectangle(cornerRadius: Theme.radius).fill(selected == spot.id ? tint : Theme.raised))
            .overlay(RoundedRectangle(cornerRadius: Theme.radius).stroke(tint, lineWidth: 2))
            .shadow(color: tint.opacity(selected == spot.id ? 0.6 : 0.25), radius: selected == spot.id ? 10 : 5)
        }
        .buttonStyle(.plain)
    }

    /// near-black text on a light fill (amber, white), white on the rest
    private func isLight(_ a: String, _ own: [Int]?) -> Bool {
        let rgb = own ?? tintRGB(a)
        return (rgb[0] * 299 + rgb[1] * 587 + rgb[2] * 114) / 1000 > 150
    }

    private func tintRGB(_ a: String) -> [Int] {
        guard let led = model.look?.led else { return [94, 91, 104] }
        if a.hasPrefix("slot") || a == "next" { return led.work }
        switch a {
        case "approve": return led.approve
        case "deny": return led.deny
        case "talk": return led.talkOn
        case "enter": return led.enterOn
        case "esc": return led.esc ?? led.other
        case "backspace": return led.backspace ?? led.other
        default: return [94, 91, 104]
        }
    }

    private func defaultTint(_ a: String) -> Color {
        guard let led = model.look?.led else { return Theme.idle }
        if a.hasPrefix("slot") || a == "next" { return color(led.work) }
        switch a {
        case "approve": return color(led.approve)
        case "deny": return color(led.deny)
        case "talk": return color(led.talkOn)
        case "enter": return color(led.enterOn)
        case "esc": return color(led.esc ?? led.other)
        case "backspace": return color(led.backspace ?? led.other)
        default: return Theme.idle
        }
    }

    // ---- the editor for the selected key ----

    private func editor(_ km: Keymap) -> some View {
        let a = km.keys.indices.contains(selected) ? km.keys[selected] : "none"
        let actions = (km.actions ?? []).filter { $0 != "none" } + ["none"]
        let isCombo = a.hasPrefix("key:")
        let colourable = !a.hasPrefix("slot") && a != "talk"
        return VStack(alignment: .leading, spacing: 14) {
            Text(tr("第 \(selected + 1) 个键", "Key \(selected + 1)")).font(.headline)
            Picker(tr("功能", "Does"), selection: Binding {
                isCombo ? "custom" : a
            } set: { v in
                stopRecording()
                if v == "custom" {
                    comboText = isCombo ? String(a.dropFirst(4)) : ""
                    startRecording()
                } else {
                    model.setAction(selected, v)
                }
            }) {
                ForEach(actions, id: \.self) { Text(actionName($0)).tag($0) }
                Divider()
                Text(tr("自定义按键…", "Custom key…")).tag("custom")
            }
            Text(actionHelp(a)).font(.callout).foregroundStyle(Theme.muted).fixedSize(horizontal: false, vertical: true)

            if isCombo || recording {
                GroupBox(tr("自定义按键", "Custom key")) {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Button(recording ? tr("按下你要的组合键…", "Press the keys you want…") : tr("录制", "Record")) {
                                recording ? stopRecording() : startRecording()
                            }
                            .keyboardShortcut(.defaultAction)
                            if isCombo { Text(comboLabel(String(a.dropFirst(4)))).font(.title3.monospaced()) }
                        }
                        HStack {
                            TextField(tr("例如 cmd+shift+4、f5、backspace", "e.g. cmd+shift+4, f5, backspace"), text: $comboText)
                                .textFieldStyle(.roundedBorder)
                                .onSubmit { model.setAction(selected, "key:" + comboText) }
                            Button(tr("设定", "Set")) { model.setAction(selected, "key:" + comboText) }
                        }
                        Text(tr("系统占用的组合键（比如截屏的 ⌘⇧4）录不到，直接在框里写。修饰键：cmd、ctrl、alt、shift。", "Combinations the system takes (like ⌘⇧4 for a screenshot) can't be recorded; type them in the box. Modifiers: cmd, ctrl, alt, shift."))
                            .font(.caption).foregroundStyle(Theme.muted)
                    }
                    .padding(4)
                }
            }

            GroupBox(tr("颜色", "Colours")) {
                VStack(alignment: .leading, spacing: 8) {
                    if colourable {
                        Toggle(tr("用自己的颜色", "Own colour"), isOn: Binding {
                            model.ownColor(selected) != nil
                        } set: { on in
                            model.setOwnColor(selected, on ? (model.ownColor(selected) ?? [255, 255, 255]) : nil)
                        })
                        if let c = model.ownColor(selected) {
                            ColorPicker(tr("颜色", "Colours"), selection: Binding {
                                color(c)
                            } set: { v in
                                let ns = NSColor(v).usingColorSpace(.sRGB) ?? .white
                                model.setOwnColor(selected, [ns.redComponent, ns.greenComponent, ns.blueComponent]
                                    .map { Int(($0 * 255).rounded()).clamped(0, 255) })
                            }, supportsOpacity: false)
                        } else {
                            Text(tr("现在用的是这个功能的颜色（在「颜色」页改）。", "Uses its function's colour (change it on the Colours page).")).font(.caption).foregroundStyle(Theme.muted)
                        }
                    } else {
                        Text(a == "talk" ? tr("说话键的颜色在「颜色」页改（平时呼吸、按住常亮）。", "The talk key's colours are on the Colours page (breathing at rest, full when held).")
                                         : tr("会话键的颜色就是会话的状态，在「颜色」页改。", "A session key's colour is its session's state; change it on the Colours page."))
                            .font(.caption).foregroundStyle(Theme.muted)
                    }
                }
                .padding(4)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            Spacer()
        }
    }

    private func startRecording() {
        stopRecording()
        recording = true
        let i = selected
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { e in
            guard let combo = comboFor(e) else { return nil }
            model.setAction(i, combo)
            comboText = String(combo.dropFirst(4))
            stopRecording()
            return nil
        }
    }

    private func stopRecording() {
        if let m = monitor { NSEvent.removeMonitor(m) }
        monitor = nil
        recording = false
    }
}
