// The daemon's session state machine (12-28): every transition in the table, events a phase ignores, and the
// keypad's order. Runs without a daemon: swift test --package-path app/Abra (was tests/test_states.py)
@testable import AgentDeck
import Foundation
import Testing

func sess(_ phase: String, _ slot: Int = 1, since: Double = 0, active: Double = 0) -> Session {
    Session(id: "s\(slot)", slot: slot, phase: phase, since: since, active: active)
}

@Test func everyPhaseTimesEveryEvent() {
    // the result is the table's, or unchanged
    for (ev, t) in Phase.transitions {
        for ph in Phase.all {
            let s = sess(ph)
            s.step(ev)
            let want = t[ph] ?? t["*"] ?? ph
            #expect(s.phase == want, "\(ph) --\(ev)--> \(want)")
        }
    }
}

@Test func aWholeTurn() {
    let s = sess(Phase.idle)
    for (ev, want) in [("prompt", Phase.working), ("request_held", Phase.waitKeypad), ("handed_back", Phase.waitApp),
                       ("answered", Phase.working), ("reply", Phase.doneUnread), ("seen", Phase.doneRead),
                       ("asked", Phase.asked), ("tool", Phase.working), ("failed", Phase.error), ("seen", Phase.errorSeen)] {
        s.step(ev)
        #expect(s.phase == want, "turn: \(ev) -> \(want)")
    }
}

@Test func leavingAskedClearsTheQuestion() {
    let s = sess(Phase.doneRead)
    s.blocked = "要我继续吗？"
    s.step("asked")
    s.step("prompt")
    #expect(s.blocked == nil && s.phase == Phase.working)
}

@Test func seenLeavesWhatIsNotAResultAlone() {
    for ph in [Phase.working, Phase.waitKeypad, Phase.waitApp, Phase.asked, Phase.idle] {
        let s = sess(ph)
        #expect(!s.step("seen") && s.phase == ph, "seen leaves \(ph) alone")
    }
}

@Test func keypadOrder() {
    // waiting (oldest first), errors, new results, read results, running, idle; recent first inside those
    let t = Date().timeIntervalSince1970
    let pool = [sess(Phase.idle, 1, active: t), sess(Phase.working, 2, active: t - 5), sess(Phase.working, 3, active: t - 1),
                sess(Phase.doneRead, 4, active: t), sess(Phase.doneUnread, 5, active: t - 50), sess(Phase.error, 6),
                sess(Phase.asked, 7, since: t - 10), sess(Phase.waitKeypad, 8, since: t - 1),
                sess(Phase.waitKeypad, 9, since: t - 9), sess(Phase.errorSeen, 10, active: t - 100)]
    let order = pool.sorted { Phase.less($0.key, $1.key) }.map { $0.slot! }
    #expect(order == [9, 8, 7, 6, 5, 4, 10, 3, 2, 1])
}

@Test func whatTheKeypadIsTold() {
    #expect([Phase.waitKeypad, Phase.waitApp, Phase.asked].allSatisfy { Phase.view[$0]!.state == "perm" },
            "waiting phases show amber")
    #expect(Phase.all.filter { Phase.view[$0]!.unread } == [Phase.error, Phase.doneUnread],
            "unread only on new results and errors")
}

@Test func keyCombos() {
    for good in ["key:cmd+shift+4", "key:backspace", "key:f5", "key:a", "key:+", "slot1", "key:ctrl++"] {
        #expect(validAction(.string(good)), "\(good) is valid")
    }
    for bad in ["key:hyper+x", "key:cmd+", "rm -rf", "key:", "key:cmd+alt+shift+ctrl+a"] {
        #expect(!validAction(.string(bad)), "\(bad) is refused")
    }
}

@Test func jsonKeepsBoolsAndIntsApart() throws {
    let j = try #require(JSON.parse(#"{"a": true, "b": 1, "c": 1.5, "d": [null, "x"]}"#))
    #expect(j["a"] == .bool(true) && j["b"] == .int(1) && j["c"] == .double(1.5) && j["d"][0].isNull)
    #expect(j["a"].int == nil, "true is not an int")
    #expect(validPick([[1]], ["qs": [["m": 0, "o": [["a", ""], ["b", ""]]]]]))
    #expect(!validPick([[true]], ["qs": [["m": 0, "o": [["a", ""], ["b", ""]]]]]), "a bool is not an index")
}
