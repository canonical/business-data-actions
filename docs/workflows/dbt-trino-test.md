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

Put these next to the dbt project, by default in `e2e_test/`:

| File | Contents |
|------|----------|
| `dbt-trino-test.toml` | Catalogs, fixtures, dbt profile name and target schema |
| `fixtures.sql` | Source tables and rows, loaded into one or more catalogs |
| `scenarios.py` | The checks, as `test_*` functions |

The Trino catalog files and `profiles.yml` are generated at run time.

### Configuration

```toml
profile = "example"            # profile name from dbt_project.yml
target_catalog = "example_dev" # catalog dbt writes to
schema = "analytics"           # target schema; created if missing

[catalogs.example_raw]
fixtures = "fixtures.sql"      # a path or a list of paths

[catalogs.example_dev]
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

You must configure at least one catalog. Catalog and schema names must start with a lowercase
letter, contain only lowercase letters, digits and underscores, and be at most 63 characters long.
Container image names must not be empty.

Relative paths are resolved against the directory of the config file. Fixtures are plain
PostgreSQL SQL and must create their own schemas.

### Scenarios

`scenarios.py` defines one function per scenario. To write one, see
[Write dbt-trino-test scenarios](dbt-trino-test-scenarios.md).

- Every function whose name starts with `test_` is a scenario. Scenarios run in the order they
  are defined, against the same databases, and are numbered in the output.
- The first line of the docstring is the scenario's heading. Without a docstring, the heading
  comes from the function name.
- Each scenario receives a `dbt_trino_test.Runner`.
- An optional `setup(runner)` function runs once, after the fixtures are loaded and `dbt_setup`
  has run.
- If a scenario raises an exception, including a failed `assert`, it counts as one failed check
  and the next scenario runs.

| `Runner` method | Description |
|-----------------|-------------|
| `dbt(*args)` | Runs dbt in the project; returns `True` on success |
| `sql(catalog, sql)` | Runs statements in the PostgreSQL database behind `catalog` |
| `query(catalog, sql)` | Returns the unaligned output of a query, as a string |
| `table_checksum(catalog, table)` | Order-independent checksum of a table, to assert it did not change |
| `assert_eq(description, actual, expected)` | Records a check |
| `expect_dbt_success(description, *args)` | Runs dbt and records a check that it succeeds |
| `expect_dbt_failure(description, message, *args)` | Runs dbt and records a check that it fails with `message` in its output |
| `section(title)` | Prints an extra heading inside a scenario |

`dbt_log` is the path of the last dbt command's output.

## Usage

```yaml
on:
  pull_request:

permissions: {}

jobs:
  dbt-trino-test:
    uses: canonical/business-data-actions/.github/workflows/dbt-trino-test.yaml@<sha> # vX.Y.Z
    with:
      working-directory: my-dbt-project
      config: e2e_test/dbt-trino-test.toml
      install-command: pipx install poetry && poetry install
      run-prefix: poetry run
```

| Input | Default | Description |
|-------|---------|-------------|
| `config` | `e2e_test/dbt-trino-test.toml` | Config path, relative to `working-directory` |
| `working-directory` | `.` | Directory to run from |
| `python-version` | `3.12` | Python version; 3.12 or later |
| `install-command` | `python -m pip install "dbt-core==1.12.8" "dbt-trino==1.12.0"` | Installs the tested dbt versions and the project's dependencies |
| `run-prefix` | empty | Prefix for commands in the dbt environment, such as `poetry run` |
| `artifact-name` | `dbt-trino-test` | Artifact with the `target_dir` contents, uploaded on failure |

The default dbt versions match the self-test and are bumped deliberately as a pair. Override
`install-command` if your project requires different versions or manages its own dependencies.

## Running locally

Requires docker and Python 3.12 or later, in an environment that has dbt-trino:

```shell
pip install "git+https://github.com/canonical/business-data-actions@<sha>#subdirectory=actions/dbt-trino-test"
dbt-trino-test --config e2e_test/dbt-trino-test.toml [--keep]
```

`--keep` leaves the containers running and prints the Trino port.
