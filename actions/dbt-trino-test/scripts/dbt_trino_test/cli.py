"""dbt-trino-test command line entry point.

Usage:  dbt-trino-test [--config PATH] [--keep]

Starts Trino + PostgreSQL, creates one database per configured catalog, loads the fixtures,
writes a dbt profile, runs the setup dbt commands, then calls `scenarios(runner)` from the
configured scenarios module. Requires docker and dbt-trino on PATH.
"""

import argparse
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from dbt_trino_test import config as config_module
from dbt_trino_test.runner import Runner
from dbt_trino_test.stack import Stack


def load_scenarios(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("dbt_trino_test_scenarios", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load scenarios from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, "scenarios", None)):
        raise ValueError(f"{path} must define scenarios(runner)")
    return module


def setup(runner: Runner) -> None:
    config = runner.config
    for catalog, fixtures in config.catalogs.items():
        for fixture in fixtures:
            runner.sql(catalog, fixture.read_text())
    runner.sql(config.target_catalog, f'create schema if not exists "{config.schema}"')
    runner.write_profile()
    for command in config.dbt_setup:
        if not runner.dbt(*command):
            print(runner.dbt_log.read_text())
            raise RuntimeError(f"dbt {' '.join(command)} failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("e2e_test/dbt-trino-test.toml"),
        help="test configuration file (default: %(default)s)",
    )
    parser.add_argument(
        "--keep", action="store_true", help="leave the containers running afterwards"
    )
    parser.add_argument(
        "--print-target-dir",
        action="store_true",
        help="print the resolved output directory and exit",
    )
    args = parser.parse_args()

    config = config_module.load(args.config)
    if args.print_target_dir:
        print(config.target_dir)
        return 0
    scenarios = load_scenarios(config.scenarios)
    config.target_dir.mkdir(parents=True, exist_ok=True)

    print("Starting local Trino + PostgreSQL...")
    stack = Stack(
        catalogs=list(config.catalogs),
        catalog_dir=config.target_dir / "trino" / "catalog",
        postgres_image=config.postgres_image,
        trino_image=config.trino_image,
        keep=args.keep,
    )
    runner = Runner(stack, config)
    try:
        stack.start()
        setup(runner)
        if callable(getattr(scenarios, "setup", None)):
            scenarios.setup(runner)
        scenarios.scenarios(runner)
    finally:
        stack.stop()

    print()
    if runner.failures:
        print(f"{runner.failures} check(s) failed. Last dbt output: {runner.dbt_log}")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
