# CLAUDE.md (raspberry-pi/)

Guidance for work in this folder. Loaded in addition to the repo root CLAUDE.md. The repo is public: no secrets, see below.

Bash scripts that rebuild a Raspberry Pi 5 (Raspberry Pi OS / Debian) from a blank card. Not macOS.
**To set up or restore a Pi, follow `raspberry-pi/README.md`**: it is the runbook, written for an AI agent to execute.

- `raspberry-pi/bootstrap.sh`: `curl | bash` entry point on a fresh image (installs git, clones, runs `restore.sh`).
- `raspberry-pi/restore.sh [--dry-run] [--only steps]`: steps apt-sources apt system tailscale brew uv npm omzsh
  dotfiles github repos links pihole agents pi-status rei mail lab alerts shell systemd (an unknown name exits 2). Safe to re-run;
  failed npm/agents installs are listed at the end (exit 1).
- `raspberry-pi/save.sh [--push]`: rewrites `raspberry-pi/snapshot/` (dotfiles, apt/Homebrew/uv/npm lists, units,
  `system.txt`, `repos.txt`) and commits only `snapshot/`; then warns about unpushed work in `~/dev`. `upd` runs it.
- No secrets in git (public repo). Agent state, sign-ins, secrets and app data go in the nightly encrypted restic
  backup on Google Drive (`raspberry-pi/backup/`, design in `raspberry-pi/MULTI-PI.md`), restored with
  `pi-restore-state` (dry run first, `--yes` to write). New secret or data file to keep → `raspberry-pi/backup/includes.txt`.
  Never put secrets, SSH private keys, history or files over 100 KB in `snapshot/` (`save.sh` enforces this). Add
  paths to the `dotfiles` list at the top of `save.sh`.
- Folders symlinked from `~/dev` (edit them here, never keep a second copy): `bin/` (`~/dev/scripts`: Hermes,
  OpenClaw launchers), `pi-status/` (`~/dev/pi-status`), `services/pihole/` (`~/dev/pihole`: Pi-hole
  docker compose; `.env` gitignored), `services/hermes-proxy/` (`~/dev/hermes-proxy`: Caddyfile that serves Hermes under `/hermes` on the tailnet), and, outside the repo, `~/dev/openclaw_node` → `~/.local/share/openclaw_node` (the npm
  project `openclaw-gateway.service` runs from; OpenClaw is on hold). Pi-hole's data is in `~/.local/share/pihole`.
- `raspberry-pi/pi-status/` is the Pi's status web page (uv project, stdlib-only server, pytest + Playwright tests; see
  its README). It runs as the user unit `pi-status.service`, published over HTTPS by `tailscale serve --bg 8080`. The
  page doesn't poll and offers a Restart now button when its code on disk is newer than the running server. Run
  `uv run pytest` in `~/dev/pi-status` after changing it. The Python is type-checked with pyright and kept at 0 errors.
  The JavaScript is inline in `index.html`; use grep there. Commit `pi-status/` changes yourself.
- After changing a script: `shellcheck -S warning raspberry-pi/*.sh` and `raspberry-pi/restore.sh --dry-run`.
- `.githooks/pre-commit` (on via `git config core.hooksPath .githooks`; restore.sh's links step sets it): gitleaks on
  staged changes, the tailnet name, `bash -n` + shellcheck on staged bash scripts, the pi-checkup tests when
  `checkup/` is staged. `.github/workflows/ci.yml` runs gitleaks on all history, the script checks and the pi-checkup
  tests on every push (`gh run watch`).
- `raspberry-pi/docker/README.md`: notes on the Docker setup, how to add a container service, and Caddy 2 as a
  possible single reverse proxy later.
- `raspberry-pi/checkup/` (see its README): `pi-checkup [domain...]`, a read-only checkup (health services docker repos updates packages security agents backup
  drift), OK/INFO/WARN lines, exit 1 on warnings. The `pi-checkup` skill (`checkup/skill/`) runs it and sends an agent per
  domain with warnings. Add mechanical checks here, not to the skill; accepted warnings go in its `ACCEPTED` list.
- `raspberry-pi/alert/`: `pi-alert`, Telegram alerts from the Hermes bot (failed units via top-level `OnFailure=`
  drop-ins, user and system; 08:00 digest of new pi-checkup warnings; 5-minute docker/Pi-hole watch). Tests in
  `alert/tests` (pre-commit and CI run them). README.md "Alerts".
- `save.sh --to DIR` writes a snapshot to a new DIR instead (pi-checkup's drift check compares it with `snapshot/`).
- `raspberry-pi/IDEAS.md` is the backlog of possible new uses for the Pi (none set up yet). When one gets built, move
  it into the runbook and delete its row there.

