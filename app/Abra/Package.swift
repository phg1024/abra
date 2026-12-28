// swift-tools-version:6.0
// Abra: the macOS app for the Abra agent keypad. Changes what each key does, the key and screen colours and the
// brightness through the agentdeck daemon, without flashing. Build with app/build.sh.
import PackageDescription

let package = Package(
    name: "Abra",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(name: "Abra", path: "Sources/Abra"),
    ],
    swiftLanguageModes: [.v5]
)
