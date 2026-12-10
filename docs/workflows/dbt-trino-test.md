# dbt-trino-test

Runs end-to-end scenarios for a dbt project against a throwaway Trino + PostgreSQL stack started
with [testcontainers](https://testcontainers.com/). Each configured Trino catalog is backed by a
PostgreSQL database of the same name, so `DELETE`, `MERGE` restrictions and `system.execute()`
behave as with the PostgreSQL connector in production. Nothing connects to real data.

The same tool runs locally and in CI:

- the [`dbt-trino-test` reusable workflow](../../.github/workflows/dbt-trino-test.yaml) checks
  out the caller, installs its dependencies and runs the scenarios;
- the [`dbt-trino-test` composite action](../actions/dbt-trino-test.md) runs the scenarios as a
  step in an existing job;
- the `dbt-trino-test` command runs them on a developer machine.

## What the consumer provides

Put these next to the dbt project, by default in `local_test/`:

| File | Contents |
|------|----------|
| `dbt-trino-test.toml` | Catalogs, fixtures, dbt profile name and target schema |
| `fixtures.sql` | Source tables and rows, loaded into one or more catalogs |
| `scenarios.py` | The checks, as a `scenarios(runner)` function |

The Trino catalog files and `profiles.yml` are generated at run time.

### Configuration

```toml
profile = "salesforce"                 # profile name from dbt_project.yml
target_catalog = "salesforce_developer" # catalog dbt writes to
schema = "canonical"                    # target schema; created if missing

[catalogs.salesforce_restricted]
fixtures = "fixtures.sql"               # a path or a list of paths

[catalogs.salesforce_developer]
```

| Key | Default | Description |
|-----|---------|-------------|
| `profile` | required | dbt profile name written to the generated `profiles.yml` |
| `target_catalog` | required | Catalog in the profile; must be one of `[catalogs]` |
| `schema` | required | Schema in the profile |
| `catalogs.<name>.fixtures` | none | SQL files run, in order, in that catalog's PostgreSQL database |
| `project_dir` | `..` | dbt project directory |
| `scenarios` | `scenarios.py` | Scenarios module |
| `target_dir` | `target` | Output directory: dbt target, logs, generated profile and catalogs |
| `dbt_setup` | `["deps", "seed"]` | dbt commands run before the scenarios |
| `postgres_image` | `postgres:16` | PostgreSQL image |
| `trino_image` | `trinodb/trino:484` | Trino image |

Relative paths are resolved against the directory of the config file. Fixtures are plain
PostgreSQL SQL and must create their own schemas.

### Scenarios

`scenarios.py` must define `scenarios(runner)`, and may define `setup(runner)`, which runs after
fixtures are loaded and `dbt_setup` has run. `runner` is a `dbt_trino_test.Runner`:

| Method | Description |
|--------|-------------|
| `section(title)` | Prints a heading |
| `dbt(*args)` | Runs dbt in the project; returns `True` on success |
| `sql(catalog, sql)` | Runs statements in the PostgreSQL database behind `catalog` |
| `query(catalog, sql)` | Returns the unaligned output of a query |
| `table_checksum(catalog, table)` | Order-independent checksum of a table, to assert it did not change |
| `assert_eq(description, actual, expected)` | Records a check |
| `expect_dbt_success(description, *args)` | Runs dbt and records a check that it succeeds |
| `expect_dbt_failure(description, message, *args)` | Runs dbt and records a check that it fails with `message` in its output |

```python
from dbt_trino_test import Runner


def scenarios(r: Runner) -> None:
    r.section("1. Full build")
    r.expect_dbt_success("dbt build succeeds", "build", "--full-refresh")
    r.assert_eq(
        "orders loaded", r.query("example_dev", "select count(*) from analytics.orders"), "2"
    )
```

[tests/dbt-trino-test](../../tests/dbt-trino-test) is a complete example.

## Usage

```yaml
on:
  pull_request:

permissions: {}

jobs:
  dbt-trino-test:
    uses: canonical/business-data-actions/.github/workflows/dbt-trino-test.yaml@<sha> # vX.Y.Z
    with:
      working-directory: salesforce
      config: local_test/dbt-trino-test.toml
      install-command: pipx install poetry && poetry install
      run-prefix: poetry run
```

| Input | Default | Description |
|-------|---------|-------------|
| `config` | `local_test/dbt-trino-test.toml` | Config path, relative to `working-directory` |
| `working-directory` | `.` | Directory to run from |
| `python-version` | `3.12` | Python version; 3.11 or later |
| `install-command` | `python -m pip install dbt-trino` | Installs dbt-trino and the project's dependencies |
| `run-prefix` | empty | Prefix for commands in the dbt environment, such as `poetry run` |
| `artifact-name` | `dbt-trino-test` | Artifact with the dbt target directory, uploaded on failure |

The artifact assumes the default `target_dir`.

## Running locally

Requires docker and Python 3.11 or later, in an environment that has dbt-trino:

```shell
pip install "git+https://github.com/canonical/business-data-actions@<sha>#subdirectory=actions/dbt-trino-test"
dbt-trino-test --config local_test/dbt-trino-test.toml [--keep]
```

`--keep` leaves the containers running and prints the Trino port.

## Migrating salesforce/local_test in dbt-integrations

1. In `pyproject.toml`, replace `testcontainers` with `dbt-trino-test` from this repository,
   pinned by SHA (it requires Python 3.11 or later; the project currently allows 3.10).
2. Add `local_test/dbt-trino-test.toml` with `profile = "salesforce"`,
   `target_catalog = "salesforce_developer"`, `schema = "canonical"`, and the catalogs
   `salesforce_restricted` (with `fixtures.sql`) and `salesforce_developer`.
3. Move `scenarios()` from `run.py` to `local_test/scenarios.py`. Replace
   `r.source_sql(...)` with `r.sql("salesforce_restricted", ...)`, `r.mart_query(...)` with
   `r.query("salesforce_developer", ...)` and `print(...)` headings with `r.section(...)`. Keep
   `campaign_snapshot` (now `r.table_checksum(...)`) and `campaign_summary` as module functions.
4. Delete `run.py`, `profiles.yml` and `trino/catalog/`. Keep `fixtures.sql` unchanged. The
   `canonical` schema in `salesforce_developer` is now created from `schema`.
5. Replace the local test steps in `.github/workflows/ci.yaml` with a job that calls this
   workflow, or with the composite action inside the existing matrix job.
