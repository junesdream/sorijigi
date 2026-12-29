"""SONICS SpecTTTra (inference only), vendored: see README.md in this folder for the pinned
commit, the license and the changes. Third-party code: ruff skips it (pyproject.toml)."""

from .model import AudioClassifier, from_config

__all__ = ["AudioClassifier", "from_config"]
