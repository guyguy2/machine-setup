import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SETUP_SCRIPT = REPO_ROOT / "setup-app-launcher.zsh"
ALIAS = "alias apps='python3 ~/dev/tools/app-launcher/tui.py'"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _mock_remote(tmp_path: Path) -> Path:
    src = tmp_path / "src-app-launcher"
    src.mkdir()
    _git(src, "init", "-b", "main")
    _git(src, "config", "user.email", "test@example.com")
    _git(src, "config", "user.name", "Test User")
    (src / "tui.py").write_text("print('tui')\n", encoding="utf-8")
    _git(src, "add", ".")
    _git(src, "commit", "-m", "initial")
    return src


def _run_setup(tmp_path: Path, remote: Path, *args: str) -> subprocess.CompletedProcess[str]:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["APP_LAUNCHER_REPO"] = str(remote)
    return subprocess.run([str(SETUP_SCRIPT), *args], env=env, capture_output=True, text=True)


def test_clones_launcher_and_adds_alias_once(tmp_path: Path):
    remote = _mock_remote(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".zshrc").write_text("export X=1", encoding="utf-8")  # no trailing newline

    for _ in range(2):
        res = _run_setup(tmp_path, remote)
        assert res.returncode == 0, res.stderr + res.stdout

    assert (home / "dev/tools/app-launcher/tui.py").is_file()
    assert (home / ".zshrc").read_text(encoding="utf-8") == f"export X=1\n{ALIAS}\n"


def test_creates_zshrc_when_missing(tmp_path: Path):
    res = _run_setup(tmp_path, _mock_remote(tmp_path))

    assert res.returncode == 0, res.stderr + res.stdout
    assert (tmp_path / "home/.zshrc").read_text(encoding="utf-8") == f"{ALIAS}\n"


def test_keeps_existing_apps_alias(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".zshrc").write_text("alias apps='mine'\n", encoding="utf-8")

    res = _run_setup(tmp_path, _mock_remote(tmp_path))

    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / ".zshrc").read_text(encoding="utf-8") == "alias apps='mine'\n"


def test_dry_run_makes_no_changes(tmp_path: Path):
    res = _run_setup(tmp_path, _mock_remote(tmp_path), "--dry-run")

    assert res.returncode == 0, res.stderr + res.stdout
    assert list((tmp_path / "home").iterdir()) == []
    assert "[dry-run]" in res.stdout


def test_refuses_to_overwrite_a_folder_that_is_not_a_clone(tmp_path: Path):
    existing = tmp_path / "home/dev/tools/app-launcher"
    existing.mkdir(parents=True)
    (existing / "tui.py").write_text("local\n", encoding="utf-8")

    res = _run_setup(tmp_path, _mock_remote(tmp_path))

    assert res.returncode == 1
    assert "not a git repository" in res.stderr
    assert (existing / "tui.py").read_text(encoding="utf-8") == "local\n"


def test_clone_failure_explains_login_and_leaves_zshrc_alone(tmp_path: Path):
    res = _run_setup(tmp_path, tmp_path / "no-such-repo")

    assert res.returncode == 3
    assert "gh auth login" in res.stderr
    assert not (tmp_path / "home/.zshrc").exists()


def test_help_and_invalid_option(tmp_path: Path):
    remote = _mock_remote(tmp_path)

    res_help = _run_setup(tmp_path, remote, "--help")
    assert res_help.returncode == 0
    assert "Usage: setup-app-launcher.zsh" in res_help.stdout

    res_bad = _run_setup(tmp_path, remote, "--bogus-flag")
    assert res_bad.returncode == 1
    assert "Unknown option" in res_bad.stderr
