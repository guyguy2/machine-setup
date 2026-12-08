import os
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SETUP_SCRIPT = REPO_ROOT / "setup-dev-repos.zsh"
LIST_FILE = REPO_ROOT / "dev-repos.txt"

GH_STUB = """#!/bin/sh
# Stub gh: `auth status` follows GH_STUB_AUTH; `repo clone SLUG DEST` clones from $GH_STUB_REMOTES/SLUG.
if [ "$1" = "auth" ]; then
  [ "${GH_STUB_AUTH:-ok}" = "ok" ] && exit 0
  echo "not logged in" >&2
  exit 1
fi
if [ "$1" = "repo" ] && [ "$2" = "clone" ]; then
  exec git clone "$GH_STUB_REMOTES/$3" "$4"
fi
exit 1
"""

# Stub uv: records argv and lists the tools named in UV_STUB_INSTALLED.
UV_STUB = """#!/bin/sh
echo "$@" >> "$UV_STUB_LOG"
if [ "$1" = "tool" ] && [ "$2" = "list" ]; then
  for t in $UV_STUB_INSTALLED; do echo "$t v0.1.0"; echo "- $t"; done
  exit 0
fi
[ "${UV_STUB_FAIL:-}" = "1" ] && exit 1
exit 0
"""


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _stub(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _mock_remote(remotes: Path, slug: str) -> Path:
    src = remotes / slug
    src.mkdir(parents=True)
    _git(src, "init", "-b", "main")
    _git(src, "config", "user.email", "test@example.com")
    _git(src, "config", "user.name", "Test User")
    (src / "README.md").write_text("v1\n", encoding="utf-8")
    _git(src, "add", ".")
    _git(src, "commit", "-m", "initial")
    return src


def _commit(src: Path, text: str) -> None:
    (src / "README.md").write_text(text, encoding="utf-8")
    _git(src, "commit", "-am", "update")


def _setup(tmp_path: Path, entries: str = "own/lib ~/dev/tools/lib\nown/cli ~/dev/tools/cli uv-tool\n"):
    home = tmp_path / "home"
    home.mkdir()
    remotes = tmp_path / "remotes"
    remotes.mkdir()
    stubbin = tmp_path / "stubbin"
    stubbin.mkdir()
    _stub(stubbin / "gh", GH_STUB)
    _stub(stubbin / "uv", UV_STUB)
    list_file = tmp_path / "list.txt"
    list_file.write_text(entries, encoding="utf-8")
    for line in entries.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            _mock_remote(remotes, line.split()[0])
    return home, remotes, stubbin, list_file


def _run(tmp_path: Path, *args: str, path: str | None = None, **extra_env: str):
    home, remotes, stubbin, list_file = (
        tmp_path / "home",
        tmp_path / "remotes",
        tmp_path / "stubbin",
        tmp_path / "list.txt",
    )
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PATH"] = path if path is not None else f"{stubbin}:{env['PATH']}"
    env["GH_STUB_REMOTES"] = str(remotes)
    env["UV_STUB_LOG"] = str(tmp_path / "uv.log")
    env["DEV_REPOS_LIST"] = str(list_file)
    env.update(extra_env)
    return subprocess.run([str(SETUP_SCRIPT), *args], env=env, capture_output=True, text=True)


def _uv_calls(tmp_path: Path) -> list[str]:
    log = tmp_path / "uv.log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_script_is_executable():
    assert os.access(SETUP_SCRIPT, os.X_OK)


def test_clones_repos_and_installs_tool_once(tmp_path: Path):
    home, *_ = _setup(tmp_path)

    res = _run(tmp_path)
    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/lib/README.md").is_file()
    assert (home / "dev/tools/cli/README.md").is_file()
    installs = [c for c in _uv_calls(tmp_path) if c.startswith("tool install")]
    assert installs == [f"tool install --editable {home}/dev/tools/cli"]

    # Second run: clones exist, so nothing is cloned and (with the tool listed) nothing is installed
    res = _run(tmp_path, UV_STUB_INSTALLED="cli")
    assert res.returncode == 0, res.stderr + res.stdout
    assert "already cloned" in res.stdout
    assert "already installed" in res.stdout
    installs = [c for c in _uv_calls(tmp_path) if c.startswith("tool install")]
    assert len(installs) == 1


def test_plain_entry_never_touches_uv_install(tmp_path: Path):
    _setup(tmp_path, "own/lib ~/dev/tools/lib\n")

    res = _run(tmp_path)

    assert res.returncode == 0, res.stderr + res.stdout
    assert [c for c in _uv_calls(tmp_path) if c.startswith("tool install")] == []


def test_dry_run_makes_no_changes(tmp_path: Path):
    home, *_ = _setup(tmp_path)

    res = _run(tmp_path, "--dry-run")

    assert res.returncode == 0, res.stderr + res.stdout
    assert list(home.iterdir()) == []
    assert "[dry-run] gh repo clone own/lib" in res.stdout
    assert f"[dry-run] uv tool install --editable {home}/dev/tools/cli" in res.stdout
    assert [c for c in _uv_calls(tmp_path) if c.startswith("tool install")] == []


def test_skip_tools_and_missing_uv_still_clone(tmp_path: Path):
    home, *_ = _setup(tmp_path)

    res = _run(tmp_path, "--skip-tools")
    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/cli/README.md").is_file()
    assert _uv_calls(tmp_path) == []


def test_missing_uv_warns_and_succeeds(tmp_path: Path):
    home, _, stubbin, _ = _setup(tmp_path)
    (stubbin / "uv").unlink()
    # /usr/bin and /bin provide git and the coreutils but not Homebrew's or uv's install dirs
    res = _run(tmp_path, path=f"{stubbin}:/usr/bin:/bin")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "uv is not installed" in res.stderr
    assert (home / "dev/tools/cli/README.md").is_file()


def test_pull_updates_clean_clone_and_skips_dirty_one(tmp_path: Path):
    home, remotes, *_ = _setup(tmp_path)
    assert _run(tmp_path).returncode == 0
    _commit(remotes / "own/lib", "v2\n")
    _commit(remotes / "own/cli", "v2\n")
    (home / "dev/tools/cli/README.md").write_text("local edit\n", encoding="utf-8")

    res = _run(tmp_path, "--pull", UV_STUB_INSTALLED="cli")

    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/lib/README.md").read_text(encoding="utf-8") == "v2\n"
    assert (home / "dev/tools/cli/README.md").read_text(encoding="utf-8") == "local edit\n"
    assert "uncommitted changes" in res.stderr


def test_without_pull_existing_clone_is_untouched(tmp_path: Path):
    home, remotes, *_ = _setup(tmp_path, "own/lib ~/dev/tools/lib\n")
    assert _run(tmp_path).returncode == 0
    _commit(remotes / "own/lib", "v2\n")

    res = _run(tmp_path)

    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/lib/README.md").read_text(encoding="utf-8") == "v1\n"


def test_pull_skips_branch_without_upstream(tmp_path: Path):
    home, *_ = _setup(tmp_path, "own/lib ~/dev/tools/lib\n")
    assert _run(tmp_path).returncode == 0
    _git(home / "dev/tools/lib", "checkout", "-b", "local-only")

    res = _run(tmp_path, "--pull")

    assert res.returncode == 0, res.stderr + res.stdout
    assert "no upstream" in res.stderr


def test_existing_non_clone_folder_is_left_alone(tmp_path: Path):
    home, *_ = _setup(tmp_path, "own/lib ~/dev/tools/lib\nown/other ~/dev/tools/other\n")
    existing = home / "dev/tools/lib"
    existing.mkdir(parents=True)
    (existing / "mine.txt").write_text("local\n", encoding="utf-8")

    res = _run(tmp_path)

    assert res.returncode == 1
    assert "not a git repository" in res.stderr
    assert (existing / "mine.txt").read_text(encoding="utf-8") == "local\n"
    # The other entry is still processed
    assert (home / "dev/tools/other/README.md").is_file()


def test_clone_failure_exits_3_and_continues(tmp_path: Path):
    home, remotes, *_ = _setup(tmp_path, "own/lib ~/dev/tools/lib\nown/other ~/dev/tools/other\n")
    subprocess.run(["rm", "-rf", str(remotes / "own/lib")], check=True)

    res = _run(tmp_path)

    assert res.returncode == 3
    assert "Failed to clone own/lib" in res.stderr
    assert (home / "dev/tools/other/README.md").is_file()


def test_tool_install_failure_exits_4(tmp_path: Path):
    _setup(tmp_path)

    res = _run(tmp_path, UV_STUB_FAIL="1")

    assert res.returncode == 4
    assert "uv tool install failed" in res.stderr


def test_requires_gh_signed_in(tmp_path: Path):
    home, *_ = _setup(tmp_path)

    res = _run(tmp_path, GH_STUB_AUTH="no")

    assert res.returncode == 2
    assert "gh auth login" in res.stderr
    assert not (home / "dev").exists()


def test_requires_gh_installed(tmp_path: Path):
    _, _, stubbin, _ = _setup(tmp_path)
    (stubbin / "gh").unlink()

    res = _run(tmp_path, path=f"{stubbin}:/usr/bin:/bin")

    assert res.returncode == 2
    assert "gh is required" in res.stderr


def test_list_parsing_handles_comments_and_blank_lines(tmp_path: Path):
    home, *_ = _setup(
        tmp_path,
        "# header\n\nown/lib   ~/dev/tools/lib   # trailing comment\n   \n",
    )

    res = _run(tmp_path)

    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/lib/README.md").is_file()


def test_bad_list_lines_are_rejected(tmp_path: Path):
    for n, bad in enumerate(("justonefield\n", "noslash ~/dev/x\n", "own/lib ~/dev/x bogus-flag\n")):
        case = tmp_path / f"case{n}"
        case.mkdir()
        home, *_ = _setup(case, "own/lib ~/dev/tools/lib\n")
        (case / "list.txt").write_text(bad, encoding="utf-8")
        res = _run(case)
        assert res.returncode == 1, bad
        assert "list.txt:1" in res.stderr
        assert not (home / "dev").exists()


def test_list_option_and_missing_list_file(tmp_path: Path):
    home, *_ = _setup(tmp_path, "own/lib ~/dev/tools/lib\n")
    other = tmp_path / "other.txt"
    other.write_text("own/lib ~/dev/tools/elsewhere\n", encoding="utf-8")

    res = _run(tmp_path, "--list", str(other))
    assert res.returncode == 0, res.stderr + res.stdout
    assert (home / "dev/tools/elsewhere/README.md").is_file()

    res = _run(tmp_path, "--list", str(tmp_path / "nope.txt"))
    assert res.returncode == 1
    assert "List file not found" in res.stderr


def test_help_and_invalid_option(tmp_path: Path):
    _setup(tmp_path)

    res_help = _run(tmp_path, "--help")
    assert res_help.returncode == 0
    assert "Usage: setup-dev-repos.zsh" in res_help.stdout

    res_bad = _run(tmp_path, "--bogus-flag")
    assert res_bad.returncode == 1
    assert "Unknown option" in res_bad.stderr


def test_shipped_list_is_well_formed():
    entries = [
        line.split("#", 1)[0].split()
        for line in LIST_FILE.read_text(encoding="utf-8").splitlines()
        if line.split("#", 1)[0].strip()
    ]
    assert entries
    for fields in entries:
        assert 2 <= len(fields) <= 3
        assert "/" in fields[0]
        assert fields[1].startswith("~/dev/")
        assert len(fields) == 2 or fields[2] == "uv-tool"
