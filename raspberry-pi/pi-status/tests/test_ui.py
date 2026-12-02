"""Renders the real page in Chromium via Playwright."""

import re
from typing import Any

import pytest

from mail_fixture import fresh
from pi_status import collect

TABS = ["overview", "agents", "lab", "websites", "network", "system/services", "system/processes", "system/ports", "system/docker",
        "emails", "emails/action", "emails/agent-notes", "rei", "settings"]
NAV = ["Overview", "Agents", "Agent Lab", "Websites", "Network", "System", "Emails", "REI"]
NAV_GROUPS = {"Pi": NAV[:6], "Home": NAV[6:]}
SYSTEM = ["docker", "services", "processes", "ports"]
PHONE = (390, 844)
NARROW_PHONE = (360, 740)

NETWORK = {
    "connection": "Wi-Fi “testnet” (80%)", "local_ip": "10.0.0.5", "gateway": "10.0.0.1", "device": "wlan0",
    "dns": ["10.0.0.1"], "wifi": {"ssid": "testnet", "signal": 80, "rate": "100 Mbit/s", "channel": "36", "security": "WPA2"},
    "interfaces": [{"name": "wlan0", "state": "up", "mac": "aa:bb", "addresses": ["10.0.0.5/24"]}],
    "tailscale": {"dns_name": "box.tail9.ts.net", "ip": "100.9.9.9", "online": True, "peers": []},
    "sessions": [],
    "page_url": "https://box.tail9.ts.net/#overview",
    "ssh": {
        "commands": [
            {"label": "Over Tailscale (from anywhere)", "command": "ssh alice@box"},
            {"label": "Same Wi-Fi or LAN, by IP", "command": "ssh alice@10.0.0.5"},
        ],
        "shortcut": {"alias": "pi", "command": "ssh pi", "config": "Host pi\n    HostName box.tail9.ts.net\n    User alice"},
    },
}


def open_tab(page, base_url, tab):
    page.goto(f"{base_url}/#{tab}")
    page.wait_for_selector("#view h2")


@pytest.mark.parametrize("tab", TABS)
def test_tab_renders_without_errors(make_page, base_url, tab):
    page = make_page()
    open_tab(page, base_url, tab)
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == tab.split("/")[0]
    assert page.locator("#view h2").inner_text()
    page.wait_for_function("() => document.getElementById('conn').textContent.startsWith('updated')", timeout=5000)
    assert page.errors == []


def test_nav_click_switches_tabs(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    page.click("nav a[data-tab=agents]")
    page.wait_for_function("() => document.querySelector('#view h2')?.textContent.includes('Agents')")
    assert page.url.endswith("#agents")


def test_sidebar_hostname_loads_on_any_tab(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "system/ports")
    page.wait_for_function("() => document.getElementById('host').textContent !== ''")


def test_sidebar_is_on_the_left_on_desktop(make_page, base_url):
    page = make_page(1100, 900)
    open_tab(page, base_url, "overview")
    nav, view = page.locator("#nav").bounding_box(), page.locator("#view").bounding_box()
    assert nav["x"] < view["x"] and nav["y"] < 200


def test_nav_becomes_top_strip_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    open_tab(page, base_url, "overview")
    nav, view = page.locator("#nav").bounding_box(), page.locator("#view").bounding_box()
    assert nav["y"] < view["y"] and nav["width"] <= PHONE[0]


@pytest.mark.parametrize("tab", TABS)
def test_no_horizontal_page_scroll_on_phone(make_page, base_url, tab):
    page = make_page(*PHONE)
    open_tab(page, base_url, tab)
    page.wait_for_timeout(300)
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1], f"page is {widths[0]}px wide in a {widths[1]}px viewport"


def test_no_horizontal_page_scroll_on_phone_with_ssh_data(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/network", lambda r: r.fulfill(json=NETWORK))
    open_tab(page, base_url, "network")
    page.wait_for_selector(".ssh-row")
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


def test_ssh_commands_are_built_from_api_data(make_page, base_url):
    page = make_page()
    page.route("**/api/network", lambda r: r.fulfill(json=NETWORK))
    open_tab(page, base_url, "network")
    page.wait_for_selector(".ssh-row")
    text = page.locator("#view").inner_text()
    assert "ssh alice@box" in text and "ssh alice@10.0.0.5" in text and "ssh pi" in text
    assert "HostName box.tail9.ts.net" in text


def test_page_url_is_a_link_with_copy(make_page, base_url):
    page = make_page()
    page.route("**/api/network", lambda r: r.fulfill(json=NETWORK))
    open_tab(page, base_url, "network")
    link = page.locator(".page-row a")
    assert link.get_attribute("href") == "https://box.tail9.ts.net/#overview"
    page.locator(".page-row .copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "https://box.tail9.ts.net/#overview"


def test_page_url_hidden_when_not_served(make_page, base_url):
    page = make_page()
    page.route("**/api/network", lambda r: r.fulfill(json={**NETWORK, "page_url": ""}))
    open_tab(page, base_url, "network")
    page.wait_for_selector(".ssh-row")
    assert page.locator(".page-row").count() == 0


def test_pihole_url_is_a_link_with_copy(make_page, base_url):
    url = "https://box.tail9.ts.net:8445/admin/"
    data = {"installed": True, "running": True, "pihole": {"url": url, "publish": ""}, "containers": [
        {"name": "pihole", "image": "pihole/pihole", "state": "running", "status": "Up", "ports": "8081->80/tcp"}]}
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, "system/docker")
    assert page.locator(".pihole-row a").get_attribute("href") == url
    assert page.locator(".pihole-row a").get_attribute("target") == "_blank"  # opens in a new tab
    page.locator(".pihole-row .copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == url


def test_pihole_publish_command_when_not_published(make_page, base_url):
    cmd = "sudo tailscale serve --bg --https=8445 8081"
    data = {"installed": True, "running": True, "pihole": {"url": "", "publish": cmd}, "containers": [
        {"name": "pihole", "image": "pihole/pihole", "state": "running", "status": "Up", "ports": "8081->80/tcp"}]}
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, "system/docker")
    assert page.locator(".pihole-row code").inner_text() == cmd
    assert page.locator(".pihole-row a").count() == 0


def test_pihole_url_hidden_when_not_running(make_page, base_url):
    data = {"installed": True, "running": True, "pihole": {"url": "", "publish": ""}, "containers": [
        {"name": "web", "image": "nginx", "state": "running", "status": "Up", "ports": ""}]}
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, "system/docker")
    page.wait_for_selector("table")
    assert page.locator(".pihole-row").count() == 0


def test_copy_button_copies_command(make_page, base_url):
    page = make_page()
    page.route("**/api/network", lambda r: r.fulfill(json=NETWORK))
    open_tab(page, base_url, "network")
    page.wait_for_selector(".ssh-row")
    page.locator(".ssh-row .copy").first.click()
    assert page.evaluate("navigator.clipboard.readText()") == "ssh alice@box"
    assert page.locator(".ssh-row .copy").first.inner_text() == "Copied"


def test_command_lines_are_escaped_not_injected(make_page, base_url):
    evil = '<img src=x onerror="window.pwned=1"><script>window.pwned=2</script>'
    agents = [{"name": "Claude Code", "kind": "Coding agent", "instances": [
        {"pid": 1, "user": "guy", "cpu": 1.0, "rss": 2**20, "age_s": 5, "cwd": "~", "ports": [], "cmd": evil}]}]
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=agents))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .agent")
    assert page.evaluate("window.pwned") is None
    assert page.locator("#view img").count() == 0
    assert evil in page.locator("#view .agent").text_content()


def test_docker_not_installed_message(make_page, base_url):
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json={"installed": False, "containers": []}))
    open_tab(page, base_url, "system/docker")
    assert "isn't installed" in page.locator("#view").inner_text()


def test_docker_containers_table(make_page, base_url):
    data = {"installed": True, "containers": [
        {"name": "web", "image": "nginx", "state": "running", "status": "Up 2h", "ports": "80/tcp"}]}
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, "system/docker")
    page.wait_for_selector("#view table")
    assert "web" in page.locator("#view tbody").inner_text() and "nginx" in page.locator("#view tbody").inner_text()


def test_process_sort_toggle(make_page, base_url):
    procs = {"total": 3, "processes": [
        {"pid": 1, "user": "u", "cpu": 90.0, "rss": 2**20, "age_s": 1, "cmd": "cpuhog"},
        {"pid": 2, "user": "u", "cpu": 1.0, "rss": 2**30, "age_s": 1, "cmd": "memhog"}]}
    page = make_page()
    page.route("**/api/processes", lambda r: r.fulfill(json=procs))
    open_tab(page, base_url, "system/processes")
    page.wait_for_selector("#view tbody tr")
    assert "cpuhog" in page.locator("#view tbody tr").first.inner_text()
    page.click("text=Top by memory")
    page.wait_for_function("() => document.querySelector('#view tbody tr')?.textContent.includes('memhog')")


def test_api_failure_shows_unreachable(make_page, base_url):
    page = make_page()
    page.route("**/api/ports", lambda r: r.fulfill(status=500, json={"error": "boom"}))
    open_tab_ports = f"{base_url}/#system/ports"
    page.goto(open_tab_ports)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('unreachable')")
    assert "boom" in page.locator("#view").inner_text()


AUTH = {"checked_at": 0, "services": [
    {"name": "Google Cloud", "command": "gcloud", "state": "signed_in", "account": "me@x.com", "detail": "project demo"},
    {"name": "Google Workspace", "command": "gws", "state": "expired", "account": "me@x.com", "detail": "13 scopes"},
    {"name": "GitHub", "command": "gh", "state": "signed_out", "account": "", "detail": "run: gh auth login"},
    {"name": "Claude Code", "command": "claude", "state": "not_installed", "account": "", "detail": ""},
]}


def test_agents_tab_shows_sign_in_status(make_page, base_url):
    page = make_page()
    page.route("**/api/auth", lambda r: r.fulfill(json=AUTH))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .signins table")
    text = page.locator("#view").inner_text()
    for expected in ["Sign-ins", "Google Cloud", "gcloud", "Google Workspace", "gws", "gh", "me@x.com", "project demo",
                     "signed in", "expired", "signed out", "not installed"]:
        assert expected in text
    assert page.errors == []


def test_agents_tab_survives_sign_in_failure(make_page, base_url):
    page = make_page()
    page.route("**/api/auth", lambda r: r.fulfill(status=500, json={"error": "boom"}))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .agent")
    assert "Sign-in status unavailable" in page.locator("#view").inner_text()
    assert "Claude Code" in page.locator("#view").inner_text()  # the agent list still renders


def test_sign_in_table_fits_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/auth", lambda r: r.fulfill(json=AUTH))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .signins table")
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


VERSION = {"label": "v2026-10-19 16:43 · a1b2c3d", "commit": "a1b2c3d", "dirty": False, "time": 0, "stale": False,
           "started": 0, "running_label": "v2026-10-19 16:43 · a1b2c3d"}


def test_version_is_bottom_left_of_the_sidebar(make_page, base_url):
    page = make_page(1100, 900)
    page.route("**/api/version", lambda r: r.fulfill(json=VERSION))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")
    box, side = page.locator("#version").bounding_box(), page.locator(".side").bounding_box()
    assert box["x"] < 60 and box["x"] + box["width"] <= side["x"] + side["width"]
    assert box["y"] > 900 - 120, f"version is at y={box['y']}, not at the bottom of a 900px window"
    assert page.locator("#version").inner_text().startswith("v2026-10-19 16:43")


def test_version_warns_when_server_is_stale(make_page, base_url):
    page = make_page()
    page.route("**/api/version", lambda r: r.fulfill(json={**VERSION, "stale": True, "label": "v2026-10-19 17:00 · f00ba42"}))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('newer code on disk')")
    assert "restart" in page.locator("#version").inner_text()
    assert "false" not in page.locator("#version").inner_text()


def test_version_has_no_stale_warning_when_current(make_page, base_url):
    page = make_page()
    page.route("**/api/version", lambda r: r.fulfill(json=VERSION))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")
    assert "restart" not in page.locator("#version").inner_text()
    assert "false" not in page.locator("#version").inner_text()


def test_version_visible_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/version", lambda r: r.fulfill(json=VERSION))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")
    assert page.locator("#version").is_visible()
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


STATUS = {"hostname": "box", "model": "Raspberry Pi 5 Model B Rev 1.0", "os": "Debian", "kernel": "6.x", "uptime_s": 90,
          "load": [0.1, 0.2, 0.3], "cpus": 4, "cpu_percent": 5.0, "temp_c": 50.0, "mem_total": 2**33, "mem_used": 2**30,
          "disk_total": 2**37, "disk_used": 2**34, "throttled": [], "tailscale_ip": "100.64.0.1", "local_ip": "10.0.0.5",
          "gateway": "10.0.0.1", "connection": "Wi-Fi “x” (80%)", "time": 0}


def test_overview_details_include_model_and_revision(make_page, base_url):
    page = make_page()
    page.route("**/api/status", lambda r: r.fulfill(json=STATUS))
    open_tab(page, base_url, "overview")
    page.wait_for_selector("#view dl")
    details = page.locator("#view dl").inner_text()
    assert "Model" in details and "Raspberry Pi 5 Model B Rev 1.0" in details
    # still shown in the sidebar too
    assert "Raspberry Pi 5 Model B Rev 1.0" in page.locator("#model").inner_text()


def test_restart_button_restarts_then_reloads(make_page, base_url):
    state: dict[str, Any] = {"stale": True, "posts": []}

    def version(route):
        route.fulfill(json={**VERSION, "stale": state["stale"], "can_restart": True, "label": "v2026-10-19 17:00 · f00ba42"})

    def restart(route):
        state["posts"].append(route.request.headers.get("x-requested-with"))
        state["stale"] = False          # the "new server" is up and current
        route.fulfill(status=202, json={"restarting": True})

    page = make_page()
    page.route("**/api/version", version)
    page.route("**/api/restart", restart)
    open_tab(page, base_url, "overview")
    page.wait_for_selector("#version button")
    assert "restart to update" in page.locator("#version").inner_text()
    with page.expect_event("load", timeout=15000):   # the page reloads itself once the server is current
        page.click("#version button")
        assert page.locator("#version button").inner_text() == "Restarting…"
    assert state["posts"] == ["pi-status"]            # sent the anti-CSRF header


def test_no_restart_button_when_server_cannot_restart_itself(make_page, base_url):
    page = make_page()
    page.route("**/api/version", lambda r: r.fulfill(json={**VERSION, "stale": True, "can_restart": False}))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('restart')")
    assert page.locator("#version button").count() == 0
    assert "restart the server to update" in page.locator("#version").inner_text()


def test_no_restart_button_when_up_to_date(make_page, base_url):
    page = make_page()
    page.route("**/api/version", lambda r: r.fulfill(json={**VERSION, "can_restart": True}))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")
    assert page.locator("#version button").count() == 0


def count_api_requests(page):
    seen = []
    page.on("request", lambda r: seen.append(r.url.split("/api/")[1]) if "/api/" in r.url else None)
    return seen


@pytest.mark.parametrize("tab", TABS)
def test_nothing_polls_in_the_background(make_page, base_url, tab):
    page = make_page()
    page.clock.install()
    seen = count_api_requests(page)
    open_tab(page, base_url, tab)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    before = list(seen)
    page.clock.run_for(10 * 60 * 1000)   # ten minutes pass in the page's own timers
    page.wait_for_timeout(300)
    assert seen == before, f"requests made while idle: {seen[len(before):]}"


