"""Loads the TOML test configuration. Relative paths are resolved against the config file."""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_POSTGRES_IMAGE = "postgres:16"
DEFAULT_TRINO_IMAGE = "trinodb/trino:484"
CATALOG_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass
class Config:
    config_dir: Path
    project_dir: Path
    target_dir: Path
    scenarios: Path
    profile: str
    target_catalog: str
    schema: str
    catalogs: dict[str, list[Path]]
    dbt_setup: list[list[str]] = field(default_factory=list)
    postgres_image: str = DEFAULT_POSTGRES_IMAGE
    trino_image: str = DEFAULT_TRINO_IMAGE


def load(path: Path) -> Config:
    path = path.resolve()
    raw = tomllib.loads(path.read_text())
    base = path.parent

    def resolve(value: str) -> Path:
        return (base / value).resolve()

    def require(key: str) -> str:
        if key not in raw:
            raise ValueError(f"{path}: missing required key '{key}'")
        return raw[key]

    catalogs: dict[str, list[Path]] = {}
    for name, settings in require("catalogs").items():
        if not CATALOG_NAME.match(name):
            raise ValueError(f"{path}: invalid catalog name '{name}'")
        fixtures = settings.get("fixtures", [])
        if isinstance(fixtures, str):
            fixtures = [fixtures]
        catalogs[name] = [resolve(f) for f in fixtures]

    target_catalog = require("target_catalog")
    if target_catalog not in catalogs:
        raise ValueError(f"{path}: target_catalog '{target_catalog}' is not in [catalogs]")

    return Config(
        config_dir=base,
        project_dir=resolve(raw.get("project_dir", "..")),
        target_dir=resolve(raw.get("target_dir", "target")),
        scenarios=resolve(raw.get("scenarios", "scenarios.py")),
        profile=require("profile"),
        target_catalog=target_catalog,
        schema=require("schema"),
        catalogs=catalogs,
        dbt_setup=[cmd.split() for cmd in raw.get("dbt_setup", ["deps", "seed"])],
        postgres_image=raw.get("postgres_image", DEFAULT_POSTGRES_IMAGE),
        trino_image=raw.get("trino_image", DEFAULT_TRINO_IMAGE),
    )
