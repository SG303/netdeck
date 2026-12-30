"""Single instance, background launch and desktop entries.

`netdeck` (the launcher) checks whether a server already answers on the
fixed port; if not, it starts one in the background without a console window
and opens the app. `netdeck setup` creates the app menu entry and, if chosen,
an autostart entry, all per user and without admin rights: Start menu and
Startup folder shortcuts on Windows, XDG desktop entries on Linux.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from netdeck.config import PORT

SHORTCUT_NAME = "netdeck.lnk"
DESKTOP_NAME = "netdeck.desktop"
# Platforms where `netdeck setup` and the autostart switch work.
DESKTOP_SUPPORTED = sys.platform in ("win32", "linux")


def is_running(port: int = PORT, timeout: float = 1.0) -> bool:
    """True if a netdeck server answers /api/health on the port.

    503 means that it runs but its database does not respond.
    """
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        conn.request("GET", "/api/health", headers={"Host": f"localhost:{port}"})
        response = conn.getresponse()
        body = response.read()
        conn.close()
    except OSError:
        return False
    if response.status not in (200, 503):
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


# Stopping the server ----------------------------------------------------------
#
# The running server writes its PID, port and a random stop token to a file in
# the data directory (readable only by the user). `netdeck stop` sends the token
# to POST /api/system/shutdown; that endpoint also sits behind the Host, Origin
# and JSON checks. Web pages cannot read the file, so they cannot stop netdeck.
# Signals are no option: on Windows they kill the process without a clean
# shutdown (no heartbeats).

RUNTIME_FILE = "server.json"
TOKEN_HEADER = "x-netdeck-token"


class StopError(RuntimeError):
    pass


def runtime_path(data_dir: Path) -> Path:
    return data_dir / RUNTIME_FILE


def write_runtime(data_dir: Path, port: int, token: str) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = runtime_path(data_dir)
    tmp = path.with_suffix(".tmp")
    payload = json.dumps({"pid": os.getpid(), "port": port, "token": token})
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(payload)
    os.replace(tmp, path)


def read_runtime(data_dir: Path) -> dict | None:
    try:
        info = json.loads(runtime_path(data_dir).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(info, dict):
        return None
    if not all(
        isinstance(info.get(k), t) for k, t in (("pid", int), ("port", int), ("token", str))
    ):
        return None
    return info


def remove_runtime(data_dir: Path, token: str | None = None) -> None:
    """Remove the runtime file; with a token, only if it still belongs to that server."""
    if token is not None:
        info = read_runtime(data_dir)
        if info is None or info["token"] != token:
            return
    runtime_path(data_dir).unlink(missing_ok=True)


def stop_server(data_dir: Path, timeout: float = 30.0) -> bool:
    """Stop the server cleanly; False if it was not running. Raises StopError."""
    from netdeck.update_helper import wait_for_exit

    info = read_runtime(data_dir)
    if info is None:
        if is_running():
            raise StopError(
                "netdeck is running but cannot be stopped from here (it was started by "
                "version 0.1.0 or with another data directory). End pythonw.exe in Task "
                "Manager."
            )
        return False
    pid, port = info["pid"], info["port"]
    if not is_running(port):
        if not wait_for_exit(pid, 0):
            raise StopError(
                f"netdeck (process {pid}) does not respond. End it in Task Manager, or "
                f"delete {runtime_path(data_dir)} if netdeck is not running."
            )
        remove_runtime(data_dir)
        return False
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        host = f"localhost:{port}"
        conn.request(
            "POST",
            "/api/system/shutdown",
            body="{}",
            headers={
                "Host": host,
                "Origin": f"http://{host}",
                "Content-Type": "application/json",
                TOKEN_HEADER: info["token"],
            },
        )
        response = conn.getresponse()
        response.read()
        conn.close()
    except OSError as exc:
        raise StopError(f"Could not reach netdeck: {exc}") from exc
    if response.status != 202:
        raise StopError(f"netdeck refused to stop (HTTP {response.status})")
    if not wait_for_exit(pid, timeout):
        raise StopError(f"netdeck (process {pid}) did not stop within {timeout:.0f} s")
    return True


def _python_no_console() -> str:
    exe = Path(sys.executable)
    if sys.platform == "win32":
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.exists():
            return str(pythonw)
    return str(exe)


# Desktop entries --------------------------------------------------------------


def programs_dir() -> Path:
    """Where the app menu entry goes."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return _xdg_dir("XDG_DATA_HOME", ".local/share") / "applications"


