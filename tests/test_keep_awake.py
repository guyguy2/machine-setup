"""Tests for keep-awake.zsh. Run: uv run --with pytest pytest tests/ -q

Every external command that matters (pmset, sudo, id, sleep) is replaced by a stub on PATH, so
these tests never touch real power settings or ask for a password.
"""

import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "keep-awake.zsh"

PMSET_STUB = """#!/bin/sh
# Stub pmset: state lives in files next to the stub.
D="$(dirname "$0")"
if [ "$1" = "-g" ] && [ "$2" = "batt" ]; then
    cat "$D/batt"
elif [ "$1" = "-g" ]; then
    echo " SleepDisabled		$(cat "$D/disabled")"
elif [ "$1" = "disablesleep" ]; then
    echo "$2" > "$D/disabled"
    echo "disablesleep $2" >> "$D/pmset.log"
fi
"""

BATT_AC = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t{pct}%; charging; 1:00 remaining present: true\n"
BATT_BAT = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t{pct}%; discharging; 3:00 remaining present: true\n"


class Env:
    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.write_stub("pmset", PMSET_STUB)
        self.write_stub("sleep", "#!/bin/sh\nexec /bin/sleep 0.1\n")
        self.set_disabled(0)
        self.set_battery(80)

    def write_stub(self, name, body):
        p = self.dir / name
        p.write_text(body)
        p.chmod(0o755)

    def as_root(self):
        self.write_stub("id", "#!/bin/sh\necho 0\n")

    def stub_sudo(self):
        self.write_stub("sudo", f'#!/bin/sh\nfor a in "$@"; do echo "$a"; done > "{self.dir}/sudo.args"\n')

    def set_disabled(self, value):
        (self.dir / "disabled").write_text(f"{value}\n")

    def disabled(self):
        return (self.dir / "disabled").read_text().strip()

    def set_battery(self, pct, on_battery=False):
        (self.dir / "batt").write_text((BATT_BAT if on_battery else BATT_AC).format(pct=pct))

    def pmset_calls(self):
        log = self.dir / "pmset.log"
        return log.read_text().split("\n")[:-1] if log.exists() else []

    def sudo_args(self):
        return (self.dir / "sudo.args").read_text().splitlines()

    def environ(self):
        env = dict(os.environ)
        env["PATH"] = f"{self.dir}:{env['PATH']}"
        return env

    def run(self, *args, cwd=None, shell_cmd=None):
        cmd = shell_cmd or ["zsh", str(SCRIPT)]
        return subprocess.run([*cmd, *args], env=self.environ(), cwd=cwd, text=True,
                              capture_output=True, timeout=20)

    def start(self, *args):
        return subprocess.Popen(["zsh", str(SCRIPT), *args], env=self.environ(), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def wait_for_call(self, call, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if call in self.pmset_calls():
                return
            time.sleep(0.05)
        raise AssertionError(f"pmset never saw {call!r}: {self.pmset_calls()}")


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def stop(proc):
    proc.send_signal(signal.SIGTERM)
    out, err = proc.communicate(timeout=10)
    return proc.returncode, out, err


# ---------------------------------------------------------------------------
# sudo re-exec
# ---------------------------------------------------------------------------

def test_sudo_reexec_keeps_all_arguments(env):
    env.stub_sudo()
    env.run("-m", "120", "--force", "-v")
    assert env.sudo_args() == ["--", str(SCRIPT), "-m", "120", "--force", "-v"]


def test_off_is_forwarded_to_sudo(env):
    env.stub_sudo()
    env.run("--off")
    assert env.sudo_args()[-1] == "--off"


def test_sudo_reexec_uses_absolute_path_when_run_by_bare_name(env):
    env.stub_sudo()
    env.run(cwd=SCRIPT.parent, shell_cmd=["zsh", "keep-awake.zsh"])
    assert env.sudo_args()[:2] == ["--", str(SCRIPT)]


# ---------------------------------------------------------------------------
# Already-on guard
# ---------------------------------------------------------------------------

def test_refuses_when_sleep_prevention_already_on(env):
    env.as_root()
    env.set_disabled(1)
    result = env.run("-m", "1")
    assert result.returncode == 1
    assert "already ON" in result.stderr
    assert env.pmset_calls() == []
    assert env.disabled() == "1"  # the refusal must not turn the other session off


def test_refusal_happens_before_sudo(env):
    env.stub_sudo()
    env.set_disabled(1)
    result = env.run()
    assert result.returncode == 1
    assert not (env.dir / "sudo.args").exists()


def test_force_takes_over_when_already_on(env):
    env.as_root()
    env.set_disabled(1)
    proc = env.start("--force")
    env.wait_for_call("disablesleep 1")
    code, _, _ = stop(proc)
    assert code == 143
    assert env.disabled() == "0"


# ---------------------------------------------------------------------------
# Battery floor
# ---------------------------------------------------------------------------

def test_refuses_to_start_below_battery_floor(env):
    env.as_root()
    env.set_battery(10, on_battery=True)
    result = env.run("-m", "1")
    assert result.returncode == 1
    assert "10%" in result.stderr
    assert env.pmset_calls() == []


def test_low_percent_on_ac_power_is_allowed(env):
    env.as_root()
    env.set_battery(10, on_battery=False)
    proc = env.start()
    env.wait_for_call("disablesleep 1")
    code, _, _ = stop(proc)
    assert code == 143
    assert env.disabled() == "0"


def test_reverts_when_battery_drops_below_floor(env):
    env.as_root()
    env.set_battery(80, on_battery=True)
    proc = env.start("--min-battery", "20")
    env.wait_for_call("disablesleep 1")
    env.set_battery(19, on_battery=True)
    out, err = proc.communicate(timeout=10)
    assert proc.returncode == 0
    assert "19%" in err
    assert env.pmset_calls() == ["disablesleep 1", "disablesleep 0"]
    assert env.disabled() == "0"


def test_min_battery_zero_disables_the_floor(env):
    env.as_root()
    env.set_battery(5, on_battery=True)
    proc = env.start("--min-battery", "0")
    env.wait_for_call("disablesleep 1")
    assert proc.poll() is None
    stop(proc)


@pytest.mark.parametrize("value", ["abc", "-5", "101", ""])
def test_invalid_min_battery_is_rejected(env, value):
    result = env.run("--min-battery", value)
    assert result.returncode == 2
    assert env.pmset_calls() == []


# ---------------------------------------------------------------------------
# Existing behaviour that must keep working
# ---------------------------------------------------------------------------

def test_signal_reverts_sleep_prevention(env):
    env.as_root()
    proc = env.start()
    env.wait_for_call("disablesleep 1")
    code, _, _ = stop(proc)
    assert code == 143
    assert env.pmset_calls()[-1] == "disablesleep 0"


def test_off_turns_prevention_off_as_root(env):
    env.as_root()
    env.set_disabled(1)
    result = env.run("--off")
    assert result.returncode == 0
    assert env.disabled() == "0"


def test_status_reports_state(env):
    env.set_disabled(1)
    assert "ON" in env.run("--status").stdout
    env.set_disabled(0)
    assert "OFF" in env.run("--status").stdout


@pytest.mark.parametrize("value", ["0", "-3", "abc", "1.5"])
def test_invalid_minutes_is_rejected(env, value):
    result = env.run("-m", value)
    assert result.returncode == 2
