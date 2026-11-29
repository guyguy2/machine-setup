import json
import os
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SETUP_SCRIPT = REPO_ROOT / "setup-android-workspace.zsh"


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test User")


def _make_executable(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _create_mock_remotes(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create local bare remotes for android-hub and android-cicd plus a working hub source."""
    hub_src = tmp_path / "src-android-hub"
    _init_repo(hub_src)
    (hub_src / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (hub_src / "README.md").write_text("# Hub README\n", encoding="utf-8")
    (hub_src / "skills" / "demo-skill").mkdir(parents=True)
    (hub_src / "skills" / "demo-skill" / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
    (hub_src / "scripts").mkdir(parents=True)
    _make_executable(
        hub_src / "scripts" / "sync-skills.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\necho 'sync-skills ok'\n",
    )
    _make_executable(
        hub_src / "tools" / "kanban" / "kanban",
        "#!/usr/bin/env bash\necho 'kanban ok'\n",
    )
    _make_executable(
        hub_src / "bootstrap.sh",
        """#!/usr/bin/env bash
set -euo pipefail
HUB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "$HUB_DIR/.." && pwd)"
DRY_RUN=false
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=true
link_item() {
  if $DRY_RUN; then
    echo "[dry-run] ln -sfn $1 $2"
    return 0
  fi
  mkdir -p "$(dirname "$2")"
  ln -sfn "$1" "$2"
}
link_item "../android-hub/skills" "$WORKSPACE_ROOT/.agents/skills"
link_item "../android-hub/skills" "$WORKSPACE_ROOT/.claude/skills"
link_item "android-hub/AGENTS.md" "$WORKSPACE_ROOT/AGENTS.md"
link_item "android-hub/AGENTS.md" "$WORKSPACE_ROOT/CLAUDE.md"
link_item "android-hub/README.md" "$WORKSPACE_ROOT/README.md"
link_item "android-hub/scripts" "$WORKSPACE_ROOT/scripts"
link_item "android-hub/tools" "$WORKSPACE_ROOT/tools"
link_item "$WORKSPACE_ROOT/tools/kanban/kanban" "$HOME/.local/bin/kanban"
if [[ -f "$WORKSPACE_ROOT/cicd/workspace-state.md" ]]; then
  link_item "cicd/workspace-state.md" "$WORKSPACE_ROOT/STATE.md"
fi
bash "$HUB_DIR/scripts/sync-skills.sh"
""",
    )
    _git(hub_src, "add", ".")
    _git(hub_src, "commit", "-m", "initial hub")

    hub_bare = tmp_path / "android-hub.git"
    subprocess.run(
        ["git", "clone", "--bare", str(hub_src), str(hub_bare)],
        check=True,
        capture_output=True,
        text=True,
    )

    cicd_src = tmp_path / "src-android-cicd"
    _init_repo(cicd_src)
    (cicd_src / "workspace-state.md").write_text("# State\n", encoding="utf-8")
    (cicd_src / ".agents" / "skills").mkdir(parents=True)
    _git(cicd_src, "add", ".")
    _git(cicd_src, "commit", "-m", "initial cicd")

    cicd_bare = tmp_path / "android-cicd.git"
    subprocess.run(
        ["git", "clone", "--bare", str(cicd_src), str(cicd_bare)],
        check=True,
        capture_output=True,
        text=True,
    )

    return hub_bare, cicd_bare, hub_src


def _run_setup(
    tmp_path: Path,
    hub_bare: Path,
    cicd_bare: Path,
    *args: str,
    home: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    fake_home = home or (tmp_path / "home")
    fake_home.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["HOME"] = str(fake_home)
    env["ANDROID_HUB_REPO"] = str(hub_bare)
    env["ANDROID_CICD_REPO"] = str(cicd_bare)
    return subprocess.run(
        [str(SETUP_SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
    )


def test_fresh_bootstrap_clones_repos_and_links_workspace(tmp_path: Path):
    hub_bare, cicd_bare, _ = _create_mock_remotes(tmp_path)
    fake_home = tmp_path / "home"
    target = fake_home / "dev" / "android"

    res = _run_setup(tmp_path, hub_bare, cicd_bare, "--verbose", home=fake_home)
    assert res.returncode == 0, res.stderr + res.stdout

    for sub in ("prod", "wip", "games", "prototypes"):
        assert (target / sub).is_dir()

    assert (target / "android-hub" / ".git").is_dir()
    assert (target / "cicd" / ".git").is_dir()

    skills_json = json.loads((target / ".agents" / "skills.json").read_text(encoding="utf-8"))
    paths = [entry["path"] for entry in skills_json["entries"]]
    assert paths == [".agents/skills", ".claude/skills", "cicd/.agents/skills"]

    assert (target / "AGENTS.md").is_symlink()
    assert (target / "CLAUDE.md").is_symlink()
    assert (target / "README.md").is_symlink()
    assert (target / "scripts").is_symlink()
    assert (target / "tools").is_symlink()
    assert (target / "STATE.md").is_symlink()
    assert (target / ".agents" / "skills").is_symlink()
    assert (target / ".claude" / "skills").is_symlink()
    assert (fake_home / ".local" / "bin" / "kanban").is_symlink()

    # Re-running without --pull is idempotent
    res_rerun = _run_setup(tmp_path, hub_bare, cicd_bare, home=fake_home)
    assert res_rerun.returncode == 0, res_rerun.stderr + res_rerun.stdout
    assert "already cloned" in res_rerun.stdout


def test_pull_updates_clean_repo_and_skips_dirty_repo(tmp_path: Path):
    hub_bare, cicd_bare, hub_src = _create_mock_remotes(tmp_path)
    fake_home = tmp_path / "home"
    target = fake_home / "dev" / "android"

    assert _run_setup(tmp_path, hub_bare, cicd_bare, home=fake_home).returncode == 0

    # Push a new commit to the hub remote
    (hub_src / "NEW_FILE.md").write_text("hello\n", encoding="utf-8")
    _git(hub_src, "add", "NEW_FILE.md")
    _git(hub_src, "commit", "-m", "add new file")
    _git(hub_src, "push", str(hub_bare), "main")

    # Make cicd dirty locally
    (target / "cicd" / "local-change.txt").write_text("dirty\n", encoding="utf-8")

    res = _run_setup(tmp_path, hub_bare, cicd_bare, "--pull", home=fake_home)
    assert res.returncode == 0, res.stderr + res.stdout
    assert (target / "android-hub" / "NEW_FILE.md").exists()
    assert "uncommitted changes; skipping git pull" in res.stderr


def test_dry_run_makes_no_changes(tmp_path: Path):
    hub_bare, cicd_bare, _ = _create_mock_remotes(tmp_path)
    target = tmp_path / "custom-android"

    res = _run_setup(tmp_path, hub_bare, cicd_bare, "--dir", str(target), "--dry-run")
    assert res.returncode == 0, res.stderr + res.stdout
    assert not target.exists()
    assert "[dry-run]" in res.stdout


def test_skip_cicd_and_custom_dir(tmp_path: Path):
    hub_bare, cicd_bare, _ = _create_mock_remotes(tmp_path)
    target = tmp_path / "custom-android"

    res = _run_setup(tmp_path, hub_bare, cicd_bare, "--dir", str(target), "--skip-cicd")
    assert res.returncode == 0, res.stderr + res.stdout
    assert (target / "android-hub" / ".git").is_dir()
    assert not (target / "cicd").exists()
    skills_json = json.loads((target / ".agents" / "skills.json").read_text(encoding="utf-8"))
    paths = [entry["path"] for entry in skills_json["entries"]]
    assert paths == [".agents/skills", ".claude/skills"]


def test_help_and_invalid_option(tmp_path: Path):
    hub_bare, cicd_bare, _ = _create_mock_remotes(tmp_path)

    res_help = _run_setup(tmp_path, hub_bare, cicd_bare, "--help")
    assert res_help.returncode == 0
    assert "Usage: setup-android-workspace.zsh" in res_help.stdout
    assert "show_help" not in res_help.stdout
    assert "android-hub" in res_help.stdout

    res_bad = _run_setup(tmp_path, hub_bare, cicd_bare, "--bogus-flag")
    assert res_bad.returncode == 1
    assert "Unknown option" in res_bad.stderr
