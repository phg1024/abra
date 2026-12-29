import AgentDeck
import Foundation

/// The agentdeck daemon, inside the app (12-29: was a Python launchd service): the agents' hooks post to it on
/// 127.0.0.1:47823 and it drives the keypad over USB. The app's own pages talk to it over the same HTTP API.
/// Started before the window opens; it runs as long as Abra does (quitting Abra stops it, and the hooks then go
/// quiet: the agents ask in their own dialogs).
final class DaemonHost: @unchecked Sendable {
    static let shared = DaemonHost()

    private let deck = Deck()
    private let lock = NSLock()
    private var _problem: String?
    private var activity: NSObjectProtocol?

    /// why the daemon is not running (the port is taken by another one), or nil
    var problem: String? {
        lock.lock()
        defer { lock.unlock() }
        return _problem
    }

    func start() {
        signal(SIGPIPE, SIG_IGN)
        if ProcessInfo.processInfo.environment["AGENTDECK_LOG"] != "-" {
            Log.shared.toFile(NSHomeDirectory() + "/Library/Logs/agentdeck.log")
        }
        // the keypad and the hooks must not wait on App Nap while Abra sits in the menu bar with no window
        activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep],
                                                         reason: "Abra talks to the keypad and the agents' hooks")
        let t = Thread { [self] in
            var told = false
            while true {
                do {
                    try deck.start()
                    set(nil)
                    return
                } catch {
                    // another daemon holds the port (an old agentdeck service, a second Abra): try again until it goes
                    if !told { Log.shared.write(["agentdeck not started:", "\(error)", "- trying again every 5 s"]) }
                    told = true
                    set("\(error)")
                    Thread.sleep(forTimeInterval: 5)
                }
            }
        }
        t.name = "agentdeck start"
        t.start()
    }

    private func set(_ p: String?) {
        lock.lock()
        _problem = p
        lock.unlock()
    }
}
