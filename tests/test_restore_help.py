import subprocess
from pathlib import Path

RESTORE = Path(__file__).resolve().parent.parent / "restore-ai-settings.zsh"


def test_help_shows_the_script_name_not_the_function_name():
    res = subprocess.run([str(RESTORE), "--help"], capture_output=True, text=True)

    assert res.returncode == 0, res.stderr
    assert "Usage: restore-ai-settings.zsh [OPTIONS] BACKUP_ZIP" in res.stdout
    assert "show_help" not in res.stdout
