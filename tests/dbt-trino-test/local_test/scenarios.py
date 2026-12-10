"""Scenarios for the dbt-trino-test self-test."""

from dbt_trino_test import Runner


def summary(r: Runner) -> str:
    return r.query("example_dev", "select count(*) || '/' || sum(amount) from analytics.orders")


def scenarios(r: Runner) -> None:
    r.section("1. Full build")
    r.expect_dbt_success("dbt build succeeds", "build", "--full-refresh")
    r.assert_eq("orders loaded", summary(r), "2/30.00")

    r.section("2. Incremental run appends a new record")
    r.sql("example_raw", "insert into app.orders values ('o3', 5.00, '2026-02-01')")
    r.expect_dbt_success("dbt build succeeds", "build")
    r.assert_eq("record appended", summary(r), "3/35.00")

    r.section("3. A re-sent record fails the unique test")
    r.sql("example_raw", "update app.orders set updated_at = '2026-03-01' where id = 'o1'")
    r.expect_dbt_failure("dbt build fails", "FAIL 1 unique_orders_id", "build")
