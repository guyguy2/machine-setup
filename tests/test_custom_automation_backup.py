import os
import stat
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_AI_SCRIPT = REPO_ROOT / "backup-ai-settings.zsh"
RESTORE_AI_SCRIPT = REPO_ROOT / "restore-ai-settings.zsh"

PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>Label</key><string>{label}</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>{home}/dev/loops/turn.sh</string></array>
</dict></plist>
"""


def _write(path: Path, content: str | bytes = "x\n", mode: int | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)
    return path


def _env(home: Path, stubs: Path) -> dict:
    """Isolated HOME; a launchctl stub records any call so tests can prove none happens."""
    stubs.mkdir(exist_ok=True)
    marker = stubs / "launchctl.called"
    _write(stubs / "launchctl", f'#!/bin/sh\necho "$@" >> "{marker}"\n', 0o755)
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PATH"] = f"{stubs}:{env['PATH']}"
    env.pop("XDG_CONFIG_HOME", None)
    return env


def _make_old_home(home: Path, *, with_claude_settings: bool) -> None:
    _write(home / ".claude/CLAUDE.md", "global\n")
    if with_claude_settings:
        hook = f'{{"hooks": {{"Stop": [{{"command": "{home}/.claude/statusline-x.sh"}}]}}}}\n'
        _write(home / ".claude/settings.json", hook)
    bin_dir = home / ".local/bin"
    _write(bin_dir / "ask", "#!/bin/sh\necho ask\n", 0o755)
    _write(bin_dir / "q", "#!/bin/sh\necho q\n", 0o755)
    _write(bin_dir / "imessage-gate", f"#!/usr/bin/env python3\nROOT = '{home}/dev'\n", 0o755)
    _write(bin_dir / "kanban-gate", "#!/usr/bin/env python3\nprint(1)\n", 0o755)
    _write(bin_dir / "vault-gate", "#!/usr/bin/env python3\nprint(2)\n", 0o755)
    # Skipped: a compiled binary, a symlinked allowlisted name, and scripts not on the allowlist
    _write(bin_dir / "gplay", b"\xcf\xfa\xed\xfe" + b"\x00" * 64, 0o755)
    real = _write(home / "dev/elsewhere/mac-gate", "#!/bin/sh\n", 0o755)
    (bin_dir / "mac-gate").symlink_to(real)
    _write(bin_dir / "kanban-telegram-notify", "#!/usr/bin/env python3\n", 0o755)
    _write(bin_dir / "pi-rest-server", "#!/bin/bash\n", 0o755)
    agents = home / "Library/LaunchAgents"
    for label in ("com.guy.backlog-loop", "com.happypuppy.kanban", "com.rhtrade.heartbeat",
                  "com.rhtrade.papertick", "local.pi-backup.rest-server",
                  "com.google.keystone.agent", "com.guy.other", "homebrew.mxcl.postgresql"):
        _write(agents / f"{label}.plist", PLIST.format(label=label, home=home))
    _write(agents / "disabled/com.guy.gtasks-todoist.plist", PLIST.format(label="x", home=home))
    (agents / "com.rhtrade.link.plist").symlink_to(agents / "com.guy.other.plist")


def _backup(home: Path, stubs: Path, zip_path: Path) -> list[str]:
    res = subprocess.run(
        [str(BACKUP_AI_SCRIPT), "-o", str(zip_path)], env=_env(home, stubs), capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    with zipfile.ZipFile(zip_path) as z:
        return z.namelist()


def _restore(home: Path, stubs: Path, source: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(RESTORE_AI_SCRIPT), *args, str(source)], env=_env(home, stubs), capture_output=True, text=True,
    )


def test_backup_stages_only_allowlisted_plain_scripts_and_plists(tmp_path: Path):
    old_home = tmp_path / "old_home"
    _make_old_home(old_home, with_claude_settings=True)
    # A skill CLI symlink must still be handled by the existing code
    _write(old_home / ".agents/skills/s/run.sh", "#!/bin/sh\n", 0o755)
    (old_home / ".local/bin/s-cli").symlink_to(old_home / ".agents/skills/s/run.sh")

    names = {n for n in _backup(old_home, tmp_path / "stubs", tmp_path / "b.zip") if not n.endswith("/")}

    custom = {n for n in names if n.startswith(".custom-backup/")}
    assert custom == {
        ".custom-backup/bin/ask",
        ".custom-backup/bin/q",
        ".custom-backup/bin/imessage-gate",
        ".custom-backup/bin/kanban-gate",
        ".custom-backup/bin/vault-gate",
        ".custom-backup/LaunchAgents/com.guy.backlog-loop.plist",
        ".custom-backup/LaunchAgents/com.happypuppy.kanban.plist",
        ".custom-backup/LaunchAgents/com.rhtrade.heartbeat.plist",
        ".custom-backup/LaunchAgents/com.rhtrade.papertick.plist",
        ".custom-backup/LaunchAgents/local.pi-backup.rest-server.plist",
    }
    assert ".local/bin/s-cli" in names
    assert not any(n.startswith((".local/bin/ask", "Library/")) for n in names)


def test_restore_installs_scripts_and_plists_rewrites_paths_and_never_loads(tmp_path: Path):
    old_home, new_home, stubs = tmp_path / "old_home", tmp_path / "new_home", tmp_path / "stubs"
    _make_old_home(old_home, with_claude_settings=True)
    zip_path = tmp_path / "b.zip"
    _backup(old_home, stubs, zip_path)
    unrelated = _write(new_home / ".local/bin/agy", b"\xcf\xfa\xed\xfe", 0o755)

    res = _restore(new_home, stubs, zip_path, "--verbose")

    assert res.returncode == 0, res.stderr + res.stdout
    for name in ("ask", "q", "imessage-gate", "kanban-gate", "vault-gate"):
        script = new_home / ".local/bin" / name
        assert os.access(script, os.X_OK), name
        assert stat.S_IMODE(script.stat().st_mode) == 0o755
    assert not (new_home / ".local/bin/gplay").exists()
    assert not (new_home / ".local/bin/mac-gate").exists()
    assert unrelated.read_bytes() == b"\xcf\xfa\xed\xfe"
    gate = (new_home / ".local/bin/imessage-gate").read_text()
    assert f"{new_home}/dev" in gate and str(old_home) not in gate
    plist = (new_home / "Library/LaunchAgents/com.guy.backlog-loop.plist").read_text()
    assert f"{new_home}/dev/loops/turn.sh" in plist and str(old_home) not in plist
    assert not (new_home / "Library/LaunchAgents/com.google.keystone.agent.plist").exists()
    assert not (new_home / "Library/LaunchAgents.backup").exists()
    assert not (stubs / "launchctl.called").exists()
    assert "launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.happypuppy.kanban.plist" in res.stdout
    assert "not loaded" in res.stdout


def test_restore_detects_the_old_home_from_the_plists_when_nothing_else_has_it(tmp_path: Path):
    new_home, stubs = tmp_path / "new_home", tmp_path / "stubs"
    zip_path = tmp_path / "b.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr(".claude/CLAUDE.md", "global\n")
        z.writestr(
            ".custom-backup/LaunchAgents/com.rhtrade.heartbeat.plist",
            PLIST.format(label="com.rhtrade.heartbeat", home="/Users/olduser"),
        )
        z.writestr(".custom-backup/bin/ask", "#!/bin/sh\ncd /Users/olduser/dev\n")

    res = _restore(new_home, stubs, zip_path)

    assert res.returncode == 0, res.stderr + res.stdout
    plist = (new_home / "Library/LaunchAgents/com.rhtrade.heartbeat.plist").read_text()
    assert f"{new_home}/dev/loops/turn.sh" in plist and "olduser" not in plist
    assert f"cd {new_home}/dev" in (new_home / ".local/bin/ask").read_text()


def test_restore_is_idempotent_and_saves_a_different_existing_file_first(tmp_path: Path):
    old_home, new_home, stubs = tmp_path / "old_home", tmp_path / "new_home", tmp_path / "stubs"
    _make_old_home(old_home, with_claude_settings=True)
    zip_path = tmp_path / "b.zip"
    _backup(old_home, stubs, zip_path)
    assert _restore(new_home, stubs, zip_path).returncode == 0

    again = _restore(new_home, stubs, zip_path)

    assert again.returncode == 0, again.stderr + again.stdout
    assert not (new_home / ".local/bin.backup").exists()
    assert not (new_home / "Library/LaunchAgents.backup").exists()

    edited = new_home / ".local/bin/q"
    edited.write_text("#!/bin/sh\necho newer local edit\n")
    link_target = _write(tmp_path / "elsewhere/kanban-gate", "keep me\n")
    (new_home / ".local/bin/kanban-gate").unlink()
    (new_home / ".local/bin/kanban-gate").symlink_to(link_target)

    third = _restore(new_home, stubs, zip_path)

    assert third.returncode == 0, third.stderr + third.stdout
    assert (new_home / ".local/bin.backup/q").read_text() == "#!/bin/sh\necho newer local edit\n"
    assert "echo q" in edited.read_text()
    assert (new_home / ".local/bin/kanban-gate").is_symlink()
    assert link_target.read_text() == "keep me\n"
    assert "symlink" in third.stderr
    assert not (stubs / "launchctl.called").exists()


def test_restore_dry_run_lists_but_writes_nothing(tmp_path: Path):
    old_home, new_home, stubs = tmp_path / "old_home", tmp_path / "new_home", tmp_path / "stubs"
    _make_old_home(old_home, with_claude_settings=True)
    zip_path = tmp_path / "b.zip"
    _backup(old_home, stubs, zip_path)
    new_home.mkdir()

    res = _restore(new_home, stubs, zip_path, "--dry-run")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "gate scripts: ask" in res.stdout
    assert "com.guy.backlog-loop.plist" in res.stdout
    assert list(new_home.iterdir()) == []
    assert not (stubs / "launchctl.called").exists()
