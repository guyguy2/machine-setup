import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = [
    "backup-ai-settings.zsh",
    "backup-dev-environment.zsh",
    "google-voice-call.zsh",
    "install-homebrew-new-mac.zsh",
]


@pytest.mark.parametrize("name", SCRIPTS)
def test_help_shows_the_script_name_not_the_function_name(name: str):
    res = subprocess.run([str(REPO_ROOT / name), "--help"], capture_output=True, text=True)

    assert res.returncode == 0, res.stderr
    assert f"Usage: {name} " in res.stdout
    assert "show_help" not in res.stdout
