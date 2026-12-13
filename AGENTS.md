# Zero Hour Earth – Open World

Read `HANDOFF\README.md` first. It covers the project, the layout and the rules. Then `HANDOFF\ARCHITECTURE.md`,
`HANDOFF\ENGINE_TOUCHPOINTS.md`, `HANDOFF\KNOWN_ISSUES.md` and `HANDOFF\WORKFLOW.md`.

Rules (the owner's):
- Answer in Slovak.
- Never start the game or `tools\run-test.ps1` without the owner's consent: they play in another window, and
  `-ClickAt` moves the real mouse.
- After every change to the world server's output, bump `GEN_VERSION` in `worldserver\chunkgen.py`.
- Commit only `engine\` (branch `openworld-095`) with `git commit -q -F <file>`; add files by name, not `git add -A`.
- Before writing code, analyse the relevant files and propose an exact plan.
- **Always warn and ask about anything that limits the mod.** The owner relies on your knowledge. Generals Vanguard
  runs on Windows, Linux, macOS and iPad, so check every decision against all of them, and against frame time.
  Watch for platform APIs (winsock, Win32, PowerShell/.cmd, Windows paths), work on the game's main loop, and
  prototype shortcuts. State the limit plainly and get the owner's yes before taking such a shortcut. Prefer SDL3 and
  the engine's own abstractions; write tooling in Python.
- Never send the owner's personal data (e-mail, name) to external services.

Working in this folder (23 GB, about 90,000 files; the sources are a small part):
- Task "bridges": `HANDOFF\BRIDGES.md` alone is the brief. Open the other documents only when it points to them.
- Never read or search `dist\`, `logs\`, `cache\`, `game\`, `gamedata\`, `graphify-out\`, `engine\build\`, `tools\vcpkg\`.
  Use `rg` with a folder, without `--no-ignore`; no recursive listing from the root.
- Read big files by function, never whole: `GXWorldStream.cpp`, `AIPathfind.cpp`, `chunkgen.py`.
- The folder may hold work that is not committed yet: no `git reset`, `checkout`, `restore`, `stash`, `clean`. Work on a branch of
  your own (`bridges`) in both repositories.
