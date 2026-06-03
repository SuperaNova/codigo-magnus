"""Load pipeline configuration from config.yaml (falling back to the example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config.yaml"
EXAMPLE_CONFIG = REPO_ROOT / "config.example.yaml"


@dataclass
class Config:
    raw: dict[str, Any]

    @property
    def engine(self) -> str:
        # Env var wins, then config file, then a safe default.
        return os.environ.get("STUDYGEN_ENGINE", self.raw.get("engine", "ollama"))

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name, {}) or {})

    @property
    def generation(self) -> dict[str, Any]:
        return self.section("generation")


def load_config(path: Path | None = None) -> Config:
    p = path or (DEFAULT_CONFIG if DEFAULT_CONFIG.exists() else EXAMPLE_CONFIG)
    data = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    return Config(raw=data or {})
