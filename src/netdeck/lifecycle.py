"""Single instance, background launch and Windows shortcuts.

`netdeck` (the launcher) checks whether a server already answers on the
fixed port; if not, it starts one in the background without a console window
and opens the app. `netdeck setup` creates the Start menu entry and, if
chosen, an autostart entry in the user's Startup folder (no admin rights).
"""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from netdeck.config import PORT

SHORTCUT_NAME = "netdeck.lnk"


def is_running(port: int = PORT, timeout: float = 1.0) -> bool:
    """True if a netdeck server answers /api/health on the port."""
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        conn.request("GET", "/api/health", headers={"Host": f"localhost:{port}"})
        response = conn.getresponse()
        body = response.read()
        conn.close()
    except OSError:
        return False
    if response.status != 200:
        return False
    try:
        return json.loads(body).get("app") == "netdeck"
    except ValueError:
        return False


def spawn_server(extra_args: list[str] | None = None) -> subprocess.Popen:
    """Start `netdeck serve` detached, without a console window on Windows."""
    args = [_python_no_console(), "-m", "netdeck", "serve", "--no-browser", *(extra_args or [])]
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(args, **kwargs)


def wait_until_running(port: int = PORT, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_running(port):
            return True
        time.sleep(0.25)
    return False


def open_app(port: int = PORT, path: str = "/") -> None:
    webbrowser.open(f"http://localhost:{port}{path}")


def _python_no_console() -> str:
    exe = Path(sys.executable)
    if sys.platform == "win32":
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.exists():
            return str(pythonw)
    return str(exe)


# Windows shortcuts ------------------------------------------------------------


def programs_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def startup_dir() -> Path:
    return programs_dir() / "Startup"


def autostart_path() -> Path:
    return startup_dir() / SHORTCUT_NAME


def autostart_enabled() -> bool:
    return sys.platform == "win32" and autostart_path().exists()


def create_shortcut(path: Path, arguments: str, description: str) -> None:
    """Create a .lnk through the WScript.Shell COM object (built into Windows)."""
    if sys.platform != "win32":
        raise OSError("Shortcuts are only supported on Windows")
    path.parent.mkdir(parents=True, exist_ok=True)
    icon = Path(__file__).parent / "assets" / "netdeck.ico"
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ND_LINK);"
        "$s.TargetPath = $env:ND_TARGET;"
        "$s.Arguments = $env:ND_ARGS;"
        "$s.Description = $env:ND_DESC;"
        "$s.WorkingDirectory = $env:USERPROFILE;"
        "if (Test-Path $env:ND_ICON) { $s.IconLocation = $env:ND_ICON };"
        "$s.Save()"
    )
    env = dict(
        os.environ,
        ND_LINK=str(path),
        ND_TARGET=_python_no_console(),
        ND_ARGS=arguments,
        ND_DESC=description,
        ND_ICON=str(icon),
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        env=env,
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def set_autostart(enabled: bool) -> None:
    if enabled:
        create_shortcut(
            autostart_path(), "-m netdeck serve --no-browser", "netdeck beim Anmelden starten"
        )
    elif autostart_path().exists():
        autostart_path().unlink()


def setup(autostart: bool) -> list[Path]:
    created = []
    menu = programs_dir() / SHORTCUT_NAME
    create_shortcut(menu, "-m netdeck", "netdeck öffnen")
    created.append(menu)
    set_autostart(autostart)
    if autostart:
        created.append(autostart_path())
    return created
