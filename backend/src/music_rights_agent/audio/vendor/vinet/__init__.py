"""Discogs-VINet (inference only), vendored: see README.md in this folder for the pinned commit,
the license and the changes. Third-party code: ruff skips it (pyproject.toml)."""

from .cqtnet import CQTNet

__all__ = ["CQTNet"]
