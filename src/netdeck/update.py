"""`netdeck update`: install the latest release from GitHub.

This is netdeck's only outgoing request, and it happens only when the user
runs the command; the running app stays offline. The wheel is checked against
the release's SHA256SUMS, then a helper process outside the uv tool
environment installs it (see update_helper.py) and starts netdeck again.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from netdeck import lifecycle
from netdeck.config import Config

REPO = "SG303/netdeck"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
TIMEOUT_S = 30
MAX_WHEEL_BYTES = 50_000_000
MAX_TEXT_BYTES = 1_000_000

_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


class UpdateError(RuntimeError):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    wheel_name: str
    wheel_url: str
    sums_url: str


def parse_version(text: str) -> tuple[int, int, int]:
    """Parse `X.Y.Z` or `vX.Y.Z` (releases never use pre-release suffixes)."""
    match = _VERSION.fullmatch(text.strip())
    if not match:
        raise ValueError(f"Not a release version: {text!r}")
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def is_newer(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


def release_from_api(data: dict) -> Release:
    """Pick the wheel and SHA256SUMS out of a GitHub "latest release" response."""
    tag = data.get("tag_name")
    if not isinstance(tag, str):
        raise UpdateError("The release has no tag")
    try:
        version = ".".join(str(part) for part in parse_version(tag))
    except ValueError as exc:
        raise UpdateError(str(exc)) from exc
    wheel_name = f"netdeck-{version}-py3-none-any.whl"
    prefix = f"{DOWNLOAD_PREFIX}{tag}/"
    urls = {}
    for asset in data.get("assets") or []:
        name, url = asset.get("name"), asset.get("browser_download_url")
        if name in (wheel_name, "SHA256SUMS") and url == f"{prefix}{name}":
            urls[name] = url
    if wheel_name not in urls or "SHA256SUMS" not in urls:
        raise UpdateError(f"Release {tag} has no {wheel_name} and SHA256SUMS")
    return Release(version, wheel_name, urls[wheel_name], urls["SHA256SUMS"])


def _get(url: str, max_bytes: int, accept: str = "*/*") -> bytes:
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": "netdeck-updater"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = response.read(max_bytes + 1)
    except (urllib.error.URLError, OSError) as exc:
        raise UpdateError(f"Download of {url} failed: {exc}") from exc
    if len(data) > max_bytes:
        raise UpdateError(f"{url} is larger than expected")
    return data


def fetch_latest() -> Release:
    raw = _get(API_URL, MAX_TEXT_BYTES, accept="application/vnd.github+json")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise UpdateError("GitHub sent an unreadable answer") from exc
    if not isinstance(data, dict):
        raise UpdateError("GitHub sent an unexpected answer")
    return release_from_api(data)


def expected_sha256(sums: str, filename: str) -> str:
    """The hash for a file from `sha256sum` output (`<hash>  <name>`)."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == filename:
            digest = parts[0].lower()
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                return digest
    raise UpdateError(f"SHA256SUMS has no entry for {filename}")


def verify_sha256(path: Path, sums: str) -> None:
    expected = expected_sha256(sums, path.name)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise UpdateError(f"{path.name} does not match SHA256SUMS; not installing it")


def installed_as_uv_tool() -> bool:
    """True when netdeck runs from an environment made by `uv tool install`."""
    return (Path(sys.prefix) / "uv-receipt.toml").is_file()


def find_uv() -> list[str] | None:
    """`uv` on PATH, else `python -m uv` (uv installed with pip)."""
    uv = shutil.which("uv")
    if uv:
        return [uv]
    for name in ("python", "python3"):
        python = shutil.which(name)
        if python and _succeeds([python, "-m", "uv", "--version"]):
            return [python, "-m", "uv"]
    return None


def _succeeds(command: list[str]) -> bool:
    try:
        return subprocess.run(command, capture_output=True, timeout=30).returncode == 0
    except OSError, subprocess.TimeoutExpired:
        return False


def _confirm(question: str) -> bool:
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes", "j", "ja")


def spawn_helper(plan: dict, workdir: Path) -> None:
    """Start the install step outside the uv tool environment (update_helper.py)."""
    helper = workdir / "update_helper.py"
    shutil.copyfile(Path(__file__).with_name("update_helper.py"), helper)
    plan_path = workdir / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    python = getattr(sys, "_base_executable", "") or sys.executable
    kwargs: dict = {"close_fds": True}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
    subprocess.Popen([python, "-I", str(helper), str(plan_path)], **kwargs)


def run(cfg: Config, current: str, assume_yes: bool) -> int:
    print("Checking for a new netdeck release ...")
    try:
        release = fetch_latest()
    except UpdateError as exc:
        print(f"Update check failed: {exc}")
        return 1
    print(f"Installed: {current}\nLatest:    {release.version}")
    if not is_newer(release.version, current):
        print("netdeck is up to date.")
        return 0
    manual = f"uv tool install --force {release.wheel_url}"
    if not installed_as_uv_tool():
        print("This netdeck was not installed with `uv tool install`; update it by hand.")
        return 1
    uv = find_uv()
    if uv is None:
        print("uv was found neither on PATH nor as `python -m uv`. Install the update by hand:")
        print(f"  {manual}")
        return 1
    if not assume_yes and not _confirm(
        f"Update to {release.version} now? netdeck stops for about a minute; "
        "running ping sessions resume with a gap."
    ):
        print("Not updated.")
        return 0

    workdir = Path(tempfile.mkdtemp(prefix="netdeck-update-"))
    try:
        print(f"Downloading {release.wheel_name} ...")
        wheel = workdir / release.wheel_name
        wheel.write_bytes(_get(release.wheel_url, MAX_WHEEL_BYTES))
        sums = _get(release.sums_url, MAX_TEXT_BYTES).decode("utf-8", "replace")
        verify_sha256(wheel, sums)
        print("Checksum OK.")
        if lifecycle.stop_server(cfg.data_dir):
            print("netdeck stopped.")
    except (UpdateError, lifecycle.StopError) as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        print(f"Update failed: {exc}")
        return 1

    plan = {
        "version": release.version,
        "parent_pid": os.getpid(),
        "wheel": str(wheel),
        "uv": uv,
        "launch": [
            lifecycle._python_no_console(),
            "-m",
            "netdeck",
            "--data-dir",
            str(cfg.data_dir),
        ],
        "manual": manual,
        "workdir": str(workdir),
        "pause_on_error": sys.platform == "win32",
    }
    spawn_helper(plan, workdir)
    if sys.platform == "win32":
        print("Installing in a separate window; netdeck opens when it is done.")
    else:
        print("Installing in the background; netdeck opens when it is done.")
    return 0
