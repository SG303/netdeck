"""Install step of `netdeck update`, run as a separate process.

On Windows, files of running processes are locked, and `uv tool install
--force` replaces the tool environment netdeck runs from. So `netdeck update`
copies this file into a temporary folder, starts it with the base Python
interpreter (outside the tool environment) and exits. This script waits until
that process has ended, installs the verified wheel with uv and starts
netdeck again.

Standard library only, and no netdeck imports: the netdeck package is being
replaced while this runs.

Usage: python -I update_helper.py <plan.json>
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

INSTALL_ATTEMPTS = 3
RETRY_DELAY_S = 3.0


def wait_for_exit(pid: int, timeout: float) -> bool:
    """Wait until the process has ended; True if it did within the timeout.

    Never signals the process (on Windows, os.kill() would terminate it).
    """
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        synchronize = 0x00100000
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return True  # no such process
        try:
            return kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0
        finally:
            kernel32.CloseHandle(handle)
    deadline = time.monotonic() + timeout
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass  # exists, owned by someone else
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def install(plan: dict) -> bool:
    command = [*plan["uv"], "tool", "install", "--force", plan["wheel"]]
    for attempt in range(1, INSTALL_ATTEMPTS + 1):
        print(f"> {subprocess.list2cmdline(command)}", flush=True)
        if subprocess.run(command).returncode == 0:
            return True
        if attempt < INSTALL_ATTEMPTS:
            # Files can stay locked for a moment after a process has ended.
            print(f"Install failed, retrying in {RETRY_DELAY_S:.0f} s ...", flush=True)
            time.sleep(RETRY_DELAY_S)
    return False


def start_netdeck(plan: dict) -> bool:
    """Run the launcher: it starts the server in the background and opens the app."""
    launch = plan["launch"]
    if not Path(launch[0]).exists():
        return False
    kwargs: dict = {"stdin": subprocess.DEVNULL, "timeout": 60}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.run(launch, **kwargs).returncode == 0
    except OSError, subprocess.TimeoutExpired:
        return False


def main(plan_path: str) -> int:
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    print(f"Updating netdeck to {plan['version']} ...", flush=True)
    if not wait_for_exit(plan["parent_pid"], 60):
        print("The netdeck update command did not exit; stopping.", flush=True)
        ok = False
    else:
        time.sleep(1.0)  # let the console launcher (netdeck.exe) exit too
        ok = install(plan)
    if ok:
        print(f"netdeck {plan['version']} installed. Starting netdeck ...", flush=True)
        if not start_netdeck(plan):
            print("netdeck did not start. Open it from the Start menu or app menu.", flush=True)
        shutil.rmtree(plan["workdir"], ignore_errors=True)
        time.sleep(3)
        return 0
    print("\nThe update failed. Install it by hand:", flush=True)
    print(f"  {plan['manual']}", flush=True)
    print(f"(The verified wheel is in {plan['workdir']})", flush=True)
    start_netdeck(plan)  # bring back whatever version is installed
    if plan.get("pause_on_error"):
        input("\nPress Enter to close this window.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
