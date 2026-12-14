from __future__ import annotations

import sys

import pytest

from netdeck import lifecycle

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="XDG desktop entries")


@pytest.fixture
def xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path


def _entry(path):
    return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()[1:])


@linux_only
def test_setup_creates_menu_and_autostart_entries(xdg):
    created = lifecycle.setup(autostart=True)
    menu = xdg / "data" / "applications" / "netdeck.desktop"
    autostart = xdg / "config" / "autostart" / "netdeck.desktop"
    assert created == [menu, autostart]
    assert lifecycle.autostart_enabled()
    assert _entry(menu)["Exec"].endswith(" -m netdeck")
    assert _entry(menu)["Type"] == "Application"
    assert _entry(autostart)["Exec"].endswith(" -m netdeck serve --no-browser")

    lifecycle.set_autostart(False)
    assert not autostart.exists()
    assert not lifecycle.autostart_enabled()
    assert menu.exists()


@linux_only
def test_setup_without_autostart(xdg):
    assert lifecycle.setup(autostart=False) == [xdg / "data" / "applications" / "netdeck.desktop"]
    assert not lifecycle.autostart_enabled()


@linux_only
def test_relative_xdg_paths_are_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/config")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert lifecycle.startup_dir() == tmp_path / ".config" / "autostart"


@pytest.mark.parametrize(
    ("arg", "quoted"),
    [
        ("/usr/bin/python3", "/usr/bin/python3"),
        ("-m", "-m"),
        ("/home/a b/python", '"/home/a b/python"'),
        ("/opt/50%/python", "/opt/50%%/python"),
        ('/x/"$y"', '"/x/\\\\"\\\\$y\\\\""'),
    ],
)
def test_desktop_exec_quoting(arg, quoted):
    assert lifecycle._desktop_quote(arg) == quoted


def test_system_reports_desktop_support(client):
    r = client.get("/api/system")
    assert r.json()["autostart"]["supported"] == (sys.platform in ("win32", "linux"))
