# Zero Hour Earth – Open World

Read `HANDOFF\README.md` first. It covers the project, the layout and the rules. Then `HANDOFF\ARCHITECTURE.md`,
`HANDOFF\ENGINE_TOUCHPOINTS.md`, `HANDOFF\KNOWN_ISSUES.md` and `HANDOFF\WORKFLOW.md`.

Rules (the owner's):
- Answer in Slovak.
- Never start the game or `tools\run-test.ps1` without the owner's consent: they play in another window, and
  `-ClickAt` moves the real mouse.
- After every change to the world server's output, bump `GEN_VERSION` in `worldserver\chunkgen.py`.
- Commit only `engine\` (branch `openworld-074`) with `git commit -q -F <file>`; add files by name, not `git add -A`.
- Before writing code, analyse the relevant files and propose an exact plan.
- **Always warn and ask about anything that limits the mod.** The owner relies on your knowledge. Generals Vanguard
  runs on Windows, Linux, macOS and iPad, so check every decision against all of them, and against frame time.
  Watch for platform APIs (winsock, Win32, PowerShell/.cmd, Windows paths), work on the game's main loop, and
  prototype shortcuts. State the limit plainly and get the owner's yes before taking such a shortcut. Prefer SDL3 and
  the engine's own abstractions; write tooling in Python.
- Never send the owner's personal data (e-mail, name) to external services.
