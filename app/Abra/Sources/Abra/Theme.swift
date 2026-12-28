import SwiftUI

/// Abra's light language (docs/visual-language.md): a near-black page, dark cards edged in their state colour,
/// the state colours are the brand. The same values as the keypad's screen (firmware, BOARD_V2).
enum Theme {
    static func hex(_ v: UInt32) -> Color {
        Color(.sRGB, red: Double(v >> 16 & 0xff) / 255, green: Double(v >> 8 & 0xff) / 255, blue: Double(v & 0xff) / 255)
    }
    static let night = hex(0x121016)     // the page
    static let card = hex(0x1C1A22)      // cards, the title bar
    static let raised = hex(0x26232E)    // a card on a card (a key on the board)
    static let edge = hex(0x2E2B36)      // lines, idle edges
    static let text = Color.white
    static let body = hex(0xC9C6D4)
    static let muted = hex(0x8A8696)
    static let amber = hex(0xFF9600)     // waiting for you; also the app's accent
    static let blue = hex(0x3D8BFF)      // working
    static let violet = hex(0xA066FF)    // done
    static let red = hex(0xFF5A2A)       // error
    static let idle = hex(0x5E5B68)      // idle
    static let teal = hex(0x2EC4A0)      // the second answer colour (answers: blue, teal, amber, violet)
    static let gold = hex(0xF7C548)      // the star, shared with Cadabra
    static let radius: CGFloat = 10
}

/// The Abra logo: a screen over six lights, on its 64-unit grid (docs/visual-language/make_assets.py draws the
/// same for the app icon). Lights: amber blue violet / red-orange idle amber.
struct AbraMark: View {
    var size: CGFloat = 28
    var body: some View {
        Canvas { ctx, sz in
            let s = sz.width / 64
            ctx.fill(Path(roundedRect: CGRect(x: 0, y: 0, width: 64 * s, height: 64 * s), cornerRadius: 16 * s),
                     with: .color(Theme.night))
            let screen = Path(roundedRect: CGRect(x: 10 * s, y: 10 * s, width: 44 * s, height: 18 * s), cornerRadius: 4 * s)
            ctx.fill(screen, with: .color(Theme.hex(0x0B0E1C)))
            ctx.stroke(screen, with: .color(Theme.edge), lineWidth: max(0.5, 0.6 * s))
            let lights: [(CGFloat, CGFloat, Color)] = [(17, 39, Theme.amber), (32, 39, Theme.blue), (47, 39, Theme.violet),
                                                       (17, 52, Theme.red), (32, 52, Theme.idle), (47, 52, Theme.amber)]
            for (x, y, c) in lights {
                if size >= 48, c != Theme.idle {
                    ctx.fill(Path(ellipseIn: CGRect(x: (x - 9) * s, y: (y - 9) * s, width: 18 * s, height: 18 * s)),
                             with: .radialGradient(Gradient(colors: [c.opacity(0.55), c.opacity(0)]),
                                                   center: CGPoint(x: x * s, y: y * s), startRadius: 0, endRadius: 9 * s))
                }
                ctx.fill(Path(ellipseIn: CGRect(x: (x - 5) * s, y: (y - 5) * s, width: 10 * s, height: 10 * s)), with: .color(c))
            }
        }
        .frame(width: size, height: size)
    }
}

/// A pill filled with a state colour, text in the colour that reads on it (near-black on amber, else white).
struct StatePill: View {
    let text: String
    let color: Color
    var dark: Bool = false   // near-black text (on amber)
    var body: some View {
        Text(text)
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(dark ? Theme.night : .white)
            .padding(.horizontal, 9).padding(.vertical, 3)
            .background(Capsule().fill(color))
    }
}

/// Cards on the night page: the grouped-form look, dark.
extension View {
    func abraPage() -> some View {
        self.scrollContentBackground(.hidden).background(Theme.night)
    }
}
