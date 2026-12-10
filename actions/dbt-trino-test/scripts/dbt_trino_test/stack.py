"""Trino + PostgreSQL containers. Every Trino catalog is a PostgreSQL database of the same name,
so DELETE and system.execute() behave as in production."""

import os
from pathlib import Path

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
        # Ryuk reaps containers when this process exits, so it must be off for --keep.
        # testcontainers reads this setting at import time.
        if keep:
            os.environ["TESTCONTAINERS_RYUK_DISABLED"] = "true"
        from testcontainers.community.postgres import PostgresContainer
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.network import Network
        from testcontainers.core.wait_strategies import LogMessageWaitStrategy

        write_catalogs(catalog_dir, catalogs)
        self.catalogs = catalogs
        self.keep = keep
        self.trino_port: int | None = None
        self.network = Network().create()
        self.postgres = (
            PostgresContainer(postgres_image, username="postgres", dbname="postgres")
            .with_env("POSTGRES_HOST_AUTH_METHOD", "trust")
            .with_network(self.network)
            .with_network_aliases("postgres")
        )
        self.trino = (
            DockerContainer(trino_image)
            .with_exposed_ports(8080)
            .with_network(self.network)
            .with_volume_mapping(str(catalog_dir), "/etc/trino/catalog", "ro")
            .waiting_for(LogMessageWaitStrategy("SERVER STARTED").with_startup_timeout(180))
        )

    def start(self) -> None:
        self.postgres.start()
        for database in self.catalogs:
            self.psql("postgres", f'create database "{database}"')
        self.trino.start()
        self.trino_port = int(self.trino.get_exposed_port(8080))

    def stop(self) -> None:
        if self.keep:
            print(
                "Containers left running: "
                f"postgres={self.postgres.get_wrapped_container().name}, "
                f"trino={self.trino.get_wrapped_container().name} (localhost:{self.trino_port})"
            )
            return
        for container in (self.trino, self.postgres):
            try:
                container.stop()
            except Exception:
                pass
        try:
            self.network.remove()
        except Exception:
            pass

    def psql(self, database: str, sql: str, quiet: bool = True) -> str:
        cmd = ["psql", "-At", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database, "-c", sql]
        if quiet:
            cmd.insert(1, "-q")
        result = self.postgres.get_wrapped_container().exec_run(cmd)
        output = result.output.decode().strip()
        if result.exit_code != 0:
            raise RuntimeError(f"psql failed on {database}: {sql}\n{output}")
        return output
