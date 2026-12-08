import os
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PUSH = REPO_ROOT / "push-mac-backup.zsh"
BACKUP = REPO_ROOT / "backup-dev-environment.zsh"
RESTORE = REPO_ROOT / "restore-ai-settings.zsh"
BASE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _write(path: Path, content: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _env(tmp_path: Path, *, gitleaks: bool = True) -> dict:
    """Isolated HOME. The gitleaks stub reports a leak when a scanned file contains LEAK."""
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    home.mkdir(exist_ok=True)
    bin_dir.mkdir(exist_ok=True)
    stub = bin_dir / "gitleaks"
    if gitleaks:
        _write(stub, '#!/bin/sh\n[ "$1" = dir ] && grep -rq LEAK . && exit 1\nexit 0\n')
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    else:
        stub.unlink(missing_ok=True)
    _write(home / ".gitconfig", "[user]\n  name = T\n  email = t@example.com\n")
    return {"HOME": str(home), "PATH": f"{bin_dir}:{BASE_PATH}"}


def _clone(tmp_path: Path, *, marker: bool = True) -> tuple[Path, Path]:
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    clone = tmp_path / "home/dev/automation/mac-backup"
    clone.parent.mkdir(parents=True)
    subprocess.run(["git", "clone", "-q", str(bare), str(clone)], check=True, capture_output=True)
    _git(clone, "config", "user.email", "t@example.com")
    _git(clone, "config", "user.name", "T")
    _write(clone / (".mac-backup" if marker else "README.md"))
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "init")
    _git(clone, "push", "-q", "-u", "origin", "HEAD")
    return clone, bare


def _inputs(tmp_path: Path, extra: dict | None = None) -> tuple[Path, Path]:
    """A settings zip and a dotfiles folder holding both wanted and unwanted files."""
    settings = {
        ".claude/CLAUDE.md": "global\n",
        ".claude/settings.local.json": "{}\n",
        ".claude/plugins/installed_plugins.json": "{}\n",
        ".claude/plugins/marketplaces/m/plugin.py": "x\n",
        ".claude/plugins/synced/s/a.md": "x\n",
        ".claude/plugins/plugin-catalog-cache.json": "{}\n",
        ".claude/plugins/plugin-directory-cache-v2.json": "{}\n",
        ".claude/skills/mine/SKILL.md": "mine\n",
        ".claude/skills/mine/.gitignore": "*.md\n",
        ".claude/skills/mine/.env": "A=1\n",
        ".claude/skills/synced/s/SKILL.md": "x\n",
        ".gemini/config/plugins/firebase/plugin.json": "{}\n",
        **(extra or {}),
    }
    zip_path = tmp_path / "ai.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w") as z:
        for name, content in settings.items():
            z.writestr(name, content)
    dotfiles = tmp_path / "dotfiles"
    shutil.rmtree(dotfiles, ignore_errors=True)
    for name in (
        ".zshrc",
        ".gitconfig",
        "Brewfile.dump",
        ".gemini/settings.json",
        ".gemini/oauth_creds.json",
        ".gemini/history/chat.json",
        ".gemini/antigravity/conversation_summaries.db",
    ):
        _write(dotfiles / name)
    return zip_path, dotfiles


def _push(env: dict, zip_path: Path, dotfiles: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(PUSH), "--settings", str(zip_path), "--dotfiles", str(dotfiles)],
        env=env, capture_output=True, text=True,
    )


def _remote_files(bare: Path) -> set[str]:
    return set(_git(bare, "ls-tree", "-r", "--name-only", "main").splitlines())


EXPECTED = {
    ".mac-backup",
    "ai-settings/.claude/CLAUDE.md",
    "ai-settings/.claude/plugins/installed_plugins.json",
    "ai-settings/.claude/skills/mine/SKILL.md",
    "ai-settings/.claude/skills/mine/.gitignore",
    "dotfiles/.zshrc",
    "dotfiles/.gitconfig",
    "dotfiles/Brewfile.dump",
    "dotfiles/.gemini/settings.json",
    "plugins.txt",
}


