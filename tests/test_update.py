from __future__ import annotations

import hashlib

import pytest

from netdeck import update
from netdeck.update import UpdateError

TAG = "v0.2.0"
WHEEL = "netdeck-0.2.0-py3-none-any.whl"
PREFIX = f"https://github.com/SG303/netdeck/releases/download/{TAG}/"


def api_answer(**override) -> dict:
    data = {
        "tag_name": TAG,
        "assets": [
            {"name": WHEEL, "browser_download_url": PREFIX + WHEEL},
            {"name": "SHA256SUMS", "browser_download_url": PREFIX + "SHA256SUMS"},
        ],
    }
    data.update(override)
    return data


@pytest.mark.parametrize(
    ("candidate", "current", "newer"),
    [
        ("0.2.0", "0.1.0", True),
        ("v0.1.1", "0.1.0", True),
        ("0.10.0", "0.9.9", True),
        ("1.0.0", "0.99.99", True),
        ("0.1.0", "0.1.0", False),
        ("0.1.0", "0.2.0", False),
    ],
)
def test_version_comparison(candidate, current, newer):
    assert update.is_newer(candidate, current) is newer


@pytest.mark.parametrize("text", ["", "0.1", "0.1.0rc1", "1.2.3.4", "latest", "v 1.2.3"])
def test_invalid_versions_are_rejected(text):
    with pytest.raises(ValueError):
        update.parse_version(text)


def test_release_from_api_picks_wheel_and_sums():
    release = update.release_from_api(api_answer())
    assert release.version == "0.2.0"
    assert release.wheel_name == WHEEL
    assert release.wheel_url == PREFIX + WHEEL
    assert release.sums_url == PREFIX + "SHA256SUMS"


def test_release_without_sums_is_rejected():
    answer = api_answer()
    answer["assets"] = answer["assets"][:1]
    with pytest.raises(UpdateError):
        update.release_from_api(answer)


def test_release_assets_from_elsewhere_are_ignored():
    answer = api_answer()
    answer["assets"][0]["browser_download_url"] = "https://evil.example.com/" + WHEEL
    with pytest.raises(UpdateError):
        update.release_from_api(answer)


def test_release_with_odd_tag_is_rejected():
    with pytest.raises(UpdateError):
        update.release_from_api(api_answer(tag_name="nightly"))


def test_checksum_matches(tmp_path):
    wheel = tmp_path / WHEEL
    wheel.write_bytes(b"wheel content")
    digest = hashlib.sha256(b"wheel content").hexdigest()
    sums = f"{'0' * 64}  other.whl\n{digest}  {WHEEL}\n"
    update.verify_sha256(wheel, sums)
    update.verify_sha256(wheel, f"{digest.upper()} *{WHEEL}\n")  # binary-mode marker


def test_checksum_mismatch_is_rejected(tmp_path):
    wheel = tmp_path / WHEEL
    wheel.write_bytes(b"tampered")
    digest = hashlib.sha256(b"wheel content").hexdigest()
    with pytest.raises(UpdateError, match="does not match"):
        update.verify_sha256(wheel, f"{digest}  {WHEEL}\n")


def test_checksum_without_entry_is_rejected(tmp_path):
    wheel = tmp_path / WHEEL
    wheel.write_bytes(b"wheel content")
    with pytest.raises(UpdateError, match="no entry"):
        update.verify_sha256(wheel, f"{'a' * 64}  netdeck-0.1.0-py3-none-any.whl\n")
    with pytest.raises(UpdateError, match="no entry"):
        update.verify_sha256(wheel, f"not-a-hash  {WHEEL}\n")


def test_uv_on_path_wins(monkeypatch):
    monkeypatch.setattr(update.shutil, "which", lambda name: f"/bin/{name}")
    assert update.find_uv() == ["/bin/uv"]


def test_uv_falls_back_to_python_module(monkeypatch):
    monkeypatch.setattr(
        update.shutil, "which", lambda name: None if name == "uv" else f"/bin/{name}"
    )
    monkeypatch.setattr(update, "_succeeds", lambda cmd: cmd[0] == "/bin/python3")
    assert update.find_uv() == ["/bin/python3", "-m", "uv"]
    monkeypatch.setattr(update, "_succeeds", lambda cmd: False)
    assert update.find_uv() is None


def test_up_to_date_does_nothing(monkeypatch, cfg, capsys):
    release = update.release_from_api(api_answer())
    monkeypatch.setattr(update, "fetch_latest", lambda: release)
    monkeypatch.setattr(update, "installed_as_uv_tool", pytest.fail)
    assert update.run(cfg, "0.2.0", assume_yes=True) == 0
    assert "up to date" in capsys.readouterr().out


def test_update_needs_a_uv_tool_install(monkeypatch, cfg, capsys):
    release = update.release_from_api(api_answer())
    monkeypatch.setattr(update, "fetch_latest", lambda: release)
    monkeypatch.setattr(update, "installed_as_uv_tool", lambda: False)
    assert update.run(cfg, "0.1.0", assume_yes=True) == 1
    assert "uv tool install" in capsys.readouterr().out