def test_each_tab_visit_fetches_once(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_tab(page, base_url, "system/ports")
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert seen.count("ports") == 1 and seen.count("version") == 1


def test_refresh_button_reloads_the_current_tab(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_tab(page, base_url, "system/ports")
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    seen.clear()
    page.click("#refresh")
    page.wait_for_function("() => document.getElementById('refresh').textContent === 'Refresh'")
    assert seen.count("ports") == 1 and seen.count("version") == 1
    assert not page.locator("#refresh").is_disabled()


def test_refresh_button_is_reachable_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    open_tab(page, base_url, "overview")
    assert page.locator("#refresh").is_visible()
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


# ---------- agent lab ----------

LAB: dict[str, Any] = {
    "found": True, "path": "~/dev/agent-lab",
    "agents": [{"id": "openclaw", "name": "OpenClaw", "running": False, "installed": True},
               {"id": "hermes", "name": "Hermes", "running": True, "installed": True},
               {"id": "gone", "name": "Gone", "running": False, "installed": False}],  # removed, but still in results.md
    "use_cases": [{"id": "UC-001", "title": "Fetch email", "file": "UC-001-fetch-email.md", "category": "email",
                   "risk": "read-only", "prompt": "Check my inbox."},
                  {"id": "UC-002", "title": "Pay bills", "file": "UC-002-pay-bills.md", "category": "finance",
                   "risk": "money", "prompt": "Find bills."}],
    "runs": [
        {"file": "2026-10-19_UC-001_hermes.md", "use_case": "UC-001", "agent": "hermes", "date": "2026-10-19 18:00",
         "outcome": "fail", "overall": 1, "score_quality": 2, "duration_min": 9, "note": "old"},
        {"file": "2026-10-20_UC-001_hermes.md", "use_case": "UC-001", "agent": "hermes", "date": "2026-10-20 09:00",
         "version": "hermes-agent 0.22.2", "model": "claude-opus-5-5", "outcome": "pass", "overall": 4, "score_quality": 4,
         "duration_min": 3, "peak_rss_mb": 800,
         "note": "## What happened\nRead the inbox `fast`.\n- [x] Fetched the real inbox\n- [ ] Changed nothing\n\n<img src=x onerror=\"window.pwned=1\">"},
    ],
    "impressions": {"hermes": "- Quick and chatty."},
}


def open_lab(page, base_url, data=LAB, hash="lab"):
    page.route("**/api/lab", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, hash)


def test_lab_copes_with_many_agents(make_page, base_url):
    data = {**LAB, "agents": LAB["agents"] + [{"id": f"x{i}", "name": f"X{i}", "running": False, "installed": False} for i in range(3)]}
    page = make_page()
    open_lab(page, base_url, data)
    assert page.locator("#view table").first.locator("thead th").count() == 7
    assert page.errors == []


def test_lab_scoreboard_shows_latest_run_per_cell(make_page, base_url):
    page = make_page()
    open_lab(page, base_url)
    rows = page.locator("#view table").first.locator("tbody tr")
    first = rows.nth(0).inner_text()
    assert "pass" in first and "4/5" in first and "2 runs" in first and "fail" not in first
    assert rows.nth(1).inner_text().count("–") == 3  # UC-002: nobody ran it yet
    assert "Hermes · running" in page.locator("#view").inner_text()
    assert page.errors == []


def test_lab_chart_averages_scores(make_page, base_url):
    page = make_page()
    open_lab(page, base_url)
    quality = page.locator(".lab-row").nth(1)
    assert quality.locator(".lab-label").inner_text() == "Quality"
    hermes = quality.locator(".lab-bar").nth(1)
    assert hermes.get_attribute("data-tip") == "Hermes · Quality: 3 / 5"  # (2 + 4) / 2
    assert hermes.locator(".lab-val").inner_text() == "3"
    assert quality.locator(".lab-bar").nth(0).locator(".lab-val").inner_text() == "–"


def test_lab_chart_hidden_until_something_is_scored(make_page, base_url):
    page = make_page()
    open_lab(page, base_url, {**LAB, "runs": [{**r, "overall": None, "score_quality": None} for r in LAB["runs"]]})
    assert page.locator(".lab-row").count() == 0
    assert "No scores yet" in page.locator("#view").inner_text()


def test_lab_run_note_opens_and_goes_back(make_page, base_url):
    page = make_page()
    open_lab(page, base_url)
    page.locator("#view table").first.locator("a.cell").first.click()
    page.wait_for_function("() => document.querySelector('#view h2')?.textContent.includes('on Hermes')")
    assert page.url.endswith("#lab/2026-10-20_UC-001_hermes.md")
    view = page.locator("#view")
    assert view.locator(".note h4").inner_text() == "What happened"
    assert view.locator(".note code").inner_text() == "fast"
    assert "☑ Fetched the real inbox" in view.inner_text() and "☐ Changed nothing" in view.inner_text()
    assert "claude-opus-5-5" in view.inner_text()
    fields = view.locator("dl").inner_text()
    assert "Quality\n4 / 5" in fields and "Peak memory (MB)\n800" in fields and "Safety" not in fields  # unscored ones hidden
    assert page.evaluate("window.pwned") is None and view.locator("img").count() == 0  # notes render as text
    page.click("text=← Back")
    page.wait_for_selector("text=Scoreboard")
    assert page.url.endswith("#lab")
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == "lab"


def test_lab_deep_link_to_unknown_note(make_page, base_url):
    page = make_page()
    open_lab(page, base_url, hash="lab/nope.md")
    assert "No run note called nope.md" in page.locator("#view").inner_text()


def test_lab_use_case_prompt_can_be_copied(make_page, base_url):
    page = make_page()
    open_lab(page, base_url)
    card = page.locator("#view .card:has(details)", has_text="UC-002 Pay bills")
    assert "money" in card.inner_text()
    card.locator("summary").click()
    card.locator(".copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "Find bills."


def test_lab_missing_shows_a_note(make_page, base_url):
    page = make_page()
    open_lab(page, base_url, {"found": False, "path": "~/dev/agent-lab"})
    assert "No agent lab at ~/dev/agent-lab" in page.locator("#view").inner_text()


@pytest.mark.parametrize("hash", ["lab", "lab/2026-10-20_UC-001_hermes.md"])
def test_lab_fits_phone(make_page, base_url, hash):
    page = make_page(*PHONE)
    open_lab(page, base_url, hash=hash)
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


def proc(pid, cwd="~", ports=(), cmd="x", age_s=900, rss=400 * 2**20):
    return {"pid": pid, "user": "guy", "cpu": 1.5, "rss": rss, "age_s": age_s, "cwd": cwd, "ports": list(ports), "cmd": cmd}


AGENTS = [
    {"name": "Claude Code", "kind": "Coding agent", "group": "coding", "instances": [
        proc(11, "~/dev/pi-status", cmd="claude --model=opus"), proc(12, "~/dev", cmd="claude --model=sonnet", age_s=60)]},
    {"name": "agy", "kind": "Coding agent · Antigravity CLI", "group": "coding", "instances": []},
    {"name": "Hermes", "kind": "Agent", "group": "agent", "unit": "hermes-gateway.service", "unit_state": "active",
     "dashboard_unit": "hermes-dashboard.service", "dashboard_state": "active",   # dashboard up, its port not open yet
     "instances": [proc(21, cmd="hermes gateway run"), proc(22, cmd="hermes dashboard --no-open")]},
    {"name": "OpenClaw", "kind": "Personal assistant", "group": "agent", "unit": "openclaw-gateway.service",
     "unit_state": "active", "instances": [proc(31, ports=["127.0.0.1:18789"], cmd="openclaw-gateway")]},
]

DASHBOARDS = [
    {"name": "Hermes", "what": "Web dashboard", "running": False, "tailnet_url": "https://box.tail9.ts.net:8443/",
     "publish": "tailscale serve --bg --https=8443 9119", "tunnel": "ssh -N -L 9119:localhost:9119 pi", "local_url": "http://localhost:9119/"},
    {"name": "OpenClaw", "what": "Control UI", "running": True, "tailnet_url": "https://box.tail9.ts.net:8444/",
     "publish": "tailscale serve --bg --https=8444 18789", "tunnel": "ssh -N -L 18789:localhost:18789 pi", "local_url": "http://localhost:18789/"},
]

SIGNED_IN = {"checked_at": 0, "services": [{**s, "state": "signed_in"} for s in AUTH["services"]]}


def open_agents(page, base_url, agents=AGENTS, dash=DASHBOARDS, auth=SIGNED_IN):
    page.route("**/api/agents", lambda r: r.fulfill(json=agents))
    page.route("**/api/dashboards", lambda r: r.fulfill(json=dash))
    page.route("**/api/auth", lambda r: r.fulfill(json=auth))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .agent")
    return {c.locator(".card-head h4").inner_text(): c for c in page.locator("#view .agent").all()}


def test_each_agent_appears_once(make_page, base_url):
    page = make_page()
    cards = open_agents(page, base_url)
    names = page.locator("#view .agent .card-head h4").all_inner_texts()
    assert names == ["Hermes", "OpenClaw", "Claude Code", "agy"]  # agents, then coding sessions; running ones first
    assert page.locator("#view h3", has_text="Coding sessions").count() == 1
    assert page.locator("#view .dashboard").count() == 0
    assert "Start it on the Pi" not in page.locator("#view").text_content()  # the Start button replaces it
    after = page.evaluate("[...document.querySelectorAll('#view .agent')].pop().compareDocumentPosition(document.querySelector('#view .signins'))")
    assert after & 4, "sign-ins come after the agent cards"
    assert page.errors == []


def test_stopped_agent_is_listed_last(make_page, base_url):
    page = make_page()
    stopped = [{**a, "unit_state": "inactive", "instances": []} if a["name"] == "Hermes" else a for a in AGENTS]
    open_agents(page, base_url, stopped)
    assert page.locator("#view .agent .card-head h4").all_inner_texts()[:2] == ["OpenClaw", "Hermes"]
    assert page.errors == []


def test_agent_status_words(make_page, base_url):
    page = make_page()
    cards = open_agents(page, base_url)
    pills = {name: c.locator(".card-head .pill").all_inner_texts() for name, c in cards.items()}
    assert pills == {"Claude Code": ["2 open"], "agy": ["none"], "OpenClaw": ["running"],
                     "Hermes": ["running"]}       # the gateway's state, whatever its dashboard does; one pill each
    # Hermes's dashboard has its own line: its unit is up but its port isn't listening yet
    dash = cards["Hermes"].locator(".dash-ctl")
    assert dash.locator(".pill").inner_text() == "starting" and dash.locator(".dash-btn").inner_text() == "Stop"
    assert cards["OpenClaw"].locator(".dash-ctl").count() == 0  # its Control UI is the gateway itself


def test_published_dashboards_link_to_their_tailnet_url(make_page, base_url):
    page = make_page()
    cards = open_agents(page, base_url)
    link = cards["OpenClaw"].locator("a[href='https://box.tail9.ts.net:8444/']")
    assert link.inner_text() == "https://box.tail9.ts.net:8444/" and link.get_attribute("target") == "_blank"
    assert "On your tailnet" in cards["OpenClaw"].inner_text() and "once it's running" not in cards["OpenClaw"].inner_text()
    assert cards["Hermes"].locator("a[href='https://box.tail9.ts.net:8443/']").count() == 1  # published, still starting
    assert page.locator("#view a[href^='https://box.tail9.ts.net']").count() == 2           # once per agent
    cards["OpenClaw"].locator(".ssh-row:has(a[href='https://box.tail9.ts.net:8444/']) .copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "https://box.tail9.ts.net:8444/"


def test_stopped_agent_keeps_its_tailnet_link(make_page, base_url):
    stopped = [{**a, "unit_state": "inactive", "instances": []} if a["name"] == "OpenClaw" else a for a in AGENTS]
    dash = [{**d, "running": False} if d["name"] == "OpenClaw" else d for d in DASHBOARDS]
    page = make_page()
    claw = open_agents(page, base_url, stopped, dash)["OpenClaw"]
    assert claw.locator(".card-head .pill").inner_text() == "stopped"
    assert claw.locator(".service-btn").inner_text() == "Start"
    assert claw.locator("a[href='https://box.tail9.ts.net:8444/']").count() == 1
    assert "On your tailnet (once it's running)" in claw.inner_text()


def test_unpublished_dashboard_shows_the_publish_command(make_page, base_url):
    dash = [{**d, "tailnet_url": ""} if d["name"] == "Hermes" else d for d in DASHBOARDS]
    page = make_page()
    cards = open_agents(page, base_url, dash=dash)
    text = cards["Hermes"].inner_text()
    assert "not published yet" in text and "tailscale serve --bg --https=8443 9119" in text


def test_agent_reference_details_are_under_more(make_page, base_url):
    page = make_page()
    claw = open_agents(page, base_url)["OpenClaw"]
    assert "ssh -N -L 18789" not in claw.inner_text()       # collapsed by default
    assert "up 15m · 1.5% CPU · 400 MB" in claw.inner_text()  # the summary line stays visible
    claw.locator("summary", has_text="More").click()
    settle(page)
    text = claw.inner_text()
    for expected in ["ssh -N -L 18789:localhost:18789 pi", "http://localhost:18789/", "openclaw-gateway.service", "127.0.0.1:18789"]:
        assert expected in text
    assert claw.locator("table").count() == 1               # the process table


def test_claude_code_has_one_row_per_session(make_page, base_url):
    page = make_page()
    claude = open_agents(page, base_url)["Claude Code"]
    rows = claude.locator(".session")
    assert rows.count() == 2
    assert "~/dev/pi-status" in rows.nth(0).inner_text() and "up 15m" in rows.nth(0).inner_text() and "400 MB" in rows.nth(0).inner_text()
    assert "claude --model=opus" not in rows.nth(0).inner_text()  # the full command is one click away
    rows.nth(0).locator("summary").click()
    settle(page)
    assert "claude --model=opus" in rows.nth(0).inner_text()


def test_sign_ins_collapse_to_one_line_when_all_signed_in(make_page, base_url):
    page = make_page()
    open_agents(page, base_url)
    box = page.locator("#view .signins details")
    assert box.get_attribute("open") is None
    assert box.locator("summary").inner_text().startswith("4 of 4 signed in · checked ")


def test_sign_ins_open_when_one_is_expired(make_page, base_url):
    page = make_page()
    open_agents(page, base_url, auth=AUTH)
    box = page.locator("#view .signins details")
    assert box.get_attribute("open") is not None
    assert box.locator("summary").inner_text().startswith("1 of 4 signed in")
    assert "expired" in box.inner_text()


def test_agents_tab_survives_dashboard_failure(make_page, base_url):
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=AGENTS))
    page.route("**/api/dashboards", lambda r: r.fulfill(status=500, json={"error": "boom"}))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .agent")
    assert "Dashboard status unavailable" in page.locator("#view").inner_text()
    assert page.locator("#view .agent").count() == 4
    assert page.locator("#view .agent", has_text="Hermes").locator(".card-head .pill").inner_text() == "running"  # the unit says so


def test_status_stays_next_to_its_button_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    cards = open_agents(page, base_url)
    for name in ("OpenClaw", "Hermes"):
        # both boxes in one call: the sidebar loading in between can shift the whole view
        middles = cards[name].evaluate("""c => [".card-head .pill", ".service-btn"].map(s => {
            const b = c.querySelector(s).getBoundingClientRect(); return b.top + b.height / 2; })""")
        assert abs(middles[0] - middles[1]) < 4, f"{name}: split across lines"


def test_agent_cards_fit_phone(make_page, base_url):
    page = make_page(*PHONE)
    open_agents(page, base_url, auth=AUTH)
    page.evaluate("document.querySelectorAll('#view details').forEach(d => d.open = true)")
    assert page.evaluate(OVERFLOWING) == []


SERVICE_AGENTS = [
    {"name": "Hermes", "kind": "Agent", "group": "agent", "unit": "hermes-gateway.service", "unit_state": "active",
     "dashboard_unit": "hermes-dashboard.service", "dashboard_state": "inactive", "instances": [
        {"pid": 7, "user": "guy", "cpu": 0.0, "rss": 2**20, "age_s": 9, "cwd": "~", "ports": [], "cmd": "hermes gateway run"}]},
    {"name": "OpenClaw", "kind": "Personal assistant", "group": "agent", "unit": "openclaw-gateway.service",
     "unit_state": "inactive", "instances": []},
    {"name": "Claude Code", "kind": "Coding agent", "group": "coding", "instances": []},
]


def test_agent_cards_offer_stop_and_start(make_page, base_url):
    posts = []

    def control(route):
        posts.append((route.request.url, route.request.headers.get("x-requested-with")))
        route.fulfill(json={"unit": "hermes-gateway.service", "state": "inactive"})
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=SERVICE_AGENTS))
    page.route("**/api/agents/*/*", control)
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .service-btn")
    cards = page.locator("#view .agent")
    assert cards.filter(has_text="Hermes").locator(".service-btn").inner_text() == "Stop"
    assert cards.filter(has_text="OpenClaw").locator(".service-btn").inner_text() == "Start"
    assert cards.filter(has_text="Claude Code").locator(".service-btn").count() == 0  # no service to control
    cards.filter(has_text="Hermes").locator(".service-btn").click()
    page.wait_for_function("() => document.getElementById('conn').textContent.startsWith('updated')")
    page.wait_for_timeout(300)
    assert posts == [(f"{base_url}/api/agents/hermes-gateway.service/stop", "pi-status")]
    assert page.errors == []


