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
        "homebrew-packages.txt",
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
    "dotfiles/homebrew-packages.txt",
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
