import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_AI_SCRIPT = REPO_ROOT / "backup-ai-settings.zsh"
RESTORE_AI_SCRIPT = REPO_ROOT / "restore-ai-settings.zsh"


def test_nested_absolute_symlinks_are_portable_and_extractable(tmp_path: Path):
    """Reproduces macOS unzip 'symlink error: Permission denied' on nested absolute symlinks."""
    old_home = tmp_path / "old_home"

    # Real target inside ~/.claude/commands/ (included in the backup)
    claude_cmd = old_home / ".claude" / "commands" / "handoff.md"
    claude_cmd.parent.mkdir(parents=True)
    claude_cmd.write_text("# Handoff command\n", encoding="utf-8")

    # Nested absolute symlink inside ~/.gemini/config/skills/handoff/SKILL.md -> ~/.claude/commands/handoff.md
    handoff_dir = old_home / ".gemini" / "config" / "skills" / "handoff"
    handoff_dir.mkdir(parents=True)
    (handoff_dir / "SKILL.md").symlink_to(claude_cmd)

    # Nested absolute symlink pointing outside the backup (e.g. ~/dev/...)
    ext_file = old_home / "dev" / "notes.md"
    ext_file.parent.mkdir(parents=True)
    ext_file.write_text("external content\n", encoding="utf-8")
    (handoff_dir / "NOTES.md").symlink_to(ext_file)

    # Broken nested absolute symlink (should be dropped cleanly)
    (handoff_dir / "BROKEN.md").symlink_to(old_home / "does-not-exist.md")

    zip_path = tmp_path / "backup.zip"
    env_old = os.environ.copy()
    env_old["HOME"] = str(old_home)
    env_old.pop("XDG_CONFIG_HOME", None)

    res_backup = subprocess.run(
        [str(BACKUP_AI_SCRIPT), "-o", str(zip_path), "--verbose"],
        env=env_old,
        capture_output=True,
        text=True,
    )
    assert res_backup.returncode == 0, res_backup.stderr + res_backup.stdout

    # Restore into a brand new home directory
    new_home = tmp_path / "new_home"
    new_home.mkdir()
    env_new = os.environ.copy()
    env_new["HOME"] = str(new_home)
    env_new.pop("XDG_CONFIG_HOME", None)

    res_restore = subprocess.run(
        [str(RESTORE_AI_SCRIPT), "--verbose", str(zip_path)],
        env=env_new,
        capture_output=True,
        text=True,
    )
    assert res_restore.returncode == 0, res_restore.stderr + res_restore.stdout

    # In-backup absolute symlink became a portable relative symlink resolving inside new_home
    restored_link = new_home / ".gemini" / "config" / "skills" / "handoff" / "SKILL.md"
    assert restored_link.is_symlink()
    assert not os.path.isabs(os.readlink(restored_link))
    assert restored_link.resolve() == (new_home / ".claude" / "commands" / "handoff.md").resolve()
    assert restored_link.read_text(encoding="utf-8") == "# Handoff command\n"

    # External absolute symlink was dereferenced so content survives on the new machine
    restored_ext = new_home / ".gemini" / "config" / "skills" / "handoff" / "NOTES.md"
    assert not restored_ext.is_symlink()
    assert restored_ext.read_text(encoding="utf-8") == "external content\n"

    # Broken symlink was dropped
    assert not (new_home / ".gemini" / "config" / "skills" / "handoff" / "BROKEN.md").exists()