def test_hermes_dashboard_starts_on_its_own(make_page, base_url):
    posts = []

    def control(route):
        posts.append(route.request.url)
        route.fulfill(json={"unit": "hermes-dashboard.service", "state": "active"})
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=SERVICE_AGENTS))
    page.route("**/api/agents/*/*", control)
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .dash-btn")
    dash = page.locator("#view .agent", has_text="Hermes").locator(".dash-ctl")
    assert dash.locator(".pill").inner_text() == "stopped"
    btn = dash.locator(".dash-btn")
    assert btn.inner_text() == "Start" and btn.get_attribute("aria-label") == "Start Hermes dashboard"
    btn.click()
    page.wait_for_timeout(500)
    assert posts == [f"{base_url}/api/agents/hermes-dashboard.service/start"]
    assert page.errors == []


def test_failed_agent_control_shows_the_error(make_page, base_url):
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=SERVICE_AGENTS))
    page.route("**/api/agents/*/*", lambda r: r.fulfill(status=500, json={"error": "Unit not loaded."}))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .service-btn")
    page.locator("#view .agent", has_text="OpenClaw").locator(".service-btn").click()
    page.wait_for_selector("#view .alert")
    assert "Couldn't start openclaw-gateway.service: Unit not loaded." in page.locator("#view .alert").inner_text()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_dark_mode_uses_dark_scrollbars(browser, base_url, scheme):
    ctx = browser.new_context(color_scheme=scheme)
    page = ctx.new_page()
    open_tab(page, base_url, "overview")
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == scheme
    page.evaluate("localStorage.setItem('pi-status.settings', JSON.stringify({theme: 'neon'}))")
    page.reload(); page.wait_for_selector("#view h2")
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"   # a dark theme, whatever the system
    ctx.close()


def line_count(page, selector):
    """How many lines the text of the first matching element wraps onto."""
    return page.evaluate("""s => { const r = document.createRange(); r.selectNodeContents(document.querySelector(s));
                                   return new Set([...r.getClientRects()].map(b => Math.round(b.top))).size; }""", selector)


def test_process_uptime_stays_on_one_line_on_phone(make_page, base_url):
    procs = {"total": 1, "processes": [
        {"pid": 4242, "user": "guy", "cpu": 1.0, "rss": 2**30, "age_s": 109800, "cmd": "node /usr/lib/node_modules/" + "x" * 200}]}
    page = make_page(*PHONE)
    page.route("**/api/processes", lambda r: r.fulfill(json=procs))
    open_tab(page, base_url, "system/processes")
    page.wait_for_selector("#view tbody td")
    assert page.locator("#view tbody td:nth-child(4)").first.inner_text() == "1d 6h 30m"
    assert line_count(page, "#view tbody td:nth-child(4)") == 1


def test_session_date_stays_on_one_line_on_phone(make_page, base_url):
    sessions = [{"user": "guy", "tty": "sshd pts/0", "since": "2026-10-20 09:01", "origin": "fd7a:115c:a1e0::1234:5678"}]
    page = make_page(*PHONE)
    page.route("**/api/network", lambda r: r.fulfill(json={**NETWORK, "sessions": sessions}))
    open_tab(page, base_url, "network")
    since = "#view > .card:last-child tbody td:nth-child(3)"  # the sessions table is the last card
    page.wait_for_selector(since)
    assert page.locator(since).inner_text() == "2026-10-20 09:01"
    assert line_count(page, since) == 1


# ---------- tables ----------

OVERFLOWING = """() => [...document.querySelectorAll('#view *')]
  .filter(e => !e.closest('.ssh-cmd') && e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1)
  .map(e => `${e.tagName.toLowerCase()}.${e.className} ${e.scrollWidth}px in ${e.clientWidth}px`)"""

LONG_CMD = ("node /usr/lib/node_modules/openclaw/dist/index.js gateway --port 18789 --bind loopback --verbose "
            "--log-file /home/guy/.openclaw/logs/gateway.log --config /home/guy/.openclaw/openclaw.json --profile default")
PROCS = {"total": 1, "processes": [{"pid": 4242, "user": "guy", "cpu": 1.0, "rss": 2**30, "age_s": 109800, "cmd": LONG_CMD}]}


@pytest.mark.parametrize("tab", TABS)
def test_nothing_in_the_view_overflows_on_phone(make_page, base_url, tab):
    """Stricter than the page-width check: a table can't hide columns inside its own sideways-scrolling box."""
    page = make_page(*PHONE)
    open_tab(page, base_url, tab)
    page.wait_for_timeout(300)
    assert page.evaluate(OVERFLOWING) == []


@pytest.mark.parametrize("tab, api, data", [("network", "network", NETWORK), ("processes", "processes", PROCS)])
def test_nothing_overflows_on_phone_with_long_values(make_page, base_url, tab, api, data):
    page = make_page(*PHONE)
    page.route(f"**/api/{api}", lambda r: r.fulfill(json=data))
    open_tab(page, base_url, tab)
    page.wait_for_selector("#view tbody td")
    assert page.evaluate(OVERFLOWING) == []


def test_lab_does_not_overflow_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    open_lab(page, base_url)
    assert page.evaluate(OVERFLOWING) == []


def test_process_command_is_readable_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/processes", lambda r: r.fulfill(json=PROCS))
    open_tab(page, base_url, "system/processes")
    cmd = page.locator("#view td.cmd").first
    assert cmd.inner_text() == LONG_CMD
    box = cmd.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE[0]
    assert cmd.evaluate("e => e.scrollHeight <= e.clientHeight && e.scrollWidth <= e.clientWidth")  # wrapped, not clipped
    label = lambda td: td.evaluate("e => getComputedStyle(e, '::before').content")
    assert "Command" in label(cmd)                                     # each cell says what it is
    assert label(page.locator("#view tbody td").first) in ("none", "normal")  # the first one is the row's title


def test_cell_labels_use_the_header_text(make_page, base_url):
    page = make_page(*PHONE)
    open_lab(page, base_url)
    cells = page.locator("#view table").first.locator("tbody tr").first.locator("td")
    assert [cells.nth(i).get_attribute("data-label") for i in range(4)] == ["Use case", "OpenClaw", "Hermes", "Gone"]


def test_long_command_wraps_to_two_lines_on_desktop(make_page, base_url):
    page = make_page(1100, 900)
    page.route("**/api/processes", lambda r: r.fulfill(json=PROCS))
    open_tab(page, base_url, "system/processes")
    cmd = page.locator("#view td.cmd").first
    lines = cmd.evaluate("""e => { const s = getComputedStyle(e);
        return Math.round((e.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom)) / parseFloat(s.lineHeight)); }""")
    assert lines == 2
    assert cmd.get_attribute("title") == LONG_CMD  # the rest is on hover


def test_columns_with_no_values_are_hidden(make_page, base_url):
    rows = [{"port": 22, "address": "0.0.0.0", "exposure": "all interfaces", "process": "", "pid": None},
            {"port": 53, "address": "127.0.0.1", "exposure": "local only", "process": "", "pid": None}]
    page = make_page()
    page.route("**/api/ports", lambda r: r.fulfill(json=rows))
    open_tab(page, base_url, "system/ports")
    assert page.locator("#view thead").inner_text().split("\n")[-1].strip().lower() != "process"
    assert "–" not in page.locator("#view tbody").inner_text()


def test_columns_with_some_values_are_kept(make_page, base_url):
    rows = [{"port": 22, "address": "0.0.0.0", "exposure": "all interfaces", "process": "", "pid": None},
            {"port": 7788, "address": "127.0.0.1", "exposure": "local only", "process": "example-core", "pid": 9}]
    page = make_page()
    page.route("**/api/ports", lambda r: r.fulfill(json=rows))
    open_tab(page, base_url, "system/ports")
    assert "PROCESS" in page.locator("#view thead").inner_text().upper()
    assert "example-core (9)" in page.locator("#view tbody").inner_text()


def test_lab_scoreboard_keeps_agents_without_runs(make_page, base_url):
    page = make_page()
    open_lab(page, base_url)
    head = page.locator("#view table").first.locator("thead").inner_text().upper()
    assert "OPENCLAW" in head and "GONE" in head  # none has a run yet; the "–" cells are the point


# ---------- navigation ----------

def test_nav_lists_every_tab(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    assert page.locator("nav a").evaluate_all("as => as.map(a => a.firstChild.textContent)") == NAV + ["Settings"]   # without the Emails badge


def test_every_nav_link_is_on_screen_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    open_tab(page, base_url, "overview")
    for link in page.locator("nav a").all():
        box = link.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE[0], f"{link.inner_text()} is off-screen"


def status():
    """Just what the sidebar reads from /api/status on a System tab."""
    return {"hostname": "box", "model": "Raspberry Pi 5"}


def subtab(page):
    return page.locator("#view .subtabs a[aria-current=page]").inner_text()


@pytest.mark.parametrize("sub", SYSTEM)
def test_system_sub_tabs_mark_system_and_themselves(make_page, base_url, sub):
    page = make_page()
    page.route("**/api/status", lambda r: r.fulfill(json=status()))
    open_tab(page, base_url, f"system/{sub}")
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == "system"
    assert subtab(page) == sub.capitalize()
    assert page.locator("#view h2").inner_text() == "System"


def test_system_opens_on_docker(make_page, base_url):
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json={"installed": True, "running": False, "containers": []}))
    seen = count_api_requests(page)
    open_tab(page, base_url, "system")
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert subtab(page) == "Docker" and "isn't running" in page.locator("#view").inner_text()
    assert seen.count("docker") == 1


def test_sub_tab_links_switch_views(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "system/services")
    page.click("#view .subtabs a:text('Processes')")
    page.wait_for_selector("#view .seg button:text('Top by CPU')")
    assert page.url.endswith("#system/processes") and subtab(page) == "Processes"


@pytest.mark.parametrize("old", SYSTEM)
def test_old_hashes_redirect_to_system(make_page, base_url, old):
    page = make_page()
    seen = count_api_requests(page)
    page.goto(f"{base_url}/#{old}")
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert page.url.endswith(f"#system/{old}")
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == "system"
    assert seen.count(old) == 1   # the redirect doesn't load the view twice


def test_docker_sub_tab_always_listed(make_page, base_url):
    page = make_page()
    page.route("**/api/status", lambda r: r.fulfill(json=status()))
    open_tab(page, base_url, "system/services")
    assert page.locator("#view .subtabs a").all_inner_texts() == ["Docker", "Services", "Processes", "Ports"]


def test_docker_not_running_message(make_page, base_url):
    page = make_page()
    page.route("**/api/docker", lambda r: r.fulfill(json={"installed": True, "running": False, "containers": []}))
    open_tab(page, base_url, "system/docker")
    assert "isn't running" in page.locator("#view").inner_text()


# ---------- overview: needs attention and the agent strip ----------

NO_SERVICES = {"user": [], "system": []}
FAILED_UNIT = {"unit": "backup.service", "active": "failed", "sub": "failed", "description": "Nightly backup"}


def backup_side(side="user", state="ok", problems=(), **kw):
    label = {"user": "Your data", "system": "System (root)"}[side]
    return {"side": side, "label": label, "timer": "on", "state": state, "problems": list(problems),
            "last_ok_age_s": 3 * 3600, "last_run": {"ok": True, "exit": 0, "age_s": 3 * 3600},
            "bytes_total": 3 * 2**30, "bytes_added": 12 * 2**20, "check_ok": True, "check_age_s": 2 * 86400,
            "repo_bytes": 2 * 2**30, "chromium_age_s": None, "chromium": None, **kw}


BACKUP_OK = {"sides": [backup_side("user"), backup_side("system")], "setup": "README", "stale_after_s": 129600}


def health_api(*red):
    """/api/health with three checks; `red` maps a check name to its detail."""
    red = dict(red)
    names = ["Tailscale connected", "No failed systemd units", "Disk under 90%"]
    checks = [{"name": n, "ok": n not in red, "detail": red.get(n, "")} for n in names]
    return {"checks": checks, "red": len(red)}


HEALTH_OK = health_api()


def open_overview(page, base_url, status=STATUS, agents=SERVICE_AGENTS, auth=SIGNED_IN, services=NO_SERVICES,
                  version=VERSION, dash=DASHBOARDS, mail=None, backup=BACKUP_OK, health=HEALTH_OK):
    page.route("**/api/emails", lambda r: r.fulfill(json=mail or mail_api()))
    if health is not None:  # None: the test routes /api/health itself
        page.route("**/api/health", lambda r: r.fulfill(json=health))
    if backup is not None:  # None: the test routes /api/backup itself
        page.route("**/api/backup", lambda r: r.fulfill(json=backup))
    page.route("**/api/status", lambda r: r.fulfill(json=status))
    page.route("**/api/agents", lambda r: r.fulfill(json=agents))
    page.route("**/api/auth", lambda r: r.fulfill(json=auth))
    page.route("**/api/services", lambda r: r.fulfill(json=services))
    page.route("**/api/dashboards", lambda r: r.fulfill(json=dash))
    page.route("**/api/version", lambda r: r.fulfill(json=version))
    open_tab(page, base_url, "overview")
    page.wait_for_selector("#view .strip:not(.checks)")  # the health checks are folded (hidden) while green
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")


def attention(page):
    return page.locator("#view .attention li").all_inner_texts()


def test_overview_has_no_attention_list_when_all_is_well(make_page, base_url):
    page = make_page()
    open_overview(page, base_url)
    assert attention(page) == [] and not page.locator("#view .attention").is_visible()
    assert page.errors == []


@pytest.mark.parametrize("change, expected", [
    ({"status": {**STATUS, "throttled": ["under-voltage now"]}}, "Power/thermal: under-voltage now"),
    ({"auth": AUTH}, "Google Workspace sign-in expired"),
    ({"services": {"user": [FAILED_UNIT], "system": []}}, "backup.service failed"),
    ({"services": {"user": [{**FAILED_UNIT, "unit": "rei.service"}], "system": []}}, "rei.service failed"),
    ({"version": {**VERSION, "stale": True}}, "Newer pi-status code on disk"),
    ({"agents": [{**SERVICE_AGENTS[1], "unit_state": "failed"}]}, "OpenClaw failed"),
])
def test_overview_attention_lists_what_needs_you(make_page, base_url, change, expected):
    page = make_page()
    open_overview(page, base_url, **change)
    page.wait_for_selector("#view .attention li")
    assert any(expected in line for line in attention(page)), attention(page)


@pytest.mark.parametrize("mail, expected", [
    ({"stale": True, "age_s": 7200}, "Email sorter: hasn't checked Gmail for 2h 0m"),
    ({"sync": {"ok": False, "error": "AUTH EXPIRED: run gws-login"}}, "Email sorter: last run failed: AUTH EXPIRED"),
])
def test_overview_attention_lists_a_broken_email_sorter(make_page, base_url, mail, expected):
    page = make_page()
    open_overview(page, base_url, mail=mail_api(**mail))
    page.wait_for_selector("#view .attention li")
    assert any(line.startswith(expected) for line in attention(page)), attention(page)
    assert page.locator("#view .attention a[href='#emails']").count() == 1


@pytest.mark.parametrize("side, expected", [
    (backup_side("user", "bad", ["last good backup 40 h ago"]), "Backup (your data): last good backup 40 h ago"),
    (backup_side("system", "warn", ["timer off"]), "Backup (system (root)): timer off"),
    (backup_side("user", "not set up", ["not set up"], last_ok_age_s=None), "Backup (your data): not set up"),
])
def test_overview_attention_lists_backup_problems(make_page, base_url, side, expected):
    page = make_page()
    other = backup_side("system" if side["side"] == "user" else "user")
    open_overview(page, base_url, backup={**BACKUP_OK, "sides": [side, other]})
    page.wait_for_selector("#view .attention li")
    assert any(expected in line for line in attention(page)), attention(page)
    assert page.errors == []


