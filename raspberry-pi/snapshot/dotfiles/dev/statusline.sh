#!/usr/bin/env python3
import json
import os
import sys

# 256-color ANSI palette matching a clean, readable dark-terminal status line
RESET = "\033[0m"
GRAY = "\033[38;5;244m"
CYAN = "\033[38;5;38m"
BLUE = "\033[38;5;75m"
GREEN = "\033[38;5;77m"
YELLOW = "\033[38;5;179m"
RED = "\033[38;5;203m"
PURPLE = "\033[38;5;141m"

SEP = f" {GRAY}|{RESET} "


def _dict(val):
    return val if isinstance(val, dict) else {}


def _num(val, default=0.0):
    if isinstance(val, bool) or val is None:
        return default
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return default if num != num else num  # reject NaN


def fmt_tokens(n):
    n = int(_num(n, 0))
    if n <= 0:
        return "0"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def fmt_time(seconds):
    sec = int(_num(seconds, 0))
    if sec <= 0:
        return ""
    if sec >= 86400:
        return f"{sec // 86400}d{(sec % 86400) // 3600}h"
    if sec >= 3600:
        return f"{sec // 3600}h{(sec % 3600) // 60}m"
    if sec >= 60:
        return f"{sec // 60}m"
    return f"{sec}s"


def fmt_dir(path):
    if not isinstance(path, str) or not path:
        return ""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if home and path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def usage_color(pct):
    if pct >= 80:
        return RED
    if pct >= 60:
        return YELLOW
    return GREEN


def quota_color(pct_left):
    if pct_left < 20:
        return RED
    if pct_left < 50:
        return YELLOW
    return GREEN


def state_color(state):
    if state == "idle":
        return GREEN
    if state in ("working", "tool_use", "reviewing", "initializing"):
        return YELLOW
    if state == "error":
        return RED
    return GRAY


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        print(f"🤖 {CYAN}Antigravity{RESET}")
        return
    if not isinstance(data, dict):
        print(f"🤖 {CYAN}Antigravity{RESET}")
        return

    # 1. State & Mode
    state = data.get("agent_state")
    state = state if isinstance(state, str) and state else "idle"
    mode = data.get("cycle_mode")
    mode = mode if isinstance(mode, str) and mode else "auto"
    state_str = f"{GRAY}[{state_color(state)}{state}{GRAY}:{CYAN}{mode}{GRAY}]{RESET}"

    # 2. Model & Effort
    model_obj = _dict(data.get("model"))
    model = model_obj.get("display_name") or model_obj.get("id") or "No Model"
    if not isinstance(model, str):
        model = str(model)
    effort = model_obj.get("effort")
    model_name = f"{model} ({effort})" if isinstance(effort, str) and effort else model
    model_str = f"{state_str} 🤖 {CYAN}{model_name}{RESET}"

    # 3. Context Window & Tokens
    cw = _dict(data.get("context_window"))
    in_tok = int(_num(cw.get("total_input_tokens"), 0))
    out_tok = int(_num(cw.get("total_output_tokens"), 0))
    total_tok = in_tok + out_tok
    ctx_max = int(_num(cw.get("context_window_size"), 0))
    ctx_pct = _num(cw.get("used_percentage"), 0.0)
    tok_part = f"{fmt_tokens(total_tok)}/{fmt_tokens(ctx_max)}" if ctx_max > 0 else fmt_tokens(total_tok)
    pct_clr = usage_color(ctx_pct)
    ctx_str = f"📊 {BLUE}{tok_part}{RESET} {pct_clr}(▲ {ctx_pct:.1f}% used){RESET}"

    # 4. Quotas
    quota_obj = _dict(data.get("quota"))
    active_quotas = []
    for key, val in quota_obj.items():
        if not isinstance(val, dict) or val.get("disabled"):
            continue
        name = str(key).replace("gemini-", "")
        rem_frac = val.get("remaining_fraction")
        rem_amt = val.get("remaining_amount")
        if rem_frac is not None and not isinstance(rem_frac, bool):
            frac = _num(rem_frac, -1.0)
            if frac < 0:
                continue
            pct_left = frac * 100
            q_clr = quota_color(pct_left)
            val_str = f"{q_clr}▼ {pct_left:.1f}% left{RESET}"
        elif rem_amt is not None and not isinstance(rem_amt, bool):
            val_str = f"{GREEN}{rem_amt} left{RESET}"
        else:
            continue
        reset_str = fmt_time(val.get("reset_in_seconds"))
        reset_part = f" {GRAY}({reset_str}){RESET}" if reset_str else ""
        active_quotas.append((name, f"{val_str}{reset_part}"))

    quota_str = ""
    if active_quotas:
        if len(active_quotas) == 1:
            quota_body = active_quotas[0][1]
        else:
            quota_body = f"{GRAY}, {RESET}".join(
                f"{GRAY}{name}:{RESET} {val}" for name, val in active_quotas
            )
        quota_str = f"⏳ {PURPLE}Quota:{RESET} {quota_body}"

    # 5. Working Directory
    ws = _dict(data.get("workspace"))
    cwd = ws.get("current_dir") or data.get("cwd") or ""
    dir_display = fmt_dir(cwd)
    dir_str = f"📁 {YELLOW}{dir_display}{RESET}" if dir_display else ""

    # 6. VCS / Git
    vcs = _dict(data.get("vcs"))
    branch = vcs.get("branch")
    dirty = f"{RED}*{RESET}" if vcs.get("dirty") else ""
    git_str = f"🌿 {GREEN}{branch}{RESET}{dirty}" if isinstance(branch, str) and branch else ""

    # Assemble output
    parts = [model_str, ctx_str]
    if quota_str:
        parts.append(quota_str)
    if dir_str:
        parts.append(dir_str)
    if git_str:
        parts.append(git_str)

    print(SEP.join(parts))


if __name__ == "__main__":
    main()
