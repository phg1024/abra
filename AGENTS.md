# Abra: notes for AI agents

- **Asked to set up Abra on a Mac?** Follow [docs/SETUP.md](docs/SETUP.md) (Chinese: [docs/SETUP.zh.md](docs/SETUP.zh.md)).
  Run `python3 install/doctor.py` before you start and after every step; it is read-only and says how to fix each
  failed check. Stop and ask the person for the steps marked USER.
- **Asked how to use it?** [docs/GUIDE.md](docs/GUIDE.md) / [docs/GUIDE.zh.md](docs/GUIDE.zh.md).
- **Building the hardware:** [docs/BUILD.md](docs/BUILD.md) / [docs/BUILD.zh.md](docs/BUILD.zh.md).
- Docs come in pairs: `X.md` (English) and `X.zh.md` (Chinese). Change both together.
- Tests (no keypad needed): `/usr/bin/python3 tests/test_flow.py`, `/usr/bin/python3 tests/test_keypad.py`,
  `/usr/bin/python3 tests/test_memory.py` (about a minute),
  `swift test --package-path app/Abra`. The Mac side (the daemon and the hook) is Swift, in `app/Abra/`.