def test_overview_backup_strip_shows_age_size_and_state(make_page, base_url):
    page = make_page()
    open_overview(page, base_url)
    rows = page.locator("#view .backup .strip-row").all_inner_texts()
    assert len(rows) == 2, rows
    assert "Your data" in rows[0] and "last good 3h 0m ago" in rows[0] and "3.0 GB" in rows[0] and "ok" in rows[0]
    assert "System (root)" in rows[1]
    assert page.errors == []


def test_overview_survives_backup_endpoint_failing(make_page, base_url):
    page = make_page()
    page.route("**/api/backup", lambda r: r.fulfill(status=500, body="boom"))
    open_overview(page, base_url, backup=None)
    assert "Backup status unavailable." in page.locator("#view").inner_text()


def test_overview_health_folds_to_one_line_while_all_green(make_page, base_url):
    page = make_page()
    open_overview(page, base_url)
    card = page.locator("#view .health")
    assert "All 3 green" in card.locator("summary").inner_text()
    assert card.locator("details").get_attribute("open") is None
    assert not card.locator(".checks").is_visible()
    assert attention(page) == []
    assert page.errors == []


def test_overview_health_opens_and_lists_red_checks_in_attention(make_page, base_url):
    page = make_page()
    open_overview(page, base_url, health=health_api(("Tailscale connected", "not Running/online"),
                                                       ("No failed systemd units", "see: systemctl --failed")))
    card = page.locator("#view .health")
    assert "2 of 3 red" in card.locator("summary").inner_text()
    assert card.locator("details").get_attribute("open") is not None
    rows = card.locator(".strip-row").all_inner_texts()
    assert len(rows) == 3 and "not Running/online" in rows[0] and "red" in rows[0] and "ok" in rows[2]
    lines = attention(page)
    assert "Tailscale connected: not Running/online" in lines, lines
    assert not any("failed systemd units" in line for line in lines)  # failed units are listed by name instead
    assert page.errors == []


@pytest.mark.parametrize("respond, expected", [
    (lambda r: r.fulfill(status=500, body="boom"), "Health check unavailable."),
    (lambda r: r.fulfill(json={"error": "pi-up not found (/x/pi-up)"}), "Health check: pi-up not found (/x/pi-up)"),
])
def test_overview_survives_health_failing(make_page, base_url, respond, expected):
    page = make_page()
    page.route("**/api/health", respond)
    open_overview(page, base_url, health=None)
    assert expected in page.locator("#view").inner_text()


def test_overview_attention_ignores_emails_not_set_up(make_page, base_url):
    page = make_page()
    open_overview(page, base_url, mail=NOT_CONNECTED)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    page.wait_for_timeout(200)
    assert attention(page) == []


def test_attention_lists_each_problem_once(make_page, base_url):
    """A failed agent unit is also a failed user service; it's listed once, as the agent."""
    page = make_page()
    agent_unit = {**FAILED_UNIT, "unit": "openclaw-gateway.service"}
    open_overview(page, base_url, agents=[{**SERVICE_AGENTS[1], "unit_state": "failed"}],
                  services={"user": [agent_unit], "system": []}, auth=AUTH)
    lines = attention(page)
    assert sum("openclaw" in line.lower() for line in lines) == 1, lines
    assert "GitHub sign-in signed out" not in lines and any(line.startswith("GitHub") for line in lines)
    assert not any("Claude Code" in line for line in lines)   # "not installed" isn't a problem


def test_attention_links_to_where_it_is_fixed(make_page, base_url):
    page = make_page()
    open_overview(page, base_url, auth=AUTH, services={"user": [FAILED_UNIT], "system": []})
    assert page.locator("#view .attention a[href='#agents']").count() >= 1
    assert page.locator("#view .attention a[href='#system/services']").count() == 1


def test_overview_strip_shows_each_agent_with_its_status(make_page, base_url):
    page = make_page()
    open_overview(page, base_url, agents=AGENTS)
    agents, coding = page.locator("#view .agents-strip"), page.locator("#view .coding-strip")
    assert agents.locator(".strip-row").all_inner_texts() == ["Hermes\nrunning\nStop", "OpenClaw\nrunning\nStop"]
    assert coding.locator(".strip-row").all_inner_texts() == ["Claude Code\n2 open", "agy\nnone"]
    assert coding.locator("button").count() == 0                      # nothing to start or stop
    assert page.locator("#view h3", has_text="Coding sessions").count() == 1
    assert page.locator("#view .strip a[href='#agents']").count() == 4   # each name opens the Agents tab


def test_overview_strip_start_posts_to_the_unit(make_page, base_url):
    posts = []

    def control(route):
        posts.append(route.request.url)
        route.fulfill(json={"unit": "openclaw-gateway.service", "state": "active"})
    page = make_page()
    page.route("**/api/agents/*/*", control)
    open_overview(page, base_url)
    page.locator("#view .strip-row", has_text="OpenClaw").locator(".service-btn").click()
    page.wait_for_timeout(500)
    assert posts == [f"{base_url}/api/agents/openclaw-gateway.service/start"]


def test_overview_survives_agent_and_sign_in_failures(make_page, base_url):
    page = make_page()
    for api in ["agents", "auth", "services", "dashboards"]:
        page.route(f"**/api/{api}", lambda r: r.fulfill(status=500, json={"error": "boom"}))
    page.route("**/api/status", lambda r: r.fulfill(json=STATUS))
    open_tab(page, base_url, "overview")
    page.wait_for_selector("#view .grid")
    assert "Agent status unavailable" in page.locator("#view").inner_text()
    assert "Raspberry Pi 5 Model B Rev 1.0" in page.locator("#view dl").inner_text()


