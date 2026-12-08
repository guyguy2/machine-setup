import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOOTSTRAP = REPO_ROOT / "bootstrap-mac.sh"
BASE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _remote_with_installer(tmp_path: Path) -> Path:
    """A local repo whose install-homebrew-new-mac.zsh records its arguments."""
    src = tmp_path / "remote"
    src.mkdir()
    _git(src, "init", "-b", "main")
    _git(src, "config", "user.email", "test@example.com")
    _git(src, "config", "user.name", "Test User")
    installer = src / "install-homebrew-new-mac.zsh"
    installer.write_text('#!/bin/sh\necho "installer ran: $*" > "$INSTALL_MARKER"\n', encoding="utf-8")
    installer.chmod(installer.stat().st_mode | stat.S_IXUSR)
    _git(src, "add", ".")
    _git(src, "commit", "-m", "initial")
    return src


def _run(tmp_path: Path, remote: Path, *args: str, xcode_installed: bool = True) -> tuple[subprocess.CompletedProcess[str], Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    xcode = bin_dir / "xcode-select"
    xcode.write_text(f"#!/bin/sh\nexit {0 if xcode_installed else 1}\n", encoding="utf-8")
    xcode.chmod(xcode.stat().st_mode | stat.S_IXUSR)
    marker = tmp_path / "marker"
    env = {
        "PATH": f"{bin_dir}:{BASE_PATH}:/opt/homebrew/bin:/usr/local/bin",
        "HOME": str(tmp_path / "home"),
        "MACHINE_SETUP_REPO": str(remote),
        "MACHINE_SETUP_DIR": str(tmp_path / "home/dev/automation/scripts"),
        "INSTALL_MARKER": str(marker),
    }
    res = subprocess.run([str(BOOTSTRAP), *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return res, marker


def test_clones_to_the_dest_and_runs_the_installer_with_arguments(tmp_path: Path):
    remote = _remote_with_installer(tmp_path)

    res, marker = _run(tmp_path, remote, "--dry-run")

    assert res.returncode == 0, res.stderr + res.stdout
    assert (tmp_path / "home/dev/automation/scripts/.git").is_dir()
    assert marker.read_text(encoding="utf-8").strip() == "installer ran: --dry-run"


def test_rerun_pulls_new_commits_instead_of_cloning_again(tmp_path: Path):
    remote = _remote_with_installer(tmp_path)
    res, _ = _run(tmp_path, remote)
    assert res.returncode == 0, res.stderr + res.stdout

    (remote / "new-file").write_text("x\n", encoding="utf-8")
    _git(remote, "add", ".")
    _git(remote, "commit", "-m", "second")

    res, marker = _run(tmp_path, remote)

    assert res.returncode == 0, res.stderr + res.stdout
    assert (tmp_path / "home/dev/automation/scripts/new-file").is_file()
    assert marker.exists()
