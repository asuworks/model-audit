"""The repo's llm_config.toml, and variants of it for one test."""

import json
import tomllib
from pathlib import Path

from model_audit.config import Config

CONFIG_TOML = Path(__file__).resolve().parents[1] / "llm_config.toml"


def toml(table: dict, prefix: str = "") -> str:
    """Nested tables of plain values as TOML."""
    plain = {key: value for key, value in table.items() if not isinstance(value, dict)}
    lines = [f"{key} = {json.dumps(value)}" for key, value in plain.items()]
    if prefix and lines:
        lines.insert(0, f"[{prefix}]")
    for key, value in table.items():
        if isinstance(value, dict):
            lines.append(toml(value, f"{prefix}.{key}" if prefix else key))
    return "\n".join(lines) + "\n"


def merged(base: dict, changes: dict) -> dict:
    return base | {
        key: merged(base.get(key, {}), value) if isinstance(value, dict) else value
        for key, value in changes.items()
    }


def config_text(changes: dict | None = None) -> str:
    """llm_config.toml with values changed, such as {"steps": {"check_claim": {"calls": 2}}}."""
    return toml(merged(tomllib.loads(CONFIG_TOML.read_text()), changes or {}))


def config(changes: dict | None = None) -> Config:
    return Config.of(config_text(changes))
