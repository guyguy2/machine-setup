import os
import re
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL = REPO_ROOT / "install-homebrew-new-mac.zsh"
BREWFILE = REPO_ROOT / "Brewfile"
BASE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

FIXTURE = """tap "acme/tap"
brew "alpha"
brew "acme/tap/beta"   # comment
cask "gamma"
mas "Some App", id: 12345
mas "Other App", id: 67890
"""


def _stub(path: Path, body: str) -> None:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _run(tmp_path: Path, *args: str, bundle_fails: bool = False) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run the installer with stub brew/curl and a fixture Brewfile. Returns the result and the brew log."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "brew.log"
    fixture = tmp_path / "Brewfile"
    fixture.write_text(FIXTURE, encoding="utf-8")
    _stub(bin_dir / "curl", "exit 0\n")
    fail = 'echo "Installing beta has failed!"; echo "Installing Some App has failed!"; exit 1' if bundle_fails else "exit 0"
    _stub(
        bin_dir / "brew",
        f'echo "$*" >> "{log}"\n'
        f'echo "BREW_SKIP=$HOMEBREW_BUNDLE_BREW_SKIP CASK_SKIP=$HOMEBREW_BUNDLE_CASK_SKIP MAS_SKIP=$HOMEBREW_BUNDLE_MAS_SKIP" >> "{log}"\n'
        f'case "$1" in bundle) {fail} ;; *) exit 0 ;; esac\n',
    )
    env = {"PATH": f"{bin_dir}:{BASE_PATH}", "HOME": str(tmp_path / "home"), "BREWFILE": str(fixture)}
    res = subprocess.run(
        [str(INSTALL), "--skip-homebrew", "--skip-shell-framework", *args],
        env=env,
        capture_output=True,
        text=True,
    )
    return res, log


def test_success_runs_brew_bundle_on_the_brewfile(tmp_path: Path):
    res, log = _run(tmp_path)

    assert res.returncode == 0, res.stderr + res.stdout
    assert "Installation complete" in res.stdout
    assert f"bundle install --file={tmp_path / 'Brewfile'} --no-upgrade" in log.read_text(encoding="utf-8")


def test_failed_packages_are_listed_and_exit_code_is_4(tmp_path: Path):
    res, _ = _run(tmp_path, bundle_fails=True)

    assert res.returncode == 4, res.stderr + res.stdout
    assert "2 item(s) failed" in res.stderr
    assert "  - beta" in res.stderr
    assert "  - Some App" in res.stderr
    assert "Installation complete" not in res.stdout


def test_skip_cli_tools_skips_formulae_only(tmp_path: Path):
    res, log = _run(tmp_path, "--skip-cli-tools")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "BREW_SKIP=alpha acme/tap/beta CASK_SKIP= MAS_SKIP=" in log.read_text(encoding="utf-8")


def test_skip_gui_apps_skips_casks_and_app_store_apps(tmp_path: Path):
    res, log = _run(tmp_path, "--skip-gui-apps")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "BREW_SKIP= CASK_SKIP=gamma MAS_SKIP=12345 67890" in log.read_text(encoding="utf-8")


def test_skipping_everything_does_not_call_brew_bundle(tmp_path: Path):
    res, log = _run(tmp_path, "--skip-cli-tools", "--skip-gui-apps")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "bundle" not in log.read_text(encoding="utf-8")


def test_repo_brewfile_entries_are_well_formed_and_unique():
    entry = re.compile(r'^(tap|brew|cask) "[^"\s]+"(\s+#.*)?$|^mas "[^"]+", id: \d+$')
    seen = set()
    for number, line in enumerate(BREWFILE.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        assert entry.match(line), f"Brewfile:{number}: {line}"
        assert line.split("#")[0].strip() not in seen, f"Brewfile:{number}: duplicate {line}"
        seen.add(line.split("#")[0].strip())
