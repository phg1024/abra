import Foundation

/// The app's language: follows the system (Chinese if the first preferred language is Chinese, else English), or
/// what was picked on the 状态 / Status page (UserDefaults "lang": "zh", "en", or none).
enum Lang: String, CaseIterable {
    case system, zh, en
}

var appLang: Lang = Lang(rawValue: UserDefaults.standard.string(forKey: "lang") ?? "") ?? .system

var useChinese: Bool {
    switch appLang {
    case .zh: return true
    case .en: return false
    case .system: return (Locale.preferredLanguages.first ?? "en").hasPrefix("zh")
    }
}

/// a string in both languages: tr("颜色", "Colours")
func tr(_ zh: String, _ en: String) -> String { useChinese ? zh : en }
