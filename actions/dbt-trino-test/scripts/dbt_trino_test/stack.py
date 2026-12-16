"""Trino + PostgreSQL containers. Every Trino catalog is a PostgreSQL database of the same name,
so DELETE and system.execute() behave as in production."""

import os
import sys
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path

from dbt_trino_test.config import CATALOG_NAME

CATALOG_PROPERTIES = """\
connector.name=postgresql
connection-url=jdbc:postgresql://postgres:5432/{name}
connection-user=postgres
"""


def write_catalogs(catalog_dir: Path, catalogs: list[str]) -> None:
    catalog_dir.mkdir(parents=True, exist_ok=True)
    for stale in catalog_dir.glob("*.properties"):
        stale.unlink()
    for name in catalogs:
        (catalog_dir / f"{name}.properties").write_text(CATALOG_PROPERTIES.format(name=name))


class Stack:
    def __init__(
        self,
        catalogs: list[str],
        catalog_dir: Path,
        postgres_image: str,
        trino_image: str,
        keep: bool = False,
    ):
        if not catalogs:
            raise ValueError("at least one catalog must be configured")
        if len(catalogs) != len(set(catalogs)):
            raise ValueError("catalog names must be unique")
        for name in catalogs:
            if not CATALOG_NAME.fullmatch(name):
                raise ValueError(f"invalid catalog name '{name}'")
        for label, image in (("PostgreSQL", postgres_image), ("Trino", trino_image)):
            if not isinstance(image, str) or not image.strip():
                raise ValueError(f"{label} image must be a non-empty string")

        # Ryuk reaps containers when this process exits, so it must be off for --keep.
        # testcontainers reads this setting at import time.
        if keep:
            os.environ["TESTCONTAINERS_RYUK_DISABLED"] = "true"
        write_catalogs(catalog_dir, catalogs)
        self.catalogs = catalogs
        self.catalog_dir = catalog_dir
        self.postgres_image = postgres_image
        self.trino_image = trino_image
        self.keep = keep
        self.trino_port: int | None = None
        self._resources = ExitStack()
        self.network = None
        self.postgres = None
        self.trino = None

    def __enter__(self) -> "Stack":
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.stop()
        return False

    def start(self) -> None:
        if self.network is not None:
            raise RuntimeError("stack has already been started")

        from testcontainers.community.postgres import PostgresContainer
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.network import Network
        from testcontainers.core.wait_strategies import LogMessageWaitStrategy

        try:
            self.network = Network()
            self._resources.callback(self._cleanup, "Docker network", self.network.remove)
            self.network.create()

            self.postgres = (
                PostgresContainer(self.postgres_image, username="postgres", dbname="postgres")
                .with_env("POSTGRES_HOST_AUTH_METHOD", "trust")
                .with_network(self.network)
                .with_network_aliases("postgres")
            )
            self._resources.callback(self._cleanup, "PostgreSQL container", self.postgres.stop)
            self.postgres.start()
            for database in self.catalogs:
                self.psql("postgres", f'create database "{database}"')

            self.trino = (
                DockerContainer(self.trino_image)
                .with_exposed_ports(8080)
                .with_network(self.network)
                .with_volume_mapping(str(self.catalog_dir), "/etc/trino/catalog", "ro")
                .waiting_for(LogMessageWaitStrategy("SERVER STARTED").with_startup_timeout(180))
            )
            self._resources.callback(self._cleanup, "Trino container", self.trino.stop)
            self.trino.start()
            self.trino_port = int(self.trino.get_exposed_port(8080))
        except BaseException:
            self._cleanup_resources()
            raise

    def stop(self) -> None:
        if self.keep:
            if self.trino is not None and self.postgres is not None:
                postgres_name = self.postgres.get_wrapped_container().name
                trino_name = self.trino.get_wrapped_container().name
                print(
                    f"Containers left running: postgres={postgres_name}, "
                    f"trino={trino_name} (localhost:{self.trino_port})"
                )
            self._resources.pop_all()
            self._resources = ExitStack()
            return
        self._cleanup_resources()

    def _cleanup_resources(self) -> None:
        resources = self._resources
        self._resources = ExitStack()
        resources.close()

    @staticmethod
    def _cleanup(label: str, callback: Callable[[], object]) -> None:
        try:
            callback()
        except Exception as error:
            print(f"Warning: failed to clean up {label}: {error}", file=sys.stderr)

    def psql(self, database: str, sql: str, quiet: bool = True) -> str:
        cmd = ["psql", "-At", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database, "-c", sql]
        if quiet:
            cmd.insert(1, "-q")
        result = self.postgres.get_wrapped_container().exec_run(cmd)
        output = result.output.decode().strip()
        if result.exit_code != 0:
            raise RuntimeError(f"psql failed on {database}: {sql}\n{output}")
        return output
