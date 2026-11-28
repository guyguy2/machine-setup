import datetime
import json
import os
import plistlib
import stat
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_AI_SCRIPT = REPO_ROOT / "backup-ai-settings.zsh"
RESTORE_AI_SCRIPT = REPO_ROOT / "restore-ai-settings.zsh"
BACKUP_DEV_SCRIPT = REPO_ROOT / "backup-dev-environment.zsh"
INSTALL_SCRIPT = REPO_ROOT / "install-homebrew-new-mac.zsh"


def _make_executable(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _sample_rex_plist() -> dict:
    return {
        # Portable preferences that MUST be preserved
        "Workspace.appearance": "system",
        "Workspace.darkThemeID": "merino-dark",
        "Workspace.lightThemeID": "merino-light",
        "Workspace.terminalFontName": "JetBrainsMono Nerd Font Mono",
        "Workspace.terminalFontPointSize": 14.0,
        "Workspace.tabStyle": "horizontal",
        "rex.agents.names-sessions": True,
        "rex.server.run-mode": "bundled",
        "SUAutomaticallyUpdate": True,
        "Onboarding.firstRun": "done",
        # Machine-specific / ephemeral keys that MUST be excluded
        "Workspace.programActivitySeen": {"receipts": [{"block": "block:123"}]},
        "Workspace.lastFocusedSession": b'{"sessionID":"session:abc"}',
        "rex.local-server.cached-route.v1": {
            "endpoint": "unix:///Users/olduser/Library/Application%20Support/rex/server.sock",
            "serverInstanceID": "uuid-1234",
        },
        "RexSync.servers": b'{"formatVersion":1,"records":[]}',
        "rex.sync.hosts-migrated.v1": True,
        "NSWindow Frame Workspace": "0 0 1920 1080 0 0 1920 1080 ",
        "NSNavLastRootDirectory": "~/Desktop",
        "AppleLanguages": ["en-US"],
        "SUHasLaunchedBefore": True,
        "SULastCheckTime": datetime.datetime(2026, 11, 28, 12, 0, 0),
        "SUUpdateGroupIdentifier": 2025155150,
    }


def _stub_bin_dir(
    tmp_path: Path,
    hosts_payload: dict | None = None,
    existing_defaults: dict | None = None,
) -> tuple[Path, Path]:
    """Create stubbed rex, defaults, and pgrep executables in an isolated bin dir."""
    bin_dir = tmp_path / "stub_bin"
    bin_dir.mkdir()
    state_dir = tmp_path / "stub_state"
    state_dir.mkdir()

    hosts_json = json.dumps(hosts_payload or {"home": {"this_machine": True}, "hosts": []})
    rex_log = state_dir / "rex.log"
    _make_executable(
        bin_dir / "rex",
        f"""#!/usr/bin/env python3
import sys
log = {str(rex_log)!r}
with open(log, "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if args[:3] == ["hosts", "list", "--json"]:
    print({hosts_json!r})
    sys.exit(0)
if args[:2] in (["hosts", "add"], ["config", "check"], ["config", "reload"]):
    sys.exit(0)
sys.exit(0)
""",
    )

    defaults_store = state_dir / "defaults-com.superlogical.rex.plist"
    if existing_defaults is not None:
        with open(defaults_store, "wb") as f:
            plistlib.dump(existing_defaults, f, fmt=plistlib.FMT_XML)

    _make_executable(
        bin_dir / "defaults",
        f"""#!/usr/bin/env python3
import os, plistlib, shutil, sys
store = {str(defaults_store)!r}
args = sys.argv[1:]
if len(args) >= 3 and args[0] == "export" and args[1] == "com.superlogical.rex":
    dst = args[2]
    if not os.path.exists(store):
        sys.exit(1)
    shutil.copyfile(store, dst)
    sys.exit(0)
if len(args) >= 3 and args[0] == "import" and args[1] == "com.superlogical.rex":
    src = args[2]
    with open(src, "rb") as f:
        data = plistlib.load(f)
    with open(store, "wb") as f:
        plistlib.dump(data, f, fmt=plistlib.FMT_XML, sort_keys=True)
    sys.exit(0)
sys.exit(1)
""",
    )

    _make_executable(bin_dir / "pgrep", "#!/bin/sh\nexit 1\n")

    return bin_dir, state_dir


def test_backup_and_restore_rex_via_ai_settings_scripts(tmp_path: Path):
    # 1. Source machine with Rex settings (and minimal Claude settings)
    old_home = tmp_path / "old_home"
    rex_cfg = old_home / ".config" / "rex"
    rex_cfg.mkdir(parents=True)
    (rex_cfg / "init.lua").write_text('rex.bind("ctrl+h", "pane.focus", { direction = "left" })\n', encoding="utf-8")
    _make_executable(
        rex_cfg / "agent-session-start.sh",
        '#!/usr/bin/env bash\nREX_BIN="/Users/olduser/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"\n',
    )
    (rex_cfg / ".DS_Store").write_bytes(b"junk")

    prefs_dir = old_home / "Library" / "Preferences"
    prefs_dir.mkdir(parents=True)
    with open(prefs_dir / "com.superlogical.rex.plist", "wb") as f:
        plistlib.dump(_sample_rex_plist(), f, fmt=plistlib.FMT_BINARY)

    hosts_payload = {
        "home": {"this_machine": True},
        "hosts": [{"label": "studio", "endpoints": ["ssh://studio.ts.net"], "icon": "desktop"}],
    }
    bin_dir, state_dir = _stub_bin_dir(
        tmp_path,
        hosts_payload=hosts_payload,
        existing_defaults={
            "rex.local-server.cached-route.v1": {"serverInstanceID": "local-machine-id"},
            "Workspace.darkThemeID": "default-dark",
        },
    )

    workdir = tmp_path / "work"
    workdir.mkdir()

    env_old = os.environ.copy()
    env_old["HOME"] = str(old_home)
    env_old.pop("XDG_CONFIG_HOME", None)
    env_old["PATH"] = f"{bin_dir}:{env_old['PATH']}"

    # Run via backup-dev-environment.zsh (which invokes backup-ai-settings.zsh)
    res_backup = subprocess.run(
        [str(BACKUP_DEV_SCRIPT), "--skip-dotfiles", "--verbose"],
        cwd=workdir,
        env=env_old,
        capture_output=True,
        text=True,
    )
    assert res_backup.returncode == 0, res_backup.stderr + res_backup.stdout

    zips = list((workdir / "data").glob("ai-settings-*.zip"))
    assert len(zips) == 1
    zip_path = zips[0]

    # Inspect zip contents
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert ".config/rex/init.lua" in names
        assert ".config/rex/agent-session-start.sh" in names
        assert ".config/rex/.DS_Store" not in names
        assert ".rex-backup/com.superlogical.rex.plist" in names
        assert ".rex-backup/hosts.json" in names

        exported = plistlib.loads(zf.read(".rex-backup/com.superlogical.rex.plist"))
        assert exported["Workspace.darkThemeID"] == "merino-dark"
        assert exported["Workspace.terminalFontName"] == "JetBrainsMono Nerd Font Mono"
        for excluded in (
            "Workspace.programActivitySeen",
            "Workspace.lastFocusedSession",
            "rex.local-server.cached-route.v1",
            "RexSync.servers",
            "rex.sync.hosts-migrated.v1",
            "NSWindow Frame Workspace",
            "NSNavLastRootDirectory",
            "AppleLanguages",
            "SUHasLaunchedBefore",
            "SULastCheckTime",
            "SUUpdateGroupIdentifier",
        ):
            assert excluded not in exported, f"Machine-specific key leaked: {excluded}"

        hosts_data = json.loads(zf.read(".rex-backup/hosts.json"))
        assert hosts_data["hosts"][0]["label"] == "studio"

    # 2. Target machine restore via restore-ai-settings.zsh
    new_home = tmp_path / "new_home"
    existing_cfg = new_home / ".config" / "rex"
    existing_cfg.mkdir(parents=True)
    (existing_cfg / "init.lua").write_text("-- old local config\n", encoding="utf-8")

    # Reset stub rex log before restore phase
    (state_dir / "rex.log").write_text("", encoding="utf-8")

    # Stub hosts list to return empty on the new machine so 'studio' gets added
    _make_executable(
        bin_dir / "rex",
        f"""#!/usr/bin/env python3
import sys
with open({str(state_dir / "rex.log")!r}, "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if args[:3] == ["hosts", "list", "--json"]:
    print('{{"home": {{"this_machine": true}}, "hosts": []}}')
sys.exit(0)
""",
    )

    env_new = os.environ.copy()
    env_new["HOME"] = str(new_home)
    env_new.pop("XDG_CONFIG_HOME", None)
    env_new["PATH"] = f"{bin_dir}:{env_new['PATH']}"

    # 2a. Dry-run must not modify existing config or defaults
    dry = subprocess.run(
        [str(RESTORE_AI_SCRIPT), "--dry-run", str(zip_path)],
        env=env_new,
        capture_output=True,
        text=True,
    )
    assert dry.returncode == 0, dry.stderr + dry.stdout
    assert "~/.config/rex/" in dry.stdout
    assert "com.superlogical.rex" in dry.stdout
    assert (existing_cfg / "init.lua").read_text(encoding="utf-8") == "-- old local config\n"
    assert not (new_home / ".config" / "rex.backup").exists()

    # 2b. Full restore
    res_restore = subprocess.run(
        [str(RESTORE_AI_SCRIPT), "--verbose", str(zip_path)],
        env=env_new,
        capture_output=True,
        text=True,
    )
    assert res_restore.returncode == 0, res_restore.stderr + res_restore.stdout

    # Previous ~/.config/rex backed up; no .rex-backup directory leaked into ~
    assert (new_home / ".config" / "rex.backup" / "init.lua").read_text(encoding="utf-8") == "-- old local config\n"
    assert not (new_home / ".rex-backup").exists()

    # Restored config has rewritten home path and +x bit
    restored_script = new_home / ".config" / "rex" / "agent-session-start.sh"
    script_text = restored_script.read_text(encoding="utf-8")
    assert "/Users/olduser" not in script_text
    assert f"{new_home}/Library/Application Support/com.superlogical.rex" in script_text
    assert os.access(restored_script, os.X_OK)

    # Defaults merged (portable keys updated, machine-local key preserved, backup written)
    assert (new_home / ".config" / "rex-prefs.backup.plist").is_file()
    with open(state_dir / "defaults-com.superlogical.rex.plist", "rb") as f:
        merged = plistlib.load(f)
    assert merged["Workspace.darkThemeID"] == "merino-dark"
    assert merged["Workspace.terminalFontPointSize"] == 14.0
    assert merged["rex.local-server.cached-route.v1"]["serverInstanceID"] == "local-machine-id"

    # Remote host restored and config check/reload invoked
    rex_calls = (state_dir / "rex.log").read_text(encoding="utf-8").splitlines()
    assert "hosts add --icon desktop studio ssh://studio.ts.net" in rex_calls
    assert any(line.startswith("config check") for line in rex_calls)
    assert any(line.startswith("config reload") for line in rex_calls)


def test_install_script_mentions_rex_in_help_and_terminal_phase():
    help_res = subprocess.run([str(INSTALL_SCRIPT), "--help"], capture_output=True, text=True)
    assert help_res.returncode == 0
    assert "Rex" in help_res.stdout

    dry_res = subprocess.run(
        [
            str(INSTALL_SCRIPT),
            "--dry-run",
            "--skip-homebrew",
            "--skip-shell-framework",
            "--skip-cli-tools",
            "--skip-gui-apps",
        ],
        capture_output=True,
        text=True,
    )
    assert dry_res.returncode == 0, dry_res.stderr + dry_res.stdout
    assert "Rex" in dry_res.stdout
