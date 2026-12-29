// abrad: the agentdeck daemon without the app (the tests run it; Abra.app runs the same code in-process).
//   abrad      serve on 127.0.0.1:$AGENTDECK_PORT until killed, logging to stdout
// Honours AGENTDECK_PORT, AGENTDECK_DIR, AGENTDECK_WAIT_S, AGENTDECK_CODEX_WAIT_S, CODEX_HOME, AGENTDECK_SERIAL,
// AGENTDECK_SYSTEM_LANG and AGENTDECK_TEST_CHOICES.
import AgentDeck
import Foundation

signal(SIGPIPE, SIG_IGN)
let deck = Deck()
do {
    try deck.start()
} catch {
    FileHandle.standardError.write(Data("abrad: \(error)\n".utf8))
    exit(1)
}
while true { sleep(3600) }
