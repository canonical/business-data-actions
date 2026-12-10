# Write dbt-trino-test scenarios

This guide shows how to write `scenarios.py` for
[dbt-trino-test](dbt-trino-test.md): the checks that run against your dbt project once the test
stack is up. It uses the example project in
[tests/dbt-trino-test](../../tests/dbt-trino-test). That project has one incremental model,
`orders`, which reads `app.orders` from the `example_raw` catalog and writes
`analytics.orders` in `example_dev`.

You need a working `e2e_test/dbt-trino-test.toml` and fixtures first; see
[Configuration](dbt-trino-test.md#configuration).

## How scenarios run

Before the first scenario runs, the databases contain only your fixtures, and `dbt_setup`
(`deps` and `seed` by default) has already run. dbt-trino-test then runs every `test_*`
function in `scenarios.py`, in the order they are defined.

All scenarios share the same databases and are not reset in between, so each scenario starts
from whatever the previous one left behind. This is deliberate: it lets you test incremental
runs step by step. It also means the order of the functions matters, and running a scenario on
its own is not supported.

## 1. Plan the story

List the situations you want to cover as a sequence, each building on the last. For an
incremental model, a typical sequence is:

1. A full build from the fixtures.
2. An incremental run after new or changed source data.
3. An incremental run with bad source data that should be rejected.
4. Recovery once the bad data is fixed.

Each step becomes one `test_*` function.

## 2. Write one function per scenario

Each scenario follows the same pattern: change the source data, run dbt, check the result.

```python
from dbt_trino_test import Runner

RAW = "example_raw"
DEV = "example_dev"


def test_full_build(r: Runner) -> None:
    """Full build loads every source record"""
    r.expect_dbt_success("dbt build succeeds", "build", "--full-refresh")
    r.assert_eq(
        "orders loaded",
        r.query(DEV, "select count(*) || '/' || sum(amount) from analytics.orders"),
        "2/30.00",
    )


def test_incremental_append(r: Runner) -> None:
    """Incremental run appends a new record"""
    r.sql(RAW, "insert into app.orders values ('o3', 5.00, '2026-02-01')")
    r.expect_dbt_success("dbt build succeeds", "build")
    r.assert_eq(
        "record appended",
        r.query(DEV, "select count(*) || '/' || sum(amount) from analytics.orders"),
        "3/35.00",
    )
```

- **Name and docstring:** the first docstring line is printed as the scenario heading, so write it
  as a sentence that says what should happen.
- **Changing source data:** `r.sql()` runs plain PostgreSQL directly on the database behind a
  catalog, not through Trino. Use it for anything the source system could do: inserts,
  updates, deletes, `alter table`.
- **Running dbt:** pass dbt arguments exactly as on the command line. Use `--select` to keep
  each run limited to the models the scenario is about.

## 3. Check the results

| To check that... | Use |
|------------------|-----|
| dbt succeeds | `r.expect_dbt_success(description, *args)` |
| dbt fails with a specific error | `r.expect_dbt_failure(description, message, *args)` |
| a query returns a value | `r.assert_eq(description, r.query(catalog, sql), expected)` |
| a table did not change | compare `r.table_checksum(catalog, table)` before and after |

`r.query()` returns the output as a string, as `psql` prints it, so compare against strings
like `"3"`, `"t"` or `"200.00"`.

To check several numbers at once, concatenate them in SQL. One check then shows every value when
it fails:

```python
r.query(DEV, "select count(*) || '/' || count(distinct id) from analytics.orders")  # "3/3"
```

For `expect_dbt_failure`, pick a message that only your expected failure produces, such as the
text of a custom `exceptions.raise_compiler_error` or a test name with its result
(`"FAIL 1 unique_orders_id"`). A generic message such as `"ERROR"` also matches unrelated
failures.

The `r.*` checks record a failure and carry on, so one scenario can report several failed
checks. A plain `assert` also works, but it stops the scenario at that line and only shows the
message you give it.

## 4. Move repeated steps into helpers

Any function whose name doesn't start with `test_` is an ordinary helper. Use helpers to give
recurring steps a name and keep scenarios short:

```python
def orders_summary(r: Runner) -> str:
    """`rows/total amount` in the orders model."""
    return r.query(DEV, "select count(*) || '/' || sum(amount) from analytics.orders")


def expect_model_unchanged(r: Runner, message: str, *dbt_args: str) -> None:
    before = r.table_checksum(DEV, "analytics.orders")
    r.expect_dbt_failure("dbt build fails", message, "build", *dbt_args)
    r.assert_eq("model unchanged", r.table_checksum(DEV, "analytics.orders"), before)
```

Functions imported into `scenarios.py` are never collected as scenarios, even if their names
start with `test_`.

## 5. Run and debug

From the dbt project directory, in an environment that has dbt-trino and dbt-trino-test:

```bash
dbt-trino-test --config e2e_test/dbt-trino-test.toml
```

The output lists each scenario and check:

```text
1. Full build loads every source record
  PASS: dbt build succeeds
  PASS: orders loaded
2. Incremental run appends a new record
  PASS: dbt build succeeds
  FAIL: record appended (expected '3/35.00', got '2/30.00')
```

When a dbt check fails, the matching error lines are printed under it. Everything the last dbt
command printed is in `e2e_test/target/dbt_output.log`, and the dbt `target/` and logs are in
`e2e_test/target/`. In CI, that directory is uploaded as an artifact when the run fails.

To look at the databases after a run, add `--keep`. The containers stay up, and the Trino port
is printed at the end, so you can connect with any Trino client on `localhost:<port>`. Stop the
containers with `docker stop` when you're done.

See [tests/dbt-trino-test/e2e_test/scenarios.py](../../tests/dbt-trino-test/e2e_test/scenarios.py)
for the complete example.
