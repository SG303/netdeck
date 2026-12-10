"""netdeck: a personal network-engineering cockpit."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("netdeck")
except PackageNotFoundError:  # pragma: no cover - running from a source tree
    __version__ = "0.0.0"
