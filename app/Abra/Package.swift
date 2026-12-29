// swift-tools-version:6.0
// Abra: the macOS app for the Abra agent keypad. It is also the agentdeck daemon (AgentDeck): the agents' hooks
// (agentdeck-hook, shipped in the app) post to it, and it drives the keypad over USB serial. The app changes what
// each key does, the key and screen colours and the brightness, without flashing. Build with app/build.sh.
import PackageDescription

let package = Package(
    name: "Abra",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "AgentDeck", path: "Sources/AgentDeck"),
        .executableTarget(name: "Abra", dependencies: ["AgentDeck"], path: "Sources/Abra"),
        .executableTarget(name: "abrad", dependencies: ["AgentDeck"], path: "Sources/abrad"),
        .executableTarget(name: "agentdeck-hook", path: "Sources/agentdeck-hook"),
        .testTarget(name: "AgentDeckTests", dependencies: ["AgentDeck"], path: "Tests/AgentDeckTests"),
    ],
    swiftLanguageModes: [.v5]
)
