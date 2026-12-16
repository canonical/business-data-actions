"""Loads the TOML test configuration. Relative paths are resolved against the config file."""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_POSTGRES_IMAGE = "postgres:16"
DEFAULT_TRINO_IMAGE = "trinodb/trino:484"
CATALOG_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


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

    raw_catalogs = require("catalogs")
    if not isinstance(raw_catalogs, dict) or not raw_catalogs:
        raise ValueError(f"{path}: 'catalogs' must contain at least one catalog")

    catalogs: dict[str, list[Path]] = {}
    for name, settings in raw_catalogs.items():
        if not CATALOG_NAME.match(name):
            raise ValueError(f"{path}: invalid catalog name '{name}'")
        fixtures = settings.get("fixtures", [])
        if isinstance(fixtures, str):
            fixtures = [fixtures]
        catalogs[name] = [resolve(f) for f in fixtures]

    schema = require("schema")
    if not isinstance(schema, str) or not CATALOG_NAME.fullmatch(schema):
        raise ValueError(f"{path}: invalid schema name '{schema}'")

    postgres_image = raw.get("postgres_image", DEFAULT_POSTGRES_IMAGE)
    if not isinstance(postgres_image, str) or not postgres_image.strip():
        raise ValueError(f"{path}: 'postgres_image' must be a non-empty string")
    trino_image = raw.get("trino_image", DEFAULT_TRINO_IMAGE)
    if not isinstance(trino_image, str) or not trino_image.strip():
        raise ValueError(f"{path}: 'trino_image' must be a non-empty string")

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
        schema=schema,
        catalogs=catalogs,
        dbt_setup=[cmd.split() for cmd in raw.get("dbt_setup", ["deps", "seed"])],
        postgres_image=postgres_image,
        trino_image=trino_image,
    )