def startup_dir() -> Path:
    if sys.platform == "win32":
        return programs_dir() / "Startup"
    return _xdg_dir("XDG_CONFIG_HOME", ".config") / "autostart"


def _xdg_dir(variable: str, default: str) -> Path:
    value = os.environ.get(variable)
    # The XDG spec ignores relative paths.
    return Path(value) if value and Path(value).is_absolute() else Path.home() / default


def _entry_name() -> str:
    return SHORTCUT_NAME if sys.platform == "win32" else DESKTOP_NAME


def autostart_path() -> Path:
    return startup_dir() / _entry_name()


def autostart_enabled() -> bool:
    return DESKTOP_SUPPORTED and autostart_path().exists()


def create_entry(path: Path, arguments: list[str], description: str) -> None:
    """Create a launcher that runs this Python with the given arguments."""
    if sys.platform == "win32":
        create_shortcut(path, " ".join(arguments), description)
    elif sys.platform == "linux":
        create_desktop_entry(path, arguments, description)
    else:
        raise OSError("Desktop entries are only supported on Windows and Linux")


def create_shortcut(path: Path, arguments: str, description: str) -> None:
    """Create a .lnk through the WScript.Shell COM object (built into Windows)."""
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


def create_desktop_entry(path: Path, arguments: list[str], description: str) -> None:
    """Write an XDG desktop entry (app menu and autostart on Linux desktops)."""
    command = " ".join(_desktop_quote(a) for a in [_python_no_console(), *arguments])
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=netdeck Tagesnotiz" if path.name == "netdeck-daily.desktop" else "Name=netdeck",
        f"Comment={description}",
        f"Exec={command}",
        "Terminal=false",
        "Categories=Network;Utility;",
        "StartupNotify=false",
    ]
    icon = Path(__file__).parent / "static" / "icons" / "icon.svg"
    if icon.exists():
        lines.append(f"Icon={icon}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _desktop_quote(arg: str) -> str:
    """Quote one Exec argument as the Desktop Entry spec requires."""
    arg = arg.replace("%", "%%")
    if not any(c in arg for c in " \t\n\"'\\><~|&;$*?#()`"):
        return arg
    for c in ("\\", '"', "`", "$"):
        arg = arg.replace(c, "\\" + c)
    # The string escape rules of the spec apply on top, so double backslashes.
    return '"' + arg.replace("\\", "\\\\") + '"'


def set_autostart(enabled: bool) -> None:
    if enabled:
        create_entry(
            autostart_path(),
            ["-m", "netdeck", "serve", "--no-browser"],
            "netdeck beim Anmelden starten",
        )
    elif autostart_path().exists():
        autostart_path().unlink()


def setup(autostart: bool) -> list[Path]:
    created = []
    menu = programs_dir() / _entry_name()
    create_entry(menu, ["-m", "netdeck"], "netdeck öffnen")
    created.append(menu)
    daily = programs_dir() / (
        "netdeck Tagesnotiz.lnk" if sys.platform == "win32" else "netdeck-daily.desktop"
    )
    create_entry(daily, ["-m", "netdeck", "open", "/m/desk?focus=daily"], "Tagesnotiz öffnen")
    created.append(daily)
    set_autostart(autostart)
    if autostart:
        created.append(autostart_path())
    return created


def open_folder(path: Path) -> None:
    """Show a folder in the file manager."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
        return
    opener = shutil.which("xdg-open")
    if opener is None:
        raise OSError("xdg-open was not found")
    subprocess.Popen(
        [opener, str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