def test_pushes_only_wanted_files_and_lists_skipped_plugins(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)

    res = _push(env, *_inputs(tmp_path))

    assert res.returncode == 0, res.stderr + res.stdout
    assert _remote_files(bare) == EXPECTED
    assert (clone / "plugins.txt").read_text() == "claude-marketplace m\ngemini-plugin firebase\n"


def test_unchanged_run_adds_no_commit_and_removed_files_are_deleted(tmp_path: Path):
    env = _env(tmp_path)
    _, bare = _clone(tmp_path)
    assert _push(env, *_inputs(tmp_path, {".claude/commands/old.md": "x\n"})).returncode == 0
    first = _git(bare, "rev-parse", "main")

    assert _push(env, *_inputs(tmp_path, {".claude/commands/old.md": "x\n"})).returncode == 0
    assert _git(bare, "rev-parse", "main") == first

    assert _push(env, *_inputs(tmp_path)).returncode == 0
    assert _remote_files(bare) == EXPECTED


def test_possible_secret_blocks_the_push_and_leaves_the_clone_alone(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)
    before = _git(bare, "rev-parse", "main")

    res = _push(env, *_inputs(tmp_path, {".claude/commands/k.md": "LEAK\n"}))

    assert res.returncode == 4
    assert "possible secret" in res.stderr
    assert _git(bare, "rev-parse", "main") == before
    assert _git(clone, "status", "--porcelain") == ""
    assert not (clone / "ai-settings").exists()


def test_without_gitleaks_commits_locally_and_does_not_push(tmp_path: Path):
    env = _env(tmp_path, gitleaks=False)
    clone, bare = _clone(tmp_path)
    before = _git(bare, "rev-parse", "main")

    res = _push(env, *_inputs(tmp_path))

    assert res.returncode == 4
    assert "brew install gitleaks" in res.stderr
    assert _git(bare, "rev-parse", "main") == before
    assert _git(clone, "rev-parse", "HEAD") != before


def test_missing_clone_is_skipped(tmp_path: Path):
    res = _push(_env(tmp_path), *_inputs(tmp_path))

    assert res.returncode == 0, res.stderr
    assert "gh repo clone guyguy2/mac-backup" in res.stderr


def test_refuses_a_repo_without_the_marker(tmp_path: Path):
    env = _env(tmp_path)
    _, bare = _clone(tmp_path, marker=False)

    res = _push(env, *_inputs(tmp_path))

    assert res.returncode == 1
    assert _remote_files(bare) == {"README.md"}


def test_dev_environment_backup_pushes_dotfiles(tmp_path: Path):
    env = _env(tmp_path)
    _, bare = _clone(tmp_path)
    _write(tmp_path / "home/.zshrc", "alias a=b\n")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for script in (BACKUP, PUSH):
        shutil.copy2(script, scripts / script.name)

    res = subprocess.run(
        [str(scripts / BACKUP.name), "--skip-settings"], env=env, capture_output=True, text=True,
    )

    assert res.returncode == 0, res.stderr + res.stdout
    assert {"dotfiles/.zshrc", "dotfiles/.gitconfig"} <= _remote_files(bare)
    assert not any(f.startswith("ai-settings/") for f in _remote_files(bare))


def test_restore_accepts_a_folder(tmp_path: Path):
    env = _env(tmp_path)
    folder = tmp_path / "ai-settings"
    _write(folder / ".claude/CLAUDE.md", "global\n")

    res = subprocess.run([str(RESTORE), str(folder)], env=env, capture_output=True, text=True)

    assert res.returncode == 0, res.stderr + res.stdout
    assert (tmp_path / "home/.claude/CLAUDE.md").read_text() == "global\n"
    assert (folder / ".claude/CLAUDE.md").exists()


def _many(n: int) -> dict:
    return {f".claude/commands/c{i}.md": "x\n" for i in range(n)}


