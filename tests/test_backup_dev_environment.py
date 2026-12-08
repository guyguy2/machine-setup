import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP = REPO_ROOT / "backup-dev-environment.zsh"


def _run_copy(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run a copy of the script so its data/ directory is private to the test."""
    script = tmp_path / BACKUP.name
    shutil.copy2(BACKUP, script)
    res = subprocess.run([str(script), *args], capture_output=True, text=True)
    return res, tmp_path / "data"


def test_nothing_to_back_up_keeps_existing_backups(tmp_path: Path):
    data = tmp_path / "data"
    data.mkdir()
    earlier = data / "ai-settings-20200101-000000.zip"
    earlier.write_text("earlier backup", encoding="utf-8")

    res, data_dir = _run_copy(tmp_path, "--skip-settings", "--skip-dotfiles", "--no-push")

    assert res.returncode == 2, res.stderr + res.stdout
    assert earlier.read_text(encoding="utf-8") == "earlier backup"
    assert data_dir.is_dir()


def test_nothing_to_back_up_removes_the_empty_data_dir_it_created(tmp_path: Path):
    res, data_dir = _run_copy(tmp_path, "--skip-settings", "--skip-dotfiles", "--no-push")

    assert res.returncode == 2, res.stderr + res.stdout
    assert not data_dir.exists()