def test_overview_visit_fetches_each_api_once(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_overview(page, base_url)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    for api in ["status", "agents", "auth", "services", "dashboards", "version"]:
        assert seen.count(api) == 1, (api, seen)


# ---------- polish: labels, headings, touch targets, times, phone header ----------

def test_copy_buttons_say_what_they_copy(make_page, base_url):
    page = make_page()
    open_agents(page, base_url)
    page.evaluate("document.querySelectorAll('#view details').forEach(d => d.open = true)")
    labels = page.locator("#view button.copy:not(.service-btn)").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
    assert labels and all(labels), labels
    assert len(set(labels)) == len(labels), "two Copy buttons read the same"
    assert "Copy OpenClaw tailnet address" in labels and "Copy OpenClaw SSH tunnel command" in labels


def test_network_copy_buttons_say_what_they_copy(make_page, base_url):
    page = make_page()
    page.route("**/api/network", lambda r: r.fulfill(json=NETWORK))
    open_tab(page, base_url, "network")
    page.wait_for_selector(".ssh-row")
    labels = page.locator("#view button.copy").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
    assert all(labels) and len(set(labels)) == len(labels), labels
    assert "Copy SSH command: Over Tailscale (from anywhere)" in labels


def test_start_and_stop_buttons_name_their_agent(make_page, base_url):
    page = make_page()
    page.route("**/api/agents", lambda r: r.fulfill(json=SERVICE_AGENTS))
    open_tab(page, base_url, "agents")
    page.wait_for_selector("#view .service-btn")
    labels = page.locator("#view .service-btn").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
    assert sorted(labels) == ["Start OpenClaw", "Stop Hermes"]


def test_card_titles_are_headings(make_page, base_url):
    page = make_page()
    open_agents(page, base_url)
    assert page.locator("#view .agent h4").all_inner_texts().count("OpenClaw") == 1
    assert page.locator("#view .agent .card-head strong").count() == 0


def test_buttons_are_bigger_on_touch_screens(browser, base_url):
    ctx = browser.new_context(viewport={"width": PHONE[0], "height": PHONE[1]}, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    try:
        page.route("**/api/agents", lambda r: r.fulfill(json=SERVICE_AGENTS))
        open_tab(page, base_url, "agents")
        page.wait_for_selector("#view .service-btn")
        assert page.evaluate("matchMedia('(pointer: coarse)').matches")
        for sel in ["#refresh", "#view .service-btn"]:
            assert page.locator(sel).first.bounding_box()["height"] >= 36, sel
    finally:
        ctx.close()


def test_buttons_stay_compact_with_a_mouse(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    assert page.locator("#refresh").bounding_box()["height"] < 36


def test_sign_in_check_time_has_the_clock_time_on_hover(make_page, base_url):
    page = make_page()
    open_agents(page, base_url, auth={**SIGNED_IN, "checked_at": 1_800_000_000})
    title = page.locator("#view .signins summary").get_attribute("title")
    assert title and title.startswith("checked at ")


def test_version_shares_the_status_line_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/version", lambda r: r.fulfill(json=VERSION))
    open_tab(page, base_url, "overview")
    page.wait_for_function("() => document.getElementById('version').textContent.includes('a1b2c3d')")
    app, conn, version, nav = (page.locator(s).bounding_box() for s in ["#app", "#conn", "#version", "#nav"])
    mid = lambda box: box["y"] + box["height"] / 2
    # two header lines: the version shares the status line, or the status line sits beside the title
    assert abs(version["y"] - conn["y"]) < 12 or abs(mid(conn) - mid(app)) < 12, (app, conn, version)
    assert version["y"] < nav["y"]
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


# ---------- websites ----------

SITE = {"name": "Sample site", "what": "A family dashboard", "units": ["dreambase.service", "dreambase-proxy.service"],
        "folder": "~/dev/websites/dreambase", "unit_state": "active", "running": True,
        "url": "https://box.tail9.ts.net:8091/", "redirects": ["http://10.0.0.5:8090/", "http://box.local:8090/"]}


def test_websites_link_the_https_address_with_copy(make_page, base_url):
    page = make_page()
    page.route("**/api/websites", lambda r: r.fulfill(json=[SITE]))
    open_tab(page, base_url, "websites")
    link = page.locator(".website a.ssh-cmd")
    assert link.get_attribute("href") == "https://box.tail9.ts.net:8091/"
    assert link.get_attribute("target") == "_blank"
    assert page.locator(".website .pill").inner_text() == "running"
    text = page.locator(".website").inner_text()
    assert "http://10.0.0.5:8090/" in text and "dreambase-proxy.service" in text
    page.locator(".website .copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "https://box.tail9.ts.net:8091/"


def test_website_without_tailnet_name_says_why(make_page, base_url):
    page = make_page()
    page.route("**/api/websites", lambda r: r.fulfill(json=[{**SITE, "url": ""}]))
    open_tab(page, base_url, "websites")
    assert page.locator(".website a.ssh-cmd").count() == 0
    assert "No HTTPS address" in page.locator(".website").inner_text()


@pytest.mark.parametrize("unit_state, running, word", [("active", False, "starting"), ("failed", False, "failed"),
                                                       ("inactive", False, "stopped")])
def test_website_status(make_page, base_url, unit_state, running, word):
    page = make_page()
    page.route("**/api/websites", lambda r: r.fulfill(json=[{**SITE, "unit_state": unit_state, "running": running}]))
    open_tab(page, base_url, "websites")
    assert page.locator(".website .pill").inner_text() == word


TAILNET_SITE = {**SITE, "name": "REI dashboard", "units": ["rei.service", "rei-proxy.service"], "folder": "~/dev/rei",
                "url": "https://box.tail9.ts.net:8446/", "redirects": [], "tailnet_only": True}


def test_tailnet_only_website_is_marked_and_has_no_redirects(make_page, base_url):
    page = make_page()
    page.route("**/api/websites", lambda r: r.fulfill(json=[{**SITE, "tailnet_only": False}, TAILNET_SITE]))
    open_tab(page, base_url, "websites")
    home, tailnet = page.locator(".website").nth(0), page.locator(".website").nth(1)
    assert tailnet.locator(".tailnet-only").inner_text() == "tailnet only"
    assert tailnet.locator(".ssh-label").inner_text() == "Tailnet only"
    assert tailnet.locator("a.ssh-cmd").get_attribute("href") == "https://box.tail9.ts.net:8446/"
    assert "redirect" not in tailnet.inner_text()
    assert "0" not in tailnet.inner_text().splitlines()                     # an empty list renders nothing, not "0"
    assert home.locator(".tailnet-only").count() == 0                       # the home-network site is unchanged
    assert home.locator(".ssh-label").inner_text() == "Wi-Fi and tailnet" and "http://10.0.0.5:8090/" in home.inner_text()
    assert page.errors == []


def test_websites_fit_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/websites", lambda r: r.fulfill(json=[SITE, TAILNET_SITE]))
    open_tab(page, base_url, "websites")
    page.wait_for_selector(".website")
    assert page.evaluate(OVERFLOWING) == []
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1]


# ---------- nav groups, the Home tabs (Emails and REI) ----------

QUEUES = ["Inbox", "Action", "Respond", "Review", "Drafts", "Waiting", "Later", "Delete", "Agent Notes"]
GROUPS_JS = """[...document.querySelectorAll('nav .nav-group')].map(g =>
  [g.querySelector('.nav-label').firstChild.textContent, [...g.querySelectorAll('a')].map(a => a.firstChild.textContent)])"""


def settled(page):
    """Wait for the sidebar's hostname and version: the phone header changes height when they arrive."""
    page.wait_for_function("() => document.getElementById('host').textContent !== ''"
                           " && document.getElementById('version').textContent !== ''")


def no_page_scroll(page):
    widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1], f"page is {widths[0]}px wide in a {widths[1]}px viewport"


def test_nav_is_grouped_into_pi_and_home(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    assert dict(page.evaluate(GROUPS_JS)) == NAV_GROUPS
    labels = page.locator("nav .nav-label")
    assert labels.all_inner_texts() == ["PI", "HOME"]   # small uppercase headings
    pi, home = (page.locator("nav .nav-group").nth(i).bounding_box() for i in (0, 1))
    assert pi["y"] + pi["height"] <= home["y"] and abs(pi["x"] - home["x"]) < 1   # stacked in the sidebar


def test_nav_groups_fold(make_page, base_url):
    page = make_page()
    page.route("**/api/emails", lambda r: r.fulfill(json=mail_api(needs_you=0)))   # no badge
    open_tab(page, base_url, "overview")
    visible = lambda: [a.inner_text().split("\n")[0] for a in page.locator("#nav a").all() if a.is_visible()]
    pi, home = page.locator("nav button.nav-label").all()
    assert pi.get_attribute("aria-expanded") == "true" and visible() == NAV
    pi.click()   # folded: all its tabs hide, the open one too
    settle(page)
    assert pi.get_attribute("aria-expanded") == "false" and visible() == ["Emails", "REI"]
    home.click()
    settle(page)
    assert visible() == []
    page.reload()   # remembered across loads
    page.wait_for_selector("#view h2")
    assert visible() == []
    pi.click(); home.click()
    settle(page)
    assert visible() == NAV


def test_folded_group_shows_the_badge_on_its_label(make_page, base_url):
    page = make_page()
    page.route("**/api/emails", lambda r: r.fulfill(json=mail_api()))
    open_tab(page, base_url, "emails")
    page.wait_for_selector("nav a[data-tab=emails] .nav-badge")
    home = page.locator("nav button.nav-label").nth(1)
    assert not home.locator(".nav-badge").is_visible()   # only while folded
    home.click()
    settle(page)
    assert not page.locator("nav a[data-tab=emails]").is_visible()
    assert home.locator(".nav-badge").inner_text() == "3" and home.inner_text().startswith("HOME")
    home.click()
    assert not home.locator(".nav-badge").is_visible()


def test_no_folding_on_phone(make_page, base_url):
    page = make_page(*PHONE)
    page.goto(base_url)
    page.evaluate("localStorage.setItem('pi-status.folded', JSON.stringify(['Pi', 'Home']))")
    open_tab(page, base_url, "overview")
    page.reload(); page.wait_for_selector("#view h2")
    assert all(a.is_visible() for a in page.locator("nav a").all())


# ---------- settings: themes ----------

THEME_IDS = ["system", "light", "dark", "neon", "terminal"]
ROOT_JS = "[document.documentElement.dataset.theme, document.documentElement.dataset.mode, getComputedStyle(document.body).backgroundColor]"


def test_settings_lists_the_themes_with_classic_chosen(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    assert page.locator("#view h2").inner_text() == "Settings"
    assert page.locator(".theme-opt input").evaluate_all("is => is.map(i => i.value)") == THEME_IDS
    assert page.locator(".theme-opt input:checked").get_attribute("value") == "system"
    assert page.locator(".side a[aria-current=page]").get_attribute("data-tab") == "settings"
    assert "no live data" not in page.locator("#conn").inner_text()
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_classic_follows_the_system(browser, base_url, scheme):
    ctx = browser.new_context(color_scheme=scheme)
    page = ctx.new_page()
    open_tab(page, base_url, "overview")
    theme, mode, _ = page.evaluate(ROOT_JS)
    assert (theme, mode) == ("system", scheme)
    ctx.close()


def test_choosing_a_theme_applies_and_is_remembered(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    page.click(".theme-opt[data-theme-id=neon]")
    theme, mode, bg = page.evaluate(ROOT_JS)
    assert (theme, mode) == ("neon", "dark") and bg != "rgb(245, 245, 247)"
    neon_bg = bg
    page.reload(); page.wait_for_selector("#view h2")
    assert page.evaluate(ROOT_JS) == ["neon", "dark", neon_bg]
    assert page.locator(".theme-opt input:checked").get_attribute("value") == "neon"
    page.goto(f"{base_url}/#overview"); page.wait_for_selector("#view h2")   # every tab, not just Settings
    assert page.evaluate(ROOT_JS)[0] == "neon"
    page.goto(f"{base_url}/#settings"); page.wait_for_selector("#view h2")
    page.click(".theme-opt[data-theme-id=light]")
    assert page.evaluate(ROOT_JS) == ["light", "light", "rgb(245, 245, 247)"]


def test_theme_previews_draw_each_theme(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    bgs = page.locator(".theme-preview").evaluate_all("ps => ps.map(p => getComputedStyle(p).backgroundColor)")
    assert len(set(bgs[1:])) == 4   # light, dark, neon and terminal each look different


def test_unknown_or_blocked_theme_falls_back_to_classic(make_page, base_url):
    page = make_page()
    page.goto(base_url)
    page.evaluate("localStorage.setItem('pi-status.settings', JSON.stringify({theme: 'nope'}))")
    page.reload(); page.wait_for_selector("#view h2")
    assert page.evaluate(ROOT_JS)[0] == "system"


@pytest.mark.parametrize("theme", ["neon", "terminal"])
@pytest.mark.parametrize("tab", ["overview", "emails", "settings"])
def test_themed_tabs_render_without_errors(make_page, base_url, theme, tab):
    page = make_page(*PHONE)
    set_prefs(page, base_url, {"theme": theme}, tab=tab)
    page.wait_for_timeout(200)
    assert page.evaluate(ROOT_JS)[0] == theme and page.errors == []
    no_page_scroll(page)


def set_prefs(page, base_url, prefs, tab="overview"):
    """Store Settings in the browser, then load the page fresh so the <head> script reads them."""
    page.goto(base_url)
    page.evaluate("p => localStorage.setItem('pi-status.settings', JSON.stringify(p))", prefs)
    page.goto(f"{base_url}/#{tab}")
    page.reload()
    page.wait_for_selector("#view h2")


def stored(page):
    return page.evaluate("JSON.parse(localStorage.getItem('pi-status.settings') || '{}')")


def test_bad_stored_settings_are_ignored(make_page, base_url):
    page = make_page()
    page.goto(base_url)
    page.evaluate("localStorage.setItem('pi-status.settings', '[1, 2')")
    page.reload(); page.wait_for_selector("#view h2")
    assert page.evaluate("Object.assign({}, document.documentElement.dataset)") == {
        "theme": "system", "mode": "light", "text": "default", "density": "comfortable", "motion": "full"}
    assert page.errors == []


def test_text_size_density_and_motion(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    root_px = "parseFloat(getComputedStyle(document.documentElement).fontSize)"
    assert page.evaluate(root_px) == 16
    page.click("[data-pref=text] button[data-value=large]")
    assert page.evaluate(root_px) == 18 and stored(page)["text"] == "large"
    assert page.locator("[data-pref=text] button[aria-pressed=true]").inner_text() == "Large"
    pad = "parseFloat(getComputedStyle(document.querySelector('#view .card')).paddingTop)"
    roomy = page.evaluate(pad)
    page.click("[data-pref=density] button[data-value=compact]")
    assert page.evaluate(pad) < roomy
    page.click("[data-pref=motion] button[data-value=reduce]")
    assert page.evaluate("getComputedStyle(document.querySelector('nav a')).transitionDuration") in ("0s", "")
    page.reload(); page.wait_for_selector("#view h2")   # remembered
    assert page.evaluate("[document.documentElement.dataset.text, document.documentElement.dataset.density]") == ["large", "compact"]


def test_start_page(make_page, base_url):
    page = make_page()
    set_prefs(page, base_url, {"start": "emails"}, tab="settings")
    assert page.locator("select[aria-label='Start page']").input_value() == "emails"
    page.goto(base_url + "/")
    page.wait_for_selector("#view h2")
    assert page.url.endswith("#emails") and page.locator("#view h2").first.inner_text().startswith("Emails")
    page.goto(f"{base_url}/#agents"); page.wait_for_selector("#view h2")   # a #tab still wins
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == "agents"


def test_reset_all_settings(make_page, base_url):
    page = make_page()
    set_prefs(page, base_url, {"theme": "neon", "text": "large", "shortcuts": False}, tab="settings")
    page.locator("#nav button.nav-label").first.click()
    page.once("dialog", lambda d: d.accept())
    page.click("#reset-all")
    assert page.evaluate("document.documentElement.dataset.theme") == "system"
    assert stored(page) == {} and page.evaluate("localStorage.getItem('pi-status.folded')") in (None, "[]")
    assert page.locator("#nav .nav-group.folded").count() == 0
    assert page.locator(".theme-opt input:checked").get_attribute("value") == "system"


# ---------- settings: keyboard shortcuts ----------

def press(page, *keys):
    for k in keys:
        page.keyboard.press(k)


def test_shortcut_goes_to_a_tab(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    press(page, "g", "e")
    page.wait_for_url("**/#emails")
    press(page, "g", "Comma")
    page.wait_for_url("**/#settings")
    press(page, "[")
    page.wait_for_url("**/#rei")
    press(page, "]")
    page.wait_for_url("**/#settings")
    press(page, "]")
    page.wait_for_url("**/#overview")   # wraps around


def test_shortcut_help_lists_what_is_on(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    press(page, "Shift+Slash")
    help = page.locator("#keys-help")
    text = help.inner_text()
    assert help.is_visible() and "Emails" in text and "Gmail" in text and "Next theme" in text
    press(page, "Escape")
    assert not help.is_visible()


def test_shortcuts_dont_fire_while_typing(make_page, base_url):
    page = make_page()
    page.route("**/api/emails", lambda r: r.fulfill(json=mail_api()))
    open_tab(page, base_url, "emails")
    press(page, "Slash")   # focuses the search box
    assert page.evaluate("document.activeElement.classList.contains('mail-search')")
    page.keyboard.type("ge")
    page.wait_for_timeout(200)
    assert page.url.endswith("#emails") and page.locator(".mail-search").input_value() == "ge"


def test_shortcuts_can_be_turned_off(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    page.click("#keys-on")
    assert stored(page)["shortcuts"] is False and page.locator("#keys-card.keys-off").count() == 1
    page.click("#view h2")   # out of the checkbox
    press(page, "g", "o")
    page.wait_for_timeout(200)
    assert page.url.endswith("#settings")


def test_one_shortcut_off_and_new_keys(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    page.check("input[aria-label='Agents on']")
    page.uncheck("input[aria-label='Agents on']")
    assert stored(page)["keysOff"] == ["go-agents"]
    box = page.locator("input[aria-label='Keys for Network']")
    box.fill("x  y")
    box.press("Enter")
    assert box.input_value() == "x y" and stored(page)["keymap"] == {"go-network": "x y"}
    page.click("#view h2")
    press(page, "g", "a")
    page.wait_for_timeout(200)
    assert page.url.endswith("#settings")   # turned off
    press(page, "x", "y")
    page.wait_for_url("**/#network")


@pytest.mark.parametrize("keys, error", [("g e", "Already used by “Emails” (g e)"), ("g", "Already used by “Overview” (g o)"),
                                         ("abcd", "Use 1–3 single keys"), ("a b c d", "Use 1–3 single keys")])
def test_bad_keys_are_refused(make_page, base_url, keys, error):
    page = make_page()
    open_tab(page, base_url, "settings")
    box = page.locator("input[aria-label='Keys for Refresh']")
    box.fill(keys)
    box.press("Enter")
    assert box.get_attribute("aria-invalid") == "true"
    assert page.locator("#keys-card .key-err").filter(has_text=error).count() == 1
    assert "keymap" not in stored(page)


def test_website_shortcuts(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "settings")
    page.evaluate("() => { window.opened = []; window.open = u => { window.opened.push(u); return null; }; }")
    page.click("#view h2")
    press(page, "o", "r")
    host = page.evaluate("location.hostname")
    assert page.evaluate("window.opened") == [f"https://{host}:8446/"]
    page.click("#add-site")
    row = page.locator("#keys-card .keys-sites tbody tr").last
    row.locator("input[aria-label='Website name']").fill("Example")
    row.locator("input[aria-label='Website address']").fill("https://example.com/")
    keys = row.locator(".key-input")
    keys.fill("o e"); keys.press("Enter")
    site = stored(page)["sites"][-1]
    assert site == {"name": "Example", "url": "https://example.com/", "keys": "o e", "on": True}
    page.click("#view h2")
    press(page, "o", "e")
    assert page.evaluate("window.opened")[-1] == "https://example.com/"
    row.locator("button", has_text="Remove").click()
    assert all(x["name"] != "Example" for x in stored(page)["sites"])


@pytest.mark.parametrize("size", [PHONE, NARROW_PHONE])
def test_nav_groups_on_phone(make_page, base_url, size):
    page = make_page(*size)
    open_tab(page, base_url, "overview")
    assert dict(page.evaluate(GROUPS_JS)) == NAV_GROUPS
    settled(page)
    view = page.locator("#view").bounding_box()
    groups = [page.locator("nav .nav-group").nth(i) for i in (0, 1)]
    pi, home = (g.bounding_box() for g in groups)
    assert pi["y"] + pi["height"] <= home["y"] + 1 and home["y"] + home["height"] <= view["y"]   # Home on its own row
    for g in groups:
        label = g.locator(".nav-label").bounding_box()
        assert label["width"] > 0 and label["y"] >= g.bounding_box()["y"]
        for link in g.locator("a").all():   # every link on screen, beside its group's label
            box = link.bounding_box()
            assert box["x"] >= label["x"] + label["width"] - 1 and box["x"] + box["width"] <= size[0], link.inner_text()
            assert link.evaluate("e => e.scrollWidth <= e.clientWidth"), f"{link.inner_text()} is cut off"
    no_page_scroll(page)


@pytest.mark.parametrize("tab", TABS)
def test_no_page_scroll_on_a_narrow_phone(make_page, base_url, tab):
    page = make_page(*NARROW_PHONE)
    open_tab(page, base_url, tab)
    page.wait_for_timeout(300)
    no_page_scroll(page)


# ---------- emails: the mail sorter's suggestions (FAKE data from tests/fixtures/mail-state.json) ----------

def mail_api(**change):
    """What /api/emails returns for the fake fixture, freshly sorted; `change` replaces top-level keys."""
    return {**fresh(), "connected": True, "stale": False, "age_s": 240, "every_s": 3600, "needs_you": 3, **change}


NOT_CONNECTED = {"connected": False, "setup": "systemctl --user enable --now mail-sync.timer"}


def open_emails(page, base_url, hash="emails", data=None):
    page.route("**/api/emails", lambda r: r.fulfill(json=data if data is not None else mail_api()))
    open_tab(page, base_url, hash)
    page.wait_for_selector("#view .mail-pane")


def selected_queue(page):
    return page.locator("#view .queues a[aria-current=page]")


def queue_row(page, queue):
    return page.locator(f"#view .queues a[data-queue={queue}]")


def cards(page):
    return page.locator("#view .mail-pane .thread")


def test_emails_not_connected_shows_the_placeholder_and_setup_command(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, data=NOT_CONNECTED)
    search = page.locator("#view input.mail-search")
    assert search.get_attribute("placeholder") == "Search emails…" and search.is_disabled()
    view = page.locator("#view").inner_text()
    assert "Email data: not connected yet" in view and "All inboxes" in view
    assert page.locator("#view h3.label").inner_text().lower() == "queues"
    links = page.locator("#view .queues a")
    assert [t.split("\n")[0] for t in links.all_inner_texts()] == QUEUES
    assert [a.get_attribute("href") for a in links.all()] == [
        "#emails/" + q.lower().replace(" ", "-") for q in QUEUES]
    assert set(page.locator("#view .count").all_inner_texts()) == {"—"}
    assert page.locator("#view .count").count() == len(QUEUES) + 1   # each queue and All inboxes
    assert selected_queue(page).inner_text().startswith("Inbox")     # the default
    pane = page.locator("#view .mail-pane")
    assert "aren't connected yet" in pane.inner_text()
    pane.locator(".copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "systemctl --user enable --now mail-sync.timer"
    assert page.locator("nav .nav-badge").count() == 0
    assert page.locator("#conn").inner_text().startswith("updated")
    assert page.errors == []


def test_emails_unreadable_state_file_shows_the_error(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, data={**NOT_CONNECTED, "error": "state.json is not valid JSON (Expecting value)"})
    assert "not valid JSON" in page.locator("#view .mail-pane").inner_text()
    assert "not valid JSON" in page.locator("#view .mail-warn").inner_text()
    assert page.errors == []


def test_emails_queue_counts_and_dots(make_page, base_url):
    page = make_page()
    open_emails(page, base_url)
    fresh_line = page.locator("#view .page-head .mail-fresh")                   # grey, beside the "Emails" title
    assert re.fullmatch(r"Gmail checked 4m ago · next ~\d{1,2}:\d\d( [AP]M)? · Sync now", fresh_line.inner_text()), fresh_line.inner_text()
    assert fresh_line.get_attribute("title").startswith("Last Gmail check: ")
    assert page.locator("#view .mail-warn").count() == 0
    inbox = queue_row(page, "inbox")
    assert inbox.locator(".count.inbox").inner_text() == "1" and inbox.locator(".q-dot").count() == 0   # highlighted pill
    dot = lambda q: queue_row(page, q).locator(".q-dot").evaluate("e => getComputedStyle(e).backgroundColor")
    color = lambda var: page.evaluate(f"""(() => {{ const e = document.createElement('i'); e.style.color = 'var({var})';
        document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; }})()""")
    assert dot("action") == color("--bad") and dot("respond") == color("--orange")
    assert dot("review") == color("--accent") and dot("drafts") == color("--teal")
    assert dot("waiting") == color("--warn")          # 1 overdue
    assert dot("agent-notes") == color("--warn")
    assert queue_row(page, "delete").locator(".q-dot").count() == 0
    assert queue_row(page, "delete").locator(".count").inner_text() == "2"
    assert page.locator("#view .mail-all .count").inner_text() == "11"
    # how many you've confirmed, quietly next to the count
    assert queue_row(page, "action").locator(".q-confirmed").inner_text() == "1✓"
    assert queue_row(page, "respond").locator(".q-confirmed").count() == 0   # confirmed 0


def test_emails_empty_queue_has_no_badge_and_waiting_is_grey_when_nothing_is_overdue(make_page, base_url):
    page = make_page()
    data = mail_api()
    for q in data["queues"]:
        if q["id"] == "respond":
            q["count"] = 0
        if q["id"] == "waiting":
            q["overdue"] = 0
    open_emails(page, base_url, data=data)
    assert queue_row(page, "respond").locator(".q-badge, .count").count() == 0
    assert queue_row(page, "respond").inner_text() == "Respond"   # no "—", no 0
    waiting = queue_row(page, "waiting").locator(".q-dot")
    assert waiting.evaluate("e => getComputedStyle(e).backgroundColor") == page.locator("#view .mail-fresh").evaluate(
        "e => getComputedStyle(e).color")   # --muted


def test_emails_thread_card(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/action", data=mail_api(actions_enabled=False))
    assert page.locator("#view .mail-pane h3").inner_text() == "Action"
    assert "Something to do" in page.locator("#view .mail-head").inner_text()
    assert page.locator("#view .mail-only").inner_text() == "Suggestions only — nothing is changed in Gmail yet."
    assert cards(page).count() == 2
    card = cards(page).first
    assert card.locator(".from").inner_text() == "Example School"
    assert card.locator(".from").get_attribute("title") == "office@school.example"
    assert card.locator(".subject").inner_text() == "Field trip form due Friday"
    assert "sign and return" in card.locator(".snippet").inner_text()
    assert card.locator(".thread-top .count").inner_text() == "2"          # two messages
    assert "unread" in card.get_attribute("class") and card.locator(".unread-dot").count() == 1
    assert card.locator(".when").inner_text().endswith("m ago")
    suggest = card.locator(".suggest").inner_text()
    assert suggest.startswith("Suggested: Action — Has a form and a deadline (Friday).")
    assert card.locator(".suggest .tag").all_inner_texts() == ["Claude", "86%"]
    assert card.locator(".todo").inner_text() == "To do: Sign field trip form"
    assert card.locator(".history").inner_text() == "opened 12 of 14, replied 3"
    # the suggestion first, then its alternatives, then the rest; all disabled while actions are off
    buttons = card.locator(".choice")
    assert [b.get_attribute("data-choice") for b in buttons.all()] == ["action", "review", "respond", "delete", "nar", "later"]
    # the recommendation is outlined and says so; nothing is solid until you choose
    assert "suggested" in buttons.first.get_attribute("class") and buttons.first.locator(".hint").inner_text() == "suggested"
    assert card.locator(".choice.suggested").count() == 1 and card.locator(".choice.primary").count() == 0
    assert all(b.is_disabled() for b in buttons.all())
    link = card.locator("a.gmail")
    assert link.inner_text() == "Open in Gmail" and link.get_attribute("href") == "https://mail.google.com/mail/u/0/#all/000000000000a001"
    assert link.get_attribute("target") == "_blank" and link.get_attribute("rel") == "noopener"
    assert cards(page).nth(1).locator(".suggest .tag").first.inner_text() == "rule"
    assert page.errors == []


def test_emails_buttons_enabled_when_actions_are(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/action")
    assert page.locator("#view .mail-only").count() == 0
    assert page.locator("#view .mail-help").inner_text() == \
        "Action/Respond: label, stays in inbox · Review: label + archive · Delete: mark, then Trash all · No action: read, stays in inbox, off this page · Later: left as is, unread · ✎ Draft a reply: Claude writes, you edit, Save puts it in Gmail Drafts (never sent)"
    assert all(not b.is_disabled() for b in cards(page).first.locator("button").all())


def test_emails_new_sender_and_unsuggested_thread(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/delete")
    assert cards(page).first.locator(".history").inner_text() == "new sender"
    page.click("#view .queues a[data-queue=inbox]")
    page.wait_for_function("() => document.querySelector('#view .mail-pane h3')?.textContent === 'Inbox'")
    card = cards(page).first
    assert card.locator(".suggest").count() == 0 and card.locator(".choice.primary, .choice.suggested").count() == 0
    assert card.locator(".choice").all_inner_texts() == ["Action", "Respond", "Review", "Delete", "No action", "Later"]


def test_emails_waiting_days_amber_when_overdue(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/waiting")
    first, second = (cards(page).nth(i).locator(".waiting") for i in (0, 1))
    assert first.inner_text() == "waiting 10 days · overdue" and "overdue" in first.get_attribute("class")
    assert second.inner_text() == "waiting 3 days" and "overdue" not in second.get_attribute("class")
    assert first.evaluate("e => getComputedStyle(e).color") != second.evaluate("e => getComputedStyle(e).color")


def test_emails_agent_notes_lists_notes_by_level(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/agent-notes")
    notes = page.locator("#view .note-card")
    assert [n.get_attribute("data-level") for n in notes.all()] == ["info", "question", "warn"]
    assert notes.first.locator("h4").inner_text() == "Learned from past mail"
    assert notes.nth(2).locator(".pill").inner_text() == "warning"
    assert cards(page).count() == 0
    colors = {n.evaluate("e => getComputedStyle(e).borderLeftColor") for n in notes.all()}
    assert len(colors) == 3


def test_emails_all_inboxes_lists_every_thread_with_its_queue(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/all")
    assert page.locator("#view .mail-all").get_attribute("aria-current") == "page"
    assert cards(page).count() == 11
    assert cards(page).first.locator(".pill").inner_text() == "Action"


def test_emails_search_filters_across_queues(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_emails(page, base_url, "emails/action")
    seen.clear()
    search = page.locator("#view input.mail-search")
    search.fill("PLUMB")                                    # sender name, any case
    assert cards(page).count() == 1 and cards(page).locator(".pill").inner_text() == "Waiting"
    assert page.locator("#view .mail-pane h3").inner_text() == "Search: “PLUMB”"
    search.fill("water.example")                            # address
    assert cards(page).locator(".from").inner_text() == "City Water Utility"
    search.fill("winter soup")                              # snippet
    assert cards(page).locator(".subject").inner_text().startswith("This week")
    search.fill("nothing like this")
    assert cards(page).count() == 0 and "No emails match" in page.locator("#view .mail-pane").inner_text()
    assert search.evaluate("e => e === document.activeElement")   # typing never loses focus
    page.click("#view .queues a[data-queue=action]")        # the open queue: back to its cards
    assert search.input_value() == "" and cards(page).count() == 2
    assert seen == []


@pytest.mark.parametrize("queue, title", [("action", "Action"), ("agent-notes", "Agent Notes"), ("delete", "Delete")])
def test_emails_deep_link_highlights_the_queue(make_page, base_url, queue, title):
    page = make_page()
    open_tab(page, base_url, f"emails/{queue}")
    page.wait_for_selector("#view .mail-pane h3")
    assert selected_queue(page).count() == 1 and selected_queue(page).get_attribute("data-queue") == queue
    assert page.locator("#view .mail-pane h3").inner_text() == title
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == "emails"


def test_emails_old_spam_link_redirects_to_delete(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/spam")
    assert page.url.endswith("#emails/delete") and selected_queue(page).get_attribute("data-queue") == "delete"


def test_emails_unknown_queue_falls_back_to_inbox(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/nope")
    assert selected_queue(page).get_attribute("data-queue") == "inbox"


def test_emails_queue_click_switches_without_fetching(make_page, base_url):
    page = make_page()
    open_emails(page, base_url)
    page.wait_for_function("() => document.getElementById('version').textContent !== ''")
    seen = count_api_requests(page)
    page.click("#view .queues a[data-queue=review]")
    page.wait_for_function("() => document.querySelector('#view .mail-pane h3')?.textContent === 'Review'")
    assert page.url.endswith("#emails/review") and selected_queue(page).get_attribute("data-queue") == "review"
    assert cards(page).count() == 2
    assert seen == []


@pytest.mark.parametrize("change, kind, text", [
    ({"stale": True, "age_s": 3 * 3600}, "warn", "hasn't checked Gmail for 3h 0m"),
    ({"sync": {"ok": False, "error": "AUTH EXPIRED: run gws-login", "last_success": None}}, "bad",
     "last run failed: AUTH EXPIRED: run gws-login"),
])
def test_emails_warns_when_the_sorter_is_broken(make_page, base_url, change, kind, text):
    page = make_page()
    open_emails(page, base_url, data=mail_api(**change))
    warn = page.locator("#view .mail-warn")
    assert warn.inner_text() == text and kind in warn.get_attribute("class")


def test_emails_badge_and_title_on_another_tab(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    page.route("**/api/emails", lambda r: r.fulfill(json=mail_api()))
    page.route("**/api/status", lambda r: r.fulfill(json=STATUS))
    open_tab(page, base_url, "system/ports")
    page.wait_for_selector("nav a[data-tab=emails] .nav-badge")
    assert page.locator("nav a[data-tab=emails] .nav-badge").inner_text() == "3"
    page.wait_for_function("() => document.title === '(3) Home Base · box'")
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert seen.count("emails") == 1
    seen.clear()
    page.click("#refresh")
    page.wait_for_function("() => document.getElementById('refresh').textContent === 'Refresh'")
    assert seen.count("emails") == 1 and seen.count("ports") == 1


def test_emails_tab_fetches_once_and_badge_follows_it(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_emails(page, base_url, data=mail_api(needs_you=0))
    page.wait_for_function("() => document.getElementById('version').textContent !== ''")
    assert seen.count("emails") == 1
    assert page.locator("nav .nav-badge").count() == 0 and not page.title().startswith("(")
    seen.clear()
    page.click("#refresh")
    page.wait_for_function("() => document.getElementById('refresh').textContent === 'Refresh'")
    assert seen.count("emails") == 1


def test_emails_cards_fit_phone(make_page, base_url):
    page = make_page(*NARROW_PHONE)
    data = mail_api()
    data["threads"][0]["subject"] = "A-very-long-subject-without-any-spaces-" * 4
    data["threads"][0]["from_addr"] = "someone.with.a.very.long.address@a-long-domain-name.example"
    open_emails(page, base_url, "emails/all", data=data)
    settled(page)
    for card in cards(page).all():
        box = card.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= NARROW_PHONE[0]
    assert page.evaluate(OVERFLOWING) == []
    no_page_scroll(page)


def test_emails_queues_are_a_column_on_desktop(make_page, base_url):
    page = make_page(1100, 900)
    open_emails(page, base_url)
    settled(page)
    side, pane = (page.locator(s).bounding_box() for s in ["#view .mail-side", "#view .mail-pane"])
    assert side["x"] + side["width"] <= pane["x"] and abs(side["y"] - pane["y"]) < 2
    first, second = (page.locator("#view .queues a").nth(i).bounding_box() for i in (0, 1))
    assert second["y"] > first["y"] and abs(second["x"] - first["x"]) < 1   # one queue per line


@pytest.mark.parametrize("size", [PHONE, NARROW_PHONE])
def test_emails_queues_are_chips_above_the_pane_on_phone(make_page, base_url, size):
    page = make_page(*size)
    open_emails(page, base_url, "emails/drafts")
    settled(page)
    side, pane = (page.locator(s).bounding_box() for s in ["#view .mail-side", "#view .mail-pane"])
    assert side["y"] + side["height"] <= pane["y"]
    first, second = (page.locator("#view .queues a").nth(i).bounding_box() for i in (0, 1))
    assert abs(second["y"] - first["y"]) < 1 and second["x"] > first["x"]   # side by side, wrapping
    for chip in page.locator("#view .queues a").all():
        box = chip.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= size[0], chip.inner_text()
    assert page.evaluate(OVERFLOWING) == []
    no_page_scroll(page)


REI: dict[str, Any] = {"units": ["rei.service", "rei-proxy.service"], "unit_state": "active", "published": True,
       "health": {"reachable": True, "ok": True, "version": "v2026-01-01-12:00-abc1234", "errors": 0},
       "vault_sync": {"state": "on", "last_sync": None, "last_failed": False},
       "url": "https://box.tail9.ts.net:8446/", "publish": "sudo tailscale serve --bg --https=8446 http://127.0.0.1:8421",
       "start": "systemctl --user start rei.service", "folder": "~/dev/rei"}


def open_rei(page, base_url, **change):
    page.route("**/api/rei", lambda r: r.fulfill(json={**REI, **change}))
    open_tab(page, base_url, "rei")
    page.wait_for_selector("#view .card.rei")
    return page.locator("#view .card.rei")


def rei_facts(card):
    return dict(zip(card.locator("dt").all_inner_texts(), card.locator("dd").all_inner_texts()))


def test_rei_running_links_out_with_version_and_sync(make_page, base_url):
    page = make_page()
    card = open_rei(page, base_url, vault_sync={"state": "on", "last_sync": int(page.evaluate("Date.now() / 1000")) - 7200,
                                                "last_failed": False})
    assert card.locator("h4").inner_text() == "REI Dashboard"
    assert card.locator(".card-head .pill").inner_text() == "running"
    facts = rei_facts(card)
    assert facts["Version"] == "v2026-01-01-12:00-abc1234"
    assert facts["Vault sync"] == "on · last synced 2h 0m ago"
    assert facts["Next filing due"] == "—" and facts["Open alerts"] == "—" and "Health check" not in facts
    assert "come later" in card.locator(".later").inner_text()
    link = card.locator("a.rei-open")
    assert link.inner_text() == "Open REI" and link.get_attribute("href") == "https://box.tail9.ts.net:8446/"
    assert link.get_attribute("target") == "_blank" and link.get_attribute("rel") == "noopener"
    assert "systemctl" not in card.inner_text() and "tailscale serve" not in card.inner_text()
    assert page.locator("#conn").inner_text().startswith("updated")
    assert page.errors == []


def test_rei_address_is_a_link_with_copy(make_page, base_url):
    page = make_page()
    card = open_rei(page, base_url)
    row = card.locator(".ssh-row").first
    link = row.locator("a.ssh-cmd")
    assert link.inner_text() == "https://box.tail9.ts.net:8446/"
    assert link.get_attribute("href") == "https://box.tail9.ts.net:8446/"
    assert link.get_attribute("target") == "_blank" and link.get_attribute("rel") == "noopener"
    assert row.locator(".copy").get_attribute("aria-label") == "Copy REI Dashboard address"
    row.locator(".copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "https://box.tail9.ts.net:8446/"


@pytest.mark.parametrize("unit_state, reachable, word, hint", [
    ("active", False, "starting", False), ("failed", False, "failed", True), ("inactive", False, "stopped", True),
    ("activating", False, "starting", False)])
def test_rei_status_words_and_start_hint(make_page, base_url, unit_state, reachable, word, hint):
    page = make_page()
    card = open_rei(page, base_url, unit_state=unit_state,
                    health={"reachable": reachable, "ok": False, "version": "", "errors": 0})
    assert card.locator(".card-head .pill").inner_text() == word
    assert card.locator("a.rei-open").count() == 0 and card.locator("button.rei-open").is_disabled()
    assert ("systemctl --user start rei.service" in card.inner_text()) == hint
    if hint:
        row = card.locator(".ssh-row", has_text="systemctl")
        row.locator(".copy").click()
        assert page.evaluate("navigator.clipboard.readText()") == "systemctl --user start rei.service"
    assert rei_facts(card)["Version"] == "–"


def test_rei_shows_health_errors(make_page, base_url):
    page = make_page()
    card = open_rei(page, base_url, health={**REI["health"], "ok": False, "errors": 3})
    assert rei_facts(card)["Health check"] == "3 errors"
    assert card.locator(".card-head .pill").inner_text() == "running"   # it answers, so it's up


@pytest.mark.parametrize("sync, text", [
    ({"state": "not set up", "last_sync": None, "last_failed": False}, "not set up"),
    ({"state": "off", "last_sync": None, "last_failed": False}, "off (timer not enabled"),
    ({"state": "on", "last_sync": None, "last_failed": False}, "on · hasn't synced yet"),
    ({"state": "on", "last_sync": None, "last_failed": True}, "last run failed"),
])
def test_rei_vault_sync_wording(make_page, base_url, sync, text):
    page = make_page()
    card = open_rei(page, base_url, vault_sync=sync)
    assert text in rei_facts(card)["Vault sync"]


def test_rei_not_published_shows_the_serve_command(make_page, base_url):
    page = make_page()
    card = open_rei(page, base_url, published=False)
    assert "sudo tailscale serve --bg --https=8446 http://127.0.0.1:8421" in card.inner_text()
    assert card.locator("button.rei-open").is_disabled()


def test_rei_without_tailscale_says_why(make_page, base_url):
    page = make_page()
    card = open_rei(page, base_url, url="")
    assert "No HTTPS address" in card.inner_text() and card.locator("button.rei-open").is_disabled()


def test_rei_visit_fetches_its_api_once(make_page, base_url):
    page = make_page()
    seen = count_api_requests(page)
    open_rei(page, base_url)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert seen.count("rei") == 1


@pytest.mark.parametrize("size", [PHONE, NARROW_PHONE])
def test_rei_fits_phone(make_page, base_url, size):
    page = make_page(*size)
    open_rei(page, base_url, unit_state="failed", published=False,
             health={"reachable": False, "ok": False, "version": "", "errors": 0},
             vault_sync={"state": "off", "last_sync": None, "last_failed": False})
    settled(page)
    assert page.evaluate(OVERFLOWING) == []
    no_page_scroll(page)


@pytest.mark.parametrize("tab, data_tab, h2", [
    ("overview", "overview", "Overview"), ("agents", "agents", "Agents"), ("lab", "lab", "Agent Lab"),
    ("websites", "websites", "Websites"), ("network", "network", "Network"), ("system/ports", "system", "System"),
    ("", "overview", "Overview"), ("nope", "overview", "Overview")])
def test_old_routes_still_work(make_page, base_url, tab, data_tab, h2):
    page = make_page()
    open_tab(page, base_url, tab)
    page.wait_for_function("() => document.getElementById('conn').textContent.includes('updated')")
    assert page.locator("nav a[aria-current=page]").get_attribute("data-tab") == data_tab
    assert page.locator("nav a[aria-current=page]").count() == 1
    assert h2 in page.locator("#view h2").first.inner_text()


def test_switching_from_emails_to_another_tab_fetches_only_that_tab(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "emails")
    page.wait_for_function("() => document.getElementById('version').textContent !== ''")
    seen = count_api_requests(page)
    page.click("nav a[data-tab=network]")
    page.wait_for_function("() => document.querySelector('#view h2')?.textContent === 'Network'")
    assert seen == ["network"]


def test_phone_header_stays_two_lines_on_the_emails_tab(make_page, base_url):
    page = make_page(*PHONE)
    page.route("**/api/version", lambda r: r.fulfill(json=VERSION))
    page.route("**/api/status", lambda r: r.fulfill(json=status()))
    open_tab(page, base_url, "emails")
    settled(page)
    host, conn, version, nav = (page.locator(s).bounding_box() for s in ["#app", "#conn", "#version", "#nav"])
    conn_mid, host_mid = conn["y"] + conn["height"] / 2, host["y"] + host["height"] / 2
    assert abs(conn_mid - host_mid) < 12 or abs(version["y"] - conn["y"]) < 12, (host, conn, version)  # no line of its own
    assert version["y"] < nav["y"]


def test_sidebar_is_titled_home_base_and_names_the_pi(make_page, base_url):
    page = make_page()
    page.route("**/api/status", lambda r: r.fulfill(json=status()))
    page.route("**/api/emails", lambda r: r.fulfill(json=mail_api(needs_you=0)))   # no "(N)" in the title
    open_tab(page, base_url, "emails")
    page.wait_for_function("() => document.getElementById('host').textContent !== ''")
    assert page.locator("#app").inner_text() == "Home Base"
    assert page.locator("#host").inner_text() == "box"
    assert page.title() == "Home Base · box"


# ---------- emails: the choice buttons (POST to the server, which runs tests/fake_mail.py on a copy of the fixture) ----------

SCHOOL, WATER, BANK, PROMO = "000000000000a001", "000000000000a002", "000000000000d002", "000000000000de01"


def card(page, thread):
    return page.locator(f"#view .thread[data-thread='{thread}']")


def open_live_emails(page, base_url, hash="emails"):
    """The real /api/emails and POSTs, on the fake_mail fixture's state file."""
    open_tab(page, base_url, hash)
    page.wait_for_selector("#view .mail-pane .mail-head")


def test_emails_decide_by_keyboard_moves_the_card_then_undo_brings_it_back(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/action")
    review = card(page, SCHOOL).locator(".choice[data-choice=review]")
    review.focus()
    page.keyboard.press("Enter")
    flash = page.locator("#view .mail-flash")
    flash.wait_for()
    assert flash.locator("span").inner_text() == "“Field trip form due Friday” → Review"
    assert card(page, SCHOOL).count() == 0                                  # it left the Action queue
    assert fake_mail.calls() == [["decide", SCHOOL, "review", "--via", "web", "--json"]]
    assert page.locator("nav a[data-tab=emails] .nav-badge").inner_text() == "2"   # one fewer needs you
    assert page.title().startswith("(2) ")
    undo = flash.locator("button.undo")
    assert undo.evaluate("e => e === document.activeElement")                # keyboard focus lands on Undo
    page.keyboard.press("Enter")
    card(page, SCHOOL).wait_for()
    assert fake_mail.calls()[-1] == ["undo", SCHOOL, "--via", "web", "--json"]
    assert page.locator("#view .mail-flash").count() == 0                   # the card is back, nothing to say
    assert card(page, SCHOOL).locator(".decided").count() == 0
    assert page.errors == []


def test_emails_choice_says_what_it_did_where_the_card_was(make_page, base_url, fake_mail):
    page = make_page()
    page.set_viewport_size({"width": 900, "height": 500})                   # short, so the page scrolls
    open_live_emails(page, base_url, "emails/action")
    water = card(page, WATER)                                               # the lower card, below SCHOOL
    water.scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, 120)")
    top = water.evaluate("e => e.getBoundingClientRect().top")
    water.locator(".choice[data-choice=review]").click()
    flash = page.locator("#view .mail-flash")
    flash.wait_for()
    assert flash.evaluate("e => e.previousElementSibling.dataset.thread") == SCHOOL   # in its place, not at the top
    assert abs(flash.evaluate("e => e.getBoundingClientRect().top") - top) < 2      # and the screen didn't jump
    flash.locator(".reason .linkish").click()                               # Add a reason, right there
    flash.locator(".reason input").fill("paid already")
    flash.locator(".reason input").press("Enter")
    page.wait_for_function("() => document.querySelector('#view .mail-flash .reason .said')")
    flash = page.locator("#view .mail-flash")
    assert flash.evaluate("e => e.previousElementSibling.dataset.thread") == SCHOOL
    assert abs(flash.evaluate("e => e.getBoundingClientRect().top") - top) < 2
    assert page.errors == []


def test_emails_decided_cards(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/review")
    bank = card(page, BANK)
    assert bank.locator(".decided").inner_text() == "✓ You chose Review"
    chosen = bank.locator(".choice.chosen")
    assert chosen.inner_text() == "✓ Review" and chosen.get_attribute("aria-pressed") == "true" and chosen.is_disabled()
    assert "primary" in chosen.get_attribute("class") and bank.locator(".choice.primary").count() == 1
    assert bank.locator(".choice.suggested").count() == 0  # once you've chosen, only your choice is highlighted
    assert bank.locator("button.undo").inner_text() == "Undo" and bank.locator(".choice.done").count() == 0   # Done: Action/Respond only
    page.click("#view .queues a[data-queue=action]")
    water = card(page, WATER)
    water.wait_for()
    assert water.locator(".decided").inner_text() == "✓ Labelled in Gmail"
    assert water.locator(".choice.done").inner_text() == "Done" and water.locator("button.undo").count() == 1
    assert card(page, SCHOOL).locator("button.undo, .choice.done").count() == 0   # undecided: no Undo or Done


def test_emails_done_archives_and_can_be_undone(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/action")
    card(page, WATER).locator(".choice.done").click()
    page.locator("#view .mail-flash").wait_for()
    assert page.locator("#view .mail-flash span").inner_text() == "“Your bill is ready” archived (Done)"
    assert card(page, WATER).count() == 0 and fake_mail.calls() == [["decide", WATER, "done", "--via", "web", "--json"]]


def test_emails_choice_locks_the_card_with_a_spinner_while_it_runs(make_page, base_url, fake_mail):
    page = make_page()
    held = []
    page.route("**/api/emails/decide", lambda r: held.append(r))
    open_live_emails(page, base_url, "emails/action")
    card(page, SCHOOL).locator(".choice[data-choice=respond]").click()
    card(page, SCHOOL).locator(".spin").wait_for()
    assert all(b.is_disabled() for b in card(page, SCHOOL).locator("button").all())
    assert not card(page, WATER).locator(".choice[data-choice=review]").is_disabled()   # other cards stay usable
    page.wait_for_function("() => true")
    held[0].continue_()
    page.locator("#view .mail-flash").wait_for()
    assert page.locator("#view .spin").count() == 0


def test_emails_choice_error_shows_on_the_card(make_page, base_url, fake_mail):
    page = make_page()
    fake_mail.reply(2, {"ok": False, "error": "AUTH EXPIRED: run gws-login"})
    open_live_emails(page, base_url, "emails/action")
    school = card(page, SCHOOL)
    school.locator(".choice[data-choice=review]").click()
    error = school.locator(".act-error")
    error.wait_for()
    assert error.inner_text() == "AUTH EXPIRED: run gws-login" and error.get_attribute("role") == "alert"
    assert school.locator(".spin").count() == 0
    assert all(not b.is_disabled() for b in school.locator("button").all())   # try again
    assert page.locator("#view .mail-flash").count() == 0


def test_emails_trash_all_marked_after_confirming(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/delete")
    assert card(page, PROMO).locator(".decided").inner_text() == "✓ You chose Delete · marked for Trash"
    bar = page.locator("#view .mail-trash")
    button = bar.locator("button.danger")
    assert button.inner_text() == "Trash all 1 marked"
    messages = []

    def dismiss(dialog):
        messages.append(dialog.message)
        dialog.dismiss()
    page.once("dialog", dismiss)
    button.click()
    page.wait_for_timeout(200)
    assert messages == ["Move 1 email to Gmail Trash? You can restore them for 30 days."]
    assert fake_mail.calls() == []                            # cancelled: nothing ran
    page.once("dialog", lambda d: d.accept())
    button.click()
    page.locator("#view .mail-flash").wait_for()
    assert fake_mail.calls() == [["trash", "--yes", PROMO, "--via", "web", "--json"]]   # exactly the marked ids
    assert page.locator("#view .mail-flash").inner_text() == "Moved 1 to Gmail Trash."
    assert card(page, PROMO).count() == 0 and page.locator("#view .mail-trash").count() == 0
    assert cards(page).count() == 1                            # the suggested-only one still needs a Delete click first


def test_emails_accept_all_in_a_queue(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/delete")
    bar = page.locator("#view .mail-accept")
    assert bar.locator("span").inner_text() == "1 suggestion not chosen yet"   # the coupons; PROMO is already chosen
    messages = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()
    page.once("dialog", accept)
    bar.locator("button.accept").click()
    page.locator("#view .mail-flash").wait_for()
    assert messages == ["Accept 1 suggestion?\n\n1 → Delete: marked for Trash (nothing is trashed yet)\n\n"
                        "All are marked read. Each card keeps its Undo."]
    assert fake_mail.calls() == [["accept", "000000000000de02:delete", "--via", "web", "--json"]]
    assert page.locator("#view .mail-flash").inner_text() == "Accepted 1 suggestion."
    assert page.locator("#view .mail-accept").count() == 0                     # nothing left to accept
    assert page.locator("#view .mail-trash button.danger").inner_text() == "Trash all 2 marked"   # trashing stays separate


def test_emails_accept_all_across_queues_and_cancel(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/all")
    bar = page.locator("#view .mail-accept")
    assert bar.locator("button.accept").inner_text() == "Accept all 4 suggested"
    messages = []

    def dismiss(dialog):
        messages.append(dialog.message)
        dialog.dismiss()
    page.once("dialog", dismiss)
    bar.locator("button.accept").click()
    page.wait_for_timeout(200)
    assert messages[0].split("\n")[2:6] == ["1 → Action: labelled, stay in your inbox", "1 → Respond: labelled, stay in your inbox",
                                            "1 → Review: labelled and archived", "1 → Delete: marked for Trash (nothing is trashed yet)"]
    assert fake_mail.calls() == []                                              # cancelled: nothing ran


@pytest.mark.parametrize("queue", ["inbox", "waiting", "drafts", "later"])
def test_emails_no_accept_where_nothing_is_suggested(make_page, base_url, fake_mail, queue):
    page = make_page()
    open_live_emails(page, base_url, "emails/" + queue)
    assert page.locator("#view .mail-accept").count() == 0


def test_emails_no_action_needed_then_a_reason_from_the_flash(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/action")
    card(page, SCHOOL).locator(".choice[data-choice=nar]").click()
    flash = page.locator("#view .mail-flash")
    flash.wait_for()
    assert flash.locator("span").first.inner_text().endswith(": no action needed")
    assert card(page, SCHOOL).count() == 0                                    # off the page
    flash.locator(".reason .linkish").click()                                 # Add a reason
    box = flash.locator(".reason input")
    box.fill("I declined;  he just said   thanks")
    box.press("Enter")
    page.wait_for_function("() => document.querySelector('#view .mail-flash .reason .said')")
    assert page.locator("#view .mail-flash .reason .said").inner_text() == "Your reason: “I declined; he just said thanks”"
    assert fake_mail.calls() == [["decide", SCHOOL, "nar", "--via", "web", "--json"],
                                 ["reason", SCHOOL, "I declined; he just said thanks", "--via", "web", "--json"]]


def test_emails_reason_on_a_decided_card_and_escape_cancels(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/review")
    bank = card(page, BANK)
    bank.locator(".reason .linkish").click()
    bank.locator(".reason input").fill("never mind")
    bank.locator(".reason input").press("Escape")
    assert bank.locator(".reason .linkish").inner_text() == "Add a reason" and fake_mail.calls() == []
    bank.locator(".reason .linkish").click()
    bank.locator(".reason input").fill("Statements: read and archive")
    bank.locator(".reason button.copy").click()
    page.wait_for_function("() => document.querySelector('#view .reason .said')")
    assert card(page, BANK).locator(".reason .said").inner_text() == "Your reason: “Statements: read and archive”"
    assert card(page, SCHOOL).locator(".reason").count() == 0                  # only decided cards have one


def test_emails_no_trash_bar_when_nothing_is_marked(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, "emails/delete", data=mail_api(trash={"marked": []}))
    assert page.locator("#view .mail-trash").count() == 0


@pytest.mark.parametrize("size", [PHONE, NARROW_PHONE])
def test_emails_decided_cards_fit_phone(make_page, base_url, fake_mail, size):
    page = make_page(*size)
    open_live_emails(page, base_url, "emails/action")
    settled(page)
    for c in cards(page).all():
        box = c.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= size[0]
    assert page.evaluate(OVERFLOWING) == []
    no_page_scroll(page)


SAM, PAT = "000000000000c001", "000000000000e001"


def test_emails_draft_a_reply_edit_and_save_to_gmail(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/respond")
    assert card(page, SCHOOL).count() == 0
    sam = card(page, SAM)
    sam.get_by_role("button", name="✎ Draft a reply").click()
    note = sam.locator(".draft-ask input")
    assert note.evaluate("e => e === document.activeElement")
    note.fill("yes  to\tFriday")
    note.press("Enter")
    area = card(page, SAM).locator(".draft textarea")
    area.wait_for()
    assert area.evaluate("e => e === document.activeElement")                   # ready to edit
    assert "(yes to Friday)" in area.input_value()
    head = card(page, SAM).locator(".draft-head")
    assert "Claude" in head.inner_text() and "Only here · not in Gmail yet" in head.inner_text()
    assert card(page, SAM).locator(".draft .detail").inner_text() == "You asked: “yes to Friday”"
    area.fill("Hi Sam,\n\nFriday at noon works.\n\nMe")
    card(page, SAM).get_by_role("button", name="Save to Gmail drafts").click()
    card(page, SAM).get_by_role("button", name="Update Gmail draft").wait_for()
    head = card(page, SAM).locator(".draft-head")
    assert "edited by you" in head.inner_text() and "In Gmail Drafts · send it from Gmail" in head.inner_text()
    assert card(page, SAM).get_by_role("button", name="Update Gmail draft").count() == 1
    assert fake_mail.calls() == [["draft", SAM, "--note", "yes to Friday", "--via", "web", "--json"],
                                 ["draft-save", SAM, "Hi Sam,\n\nFriday at noon works.\n\nMe", "--via", "web", "--json"]]
    assert page.errors == []


def test_emails_draft_edits_survive_a_redraw_and_mark_gmail_out_of_date(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/drafts")
    pat = card(page, PAT)
    assert "In Gmail Drafts" in pat.locator(".draft-head").inner_text()
    pat.locator(".draft textarea").fill("Hi Pat, new text")
    assert "Changed here · Gmail still has the older version" in pat.locator(".draft-head").inner_text()
    page.locator("#view .queues a[data-queue=respond], #view .queues [data-queue=respond]").first.click()
    page.locator("#view .queues a[data-queue=drafts], #view .queues [data-queue=drafts]").first.click()
    assert card(page, PAT).locator(".draft textarea").input_value() == "Hi Pat, new text"   # your edit is kept
    assert fake_mail.calls() == []


def test_emails_redo_with_a_note_and_cancel_and_discard(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/drafts")
    pat = card(page, PAT)
    pat.get_by_role("button", name="Redo…").click()
    pat.locator(".draft-ask input").press("Escape")
    assert pat.locator(".draft-ask").count() == 0 and pat.locator(".draft").count() == 1   # back as it was, not nested
    pat.locator(".draft textarea").fill("my edit")
    pat.get_by_role("button", name="Redo…").click()
    messages = []
    page.once("dialog", lambda d: (messages.append(d.message), d.dismiss()))
    pat.get_by_role("button", name="Rewrite").click()
    assert messages == ["Replace your edits with a new draft?"] and fake_mail.calls() == []
    page.once("dialog", lambda d: d.accept())
    pat.get_by_role("button", name="Rewrite").click()
    page.wait_for_function("() => document.querySelector('#view .draft textarea')?.value.startsWith('Hi Pat,')")
    assert "Changed here · Gmail still has the older version" in card(page, PAT).locator(".draft-head").inner_text()
    page.once("dialog", lambda d: (messages.append(d.message), d.accept()))
    card(page, PAT).get_by_role("button", name="Discard").click()
    page.wait_for_function("() => !document.querySelector('#view .draft')")
    assert messages[-1] == "Discard this draft here? The copy in Gmail Drafts stays there."
    assert [c[0] for c in fake_mail.calls()] == ["draft", "draft-drop"]


def test_emails_draft_offered_only_where_a_reply_fits(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/all")
    offered = [c.get_attribute("data-thread") for c in cards(page).all()
               if c.locator(".draft, .draft-place").count()]
    assert offered == [SAM, PAT]                       # Respond, and a draft you already have; not Action, Review...


def test_emails_draft_failure_shows_the_error_and_keeps_the_note(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/respond")
    fake_mail.reply(1, {"ok": False, "error": "Claude couldn't write a draft: timed out"})
    sam = card(page, SAM)
    sam.get_by_role("button", name="✎ Draft a reply").click()
    sam.locator(".draft-ask input").fill("decline")
    sam.get_by_role("button", name="Write draft").click()
    sam.locator(".act-error").wait_for()
    assert sam.locator(".act-error").inner_text() == "Claude couldn't write a draft: timed out"
    assert sam.locator(".draft-ask input").input_value() == "decline" and not sam.locator(".draft-ask .wait").is_visible()


def test_emails_sync_now_shows_checking_then_redraws_when_done(make_page, base_url, fake_mail, monkeypatch):
    running = {"now": False, "started": 0}

    def start():
        running["now"] = True
        running["started"] += 1
    monkeypatch.setattr(collect, "mail_syncing", lambda: running["now"])
    monkeypatch.setattr(collect, "mail_sync_start", start)
    page = make_page()
    open_live_emails(page, base_url, "emails/review")
    fresh_line = page.locator("#view .page-head .mail-fresh")
    fresh_line.get_by_role("button", name="Sync now").click()
    page.wait_for_function("() => document.querySelector('#view .mail-fresh').textContent.includes('Checking Gmail…')")
    assert running["started"] == 1 and fresh_line.locator(".spin").count() == 1
    running["now"] = False                                     # the run finishes; the page notices within seconds
    page.wait_for_function("() => document.querySelector('#view .mail-fresh').textContent.startsWith('Gmail checked')",
                           timeout=10_000)
    assert page.locator("#view .page-head .mail-fresh button").inner_text() == "Sync now"
    assert page.errors == []


def test_emails_sync_now_failure_is_shown(make_page, base_url, fake_mail, monkeypatch):
    monkeypatch.setattr(collect, "mail_syncing", lambda: False)
    monkeypatch.setattr(collect, "mail_sync_start", lambda: "Unit mail-sync.service not found.")
    page = make_page()
    open_live_emails(page, base_url, "emails/review")
    page.locator("#view .mail-fresh").get_by_role("button", name="Sync now").click()
    err = page.locator("#view .page-head .act-error")
    err.wait_for()
    assert err.inner_text() == "couldn't start the mail sorter: Unit mail-sync.service not found."
    assert page.locator("#view .mail-fresh button").is_enabled()


def test_emails_no_sync_now_when_not_connected(make_page, base_url):
    page = make_page()
    open_emails(page, base_url, data=NOT_CONNECTED)
    assert page.locator("#view .mail-fresh button").count() == 0


# ---------- modern-web-guidance follow-ups: system motion, light dismiss, growing draft box, contrast ----------

@pytest.mark.parametrize("reduced, effective", [("reduce", "reduce"), ("no-preference", "full")])
def test_motion_follows_the_system_until_chosen(browser, base_url, reduced, effective):
    ctx = browser.new_context(reduced_motion=reduced)
    page = ctx.new_page()
    open_tab(page, base_url, "settings")
    assert page.evaluate("document.documentElement.dataset.motion") == effective
    assert page.locator("[data-pref=motion] button[aria-pressed=true]").inner_text() == "System"
    page.click("[data-pref=motion] button[data-value=full]")   # an explicit choice wins over the system
    assert page.evaluate("document.documentElement.dataset.motion") == "full"
    ctx.close()


def test_shortcut_help_closes_on_a_click_outside(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    press(page, "Shift+Slash")
    help = page.locator("#keys-help")
    assert help.is_visible()
    page.mouse.click(5, 5)   # the backdrop
    assert not help.is_visible()


def test_emails_draft_box_grows_with_its_text_up_to_a_limit(make_page, base_url, fake_mail):
    page = make_page()
    open_live_emails(page, base_url, "emails/respond")
    card(page, SAM).get_by_role("button", name="✎ Draft a reply").click()
    card(page, SAM).locator(".draft-ask input").press("Enter")
    area = card(page, SAM).locator(".draft textarea")
    area.wait_for()
    height = "e => e.getBoundingClientRect().height"
    area.fill("one line")
    short = area.evaluate(height)
    area.fill("line\n" * 10)
    taller = area.evaluate(height)
    area.fill("line\n" * 40)
    capped = area.evaluate(height)
    assert short < taller < capped
    assert area.evaluate("e => e.scrollHeight > e.clientHeight")   # past 14 lines it scrolls instead
    assert page.errors == []


CONTRAST_JS = """() => {
  const box = h('div', { class: 'card' }, h('span', { class: 'pill ok' }, 'ok'), h('span', { class: 'pill warn' }, 'w'),
    h('span', { class: 'pill bad' }, 'b'), h('span', { class: 'nav-badge' }, '3'), h('div', { class: 'alert' }, 'x'),
    h('button', { class: 'copy danger' }, 'x'), h('input', { class: 'mail-search' }));   // no innerHTML: Trusted Types
  document.querySelector('#view').append(box);
  const cs = s => getComputedStyle(box.querySelector(s));
  const out = {card: getComputedStyle(box).backgroundColor, page: getComputedStyle(document.body).backgroundColor};
  for (const s of ['.pill.ok', '.pill.warn', '.pill.bad', '.nav-badge', '.alert', '.copy.danger'])
    out[s] = [cs(s).color, cs(s).backgroundColor];
  out.field = cs('.mail-search').borderTopColor;
  return out;
}"""


def rgba(css):
    m = re.fullmatch(r"color\(srgb ([-\d.e]+) ([-\d.e]+) ([-\d.e]+)(?: / ([\d.]+))?\)", css)
    if m:
        return [float(x) * 255 for x in m.groups()[:3]] + [float(m[4] or 1)]
    m = re.fullmatch(r"rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)", css)
    assert m, css
    return [float(x) for x in m.groups()[:3]] + [float(m[4] or 1)]


def over(fg, bg):
    a = fg[3]
    return [f * a + b * (1 - a) for f, b in zip(fg[:3], bg[:3])] + [1]


def contrast(a, b):
    def lum(c):
        c = [x / 255 for x in c[:3]]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted([lum(a), lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("theme", ["light", "dark", "neon", "terminal"])
def test_status_text_and_text_boxes_are_readable_in_every_theme(make_page, base_url, theme):
    """WCAG: 4.5:1 for small text (pills, badge, alert, danger button), 3:1 for a text box's border."""
    page = make_page()
    set_prefs(page, base_url, {"theme": theme})
    c = page.evaluate(CONTRAST_JS)
    card, bg = rgba(c["card"]), rgba(c["page"])
    for sel in [".pill.ok", ".pill.warn", ".pill.bad", ".nav-badge", ".alert", ".copy.danger"]:
        fg, back = (rgba(x) for x in c[sel])
        behind = over(back, card)
        assert contrast(over(fg, behind), behind) >= 4.5, (theme, sel, c[sel])
    field = rgba(c["field"])
    assert contrast(field, card) >= 3 and contrast(field, bg) >= 3, (theme, c["field"])


# ---------- modern-web-guidance, round 2: Trusted Types, table regions, scroll shadows, theme scrollbars, motion ----------

def settle(page):
    """Wait for transitions and animations to finish (folds, the tab fade); endless ones like the spinner don't count.
    A <details> opening isn't listed in getAnimations (Chrome), so give its 0.2s a moment too."""
    page.wait_for_function("() => document.getAnimations().every(a => a.effect?.getComputedTiming().iterations === Infinity)")
    page.wait_for_timeout(220)


def test_raw_html_is_refused_by_trusted_types(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    error = page.evaluate("() => { try { document.body.insertAdjacentHTML('beforeend', '<b>x</b>'); return ''; } catch (e) { return e.name; } }")
    assert error == "TypeError"
    page.errors.clear()   # Chrome logs the refusal it just made; from here on the page itself must cause none
    for tab in ["agents", "lab", "network", "system/processes", "emails", "settings"]:   # the page itself never needs raw HTML
        open_tab(page, base_url, tab)
    assert not [e for e in page.errors if "TrustedHTML" in e or "Trusted Type" in e], page.errors


def test_tables_are_named_keyboard_scrollable_regions(make_page, base_url):
    page = make_page(760, 900)
    page.route("**/api/processes", lambda r: r.fulfill(json={"total": 1, "processes": [
        {"pid": 1, "cpu": 1.0, "rss": 2**20, "age_s": 60, "user": "guy", "cmd": "x " * 400}]}))
    open_tab(page, base_url, "system/processes")
    region = page.locator("#view .scroll").first
    assert region.get_attribute("role") == "region" and region.get_attribute("aria-label") == "Processes"
    assert region.get_attribute("tabindex") == "0"


def test_tables_stack_by_their_card_width(make_page, base_url):
    stacked = "getComputedStyle(document.querySelector('#view thead')).display"
    wide = make_page(1280, 900)
    open_tab(wide, base_url, "system/ports")
    assert wide.evaluate(stacked) != "none"            # a wide card: a normal table
    narrow = make_page(800, 900)                        # desktop layout, but the card is under 36rem
    open_tab(narrow, base_url, "system/ports")
    assert narrow.evaluate("getComputedStyle(document.querySelector('.side')).position") == "sticky"
    assert narrow.evaluate(stacked) == "none"           # each row a block
    cell = "getComputedStyle(document.querySelector('#view tbody td.num'))"
    assert narrow.evaluate(f"[{cell}.textAlign, {cell}.borderTopWidth]") == ["left", "0px"]   # the stacked rules win


def test_scroll_shadow_marks_the_edge_with_more_to_see(make_page, base_url):
    page = make_page(1280, 900)
    wide = [{"name": "eth0", "state": "up", "addresses": ["fd7a:115c:a1e0::" + "abcd:" * 40 + "1/128"], "mac": "aa:bb"}]
    page.route("**/api/network", lambda r: r.fulfill(json={**NETWORK, "interfaces": wide}))
    open_tab(page, base_url, "network")
    scroller = page.locator("#view .scroll").first
    assert scroller.evaluate("e => e.scrollWidth > e.clientWidth")
    opacity = "e => [...e.querySelectorAll(':scope > .edge')].map(x => getComputedStyle(x).opacity)"
    settle(page)
    assert scroller.evaluate(opacity) == ["0", "1"]       # at the start: only the right edge has more
    scroller.focus()
    for _ in range(5):
        page.keyboard.press("ArrowRight")                 # focusable, so the arrow keys scroll it
    page.wait_for_function("e => e.scrollLeft > 0", arg=scroller.element_handle())
    settle(page)
    assert scroller.evaluate(opacity)[0] == "1"


@pytest.mark.parametrize("theme", ["neon", "terminal"])
def test_neon_and_terminal_theme_the_scrollbars_and_selection(make_page, base_url, theme):
    page = make_page()
    set_prefs(page, base_url, {"theme": theme})
    root = page.evaluate("[getComputedStyle(document.documentElement).scrollbarColor, getComputedStyle(document.documentElement).scrollbarWidth]")
    assert root[0] != "auto" and root[1] == "thin"
    sel = page.evaluate("[getComputedStyle(document.body, '::selection').backgroundColor, getComputedStyle(document.body).backgroundColor]")
    assert sel[0] not in ("rgba(0, 0, 0, 0)", sel[1])


def test_classic_keeps_the_native_scrollbars(make_page, base_url):
    page = make_page()
    open_tab(page, base_url, "overview")
    assert page.evaluate("getComputedStyle(document.documentElement).scrollbarColor") == "auto"


def count_transitions(page, prop):
    # Chrome reports a block-size transition by its physical name, height
    names = {"block-size": ["block-size", "height"]}.get(prop, [prop])
    return page.evaluate("ns => document.getAnimations().filter(a => ns.includes(a.transitionProperty)).length", names)


@pytest.mark.parametrize("motion, moves", [("full", True), ("reduce", False)])
def test_folds_and_details_animate_unless_motion_is_reduced(make_page, base_url, motion, moves):
    page = make_page()
    set_prefs(page, base_url, {"motion": motion}, tab="agents")
    settle(page)
    page.locator("nav button.nav-label").first.click()
    assert (count_transitions(page, "block-size") > 0) == moves     # the Pi group folding
    settle(page)
    assert not page.locator("nav a[data-tab=overview]").is_visible()
    # a <details> opening (Chrome doesn't list ::details-content transitions in getAnimations, so measure it part-way)
    early, final = page.evaluate("""async () => { const d = document.querySelector('#view details');
      const h = () => parseFloat(getComputedStyle(d, '::details-content').blockSize);
      d.querySelector('summary').click();
      await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      const early = h(); await new Promise(r => setTimeout(r, 400)); return [early, h()]; }""")
    assert final > 0 and (early < final) == moves
    assert page.locator("#view details").first.get_attribute("open") == ""


@pytest.mark.parametrize("motion, fades", [("full", 1), ("reduce", 0)])
def test_a_new_tab_fades_in_but_a_redraw_does_not(make_page, base_url, motion, fades):
    page = make_page()
    set_prefs(page, base_url, {"motion": motion})
    page.evaluate("""() => { window.fades = 0; const animate = Element.prototype.animate;
      Element.prototype.animate = function (...a) { if (this.id === 'view') window.fades++; return animate.apply(this, a); }; }""")
    page.click("nav a[data-tab=network]")
    page.wait_for_selector("#view h2:text('Network')")
    assert page.evaluate("window.fades") == fades
    page.click("#refresh")
    page.wait_for_function("() => document.querySelector('#refresh').textContent === 'Refresh'")
    assert page.evaluate("window.fades") == fades      # same tab, redrawn: no fade