def test_shrink_guard_refuses_a_near_empty_backup_and_leaves_the_clone_alone(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)
    assert _push(env, *_inputs(tmp_path, _many(25))).returncode == 0
    before = _git(bare, "rev-parse", "main")
    local_before = _git(clone, "rev-parse", "HEAD")

    res = _push(env, *_inputs(tmp_path))

    assert res.returncode == 5, res.stderr + res.stdout
    assert "--force-shrink" in res.stderr
    assert f"--settings {tmp_path / 'ai.zip'}" in res.stderr
    assert _git(bare, "rev-parse", "main") == before
    assert _git(clone, "rev-parse", "HEAD") == local_before
    assert _git(clone, "status", "--porcelain") == ""
    assert (clone / "ai-settings/.claude/commands/c24.md").exists()


def test_force_shrink_allows_the_smaller_backup(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)
    assert _push(env, *_inputs(tmp_path, _many(25))).returncode == 0
    zip_path, dotfiles = _inputs(tmp_path)

    res = subprocess.run(
        [str(PUSH), "--force-shrink", "--settings", str(zip_path), "--dotfiles", str(dotfiles)],
        env=env, capture_output=True, text=True,
    )

    assert res.returncode == 0, res.stderr + res.stdout
    assert _remote_files(bare) == EXPECTED
    assert not (clone / "ai-settings/.claude/commands/c0.md").exists()


def test_dotfiles_only_run_is_not_measured_against_committed_settings(tmp_path: Path):
    env = _env(tmp_path)
    _, bare = _clone(tmp_path)
    assert _push(env, *_inputs(tmp_path, _many(25))).returncode == 0
    _, dotfiles = _inputs(tmp_path)

    res = subprocess.run(
        [str(PUSH), "--dotfiles", str(dotfiles)], env=env, capture_output=True, text=True,
    )

    assert res.returncode == 0, res.stderr + res.stdout
    assert "ai-settings/.claude/commands/c24.md" in _remote_files(bare)


def test_a_backup_of_exactly_half_the_committed_files_is_allowed(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)
    assert _push(env, *_inputs(tmp_path, _many(30))).returncode == 0
    committed = len([f for f in _remote_files(bare) if f.startswith(("ai-settings/", "dotfiles/"))])
    base = len(EXPECTED) - 2  # without .mac-backup and plugins.txt: the files every backup has
    assert committed == 30 + base

    just_under = _push(env, *_inputs(tmp_path, _many(committed // 2 - base - 1)))
    assert just_under.returncode == 5, just_under.stderr + just_under.stdout
    assert _git(clone, "status", "--porcelain") == ""

    exactly_half = _push(env, *_inputs(tmp_path, _many(committed // 2 - base)))
    assert exactly_half.returncode == 0, exactly_half.stderr + exactly_half.stdout


def test_shrink_guard_help_documents_exit_code_5():
    res = subprocess.run([str(PUSH), "--help"], capture_output=True, text=True)

    assert res.returncode == 0
    assert "5 - Refused by the shrink guard" in res.stdout
    assert "--force-shrink" in res.stdout


def test_custom_automation_files_reach_the_clone_with_the_executable_bit(tmp_path: Path):
    env = _env(tmp_path)
    clone, bare = _clone(tmp_path)
    zip_path, dotfiles = _inputs(tmp_path)
    with zipfile.ZipFile(zip_path, "a") as z:
        gate = zipfile.ZipInfo(".custom-backup/bin/mac-gate")
        gate.external_attr = 0o100755 << 16
        z.writestr(gate, "#!/bin/sh\n")
        z.writestr(".custom-backup/LaunchAgents/com.rhtrade.heartbeat.plist", "<plist/>\n")

    assert _push(env, zip_path, dotfiles).returncode == 0

    assert {
        "ai-settings/.custom-backup/bin/mac-gate",
        "ai-settings/.custom-backup/LaunchAgents/com.rhtrade.heartbeat.plist",
    } <= _remote_files(bare)
    modes = _git(bare, "ls-tree", "main", "ai-settings/.custom-backup/bin/mac-gate")
    assert modes.startswith("100755")
    assert os.access(clone / "ai-settings/.custom-backup/bin/mac-gate", os.X_OK)
