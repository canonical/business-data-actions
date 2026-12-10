"""Scenarios for the dbt-trino-test self-test.

Every `test_*` function runs in the order it is defined, against the same databases, so each
scenario starts from the state the previous one left behind.
"""

from dbt_trino_test import Runner

RAW = "example_raw"
DEV = "example_dev"


def orders_summary(r: Runner) -> str:
    return r.query(DEV, "select count(*) || '/' || sum(amount) from analytics.orders")


def test_full_build(r: Runner) -> None:
    """Full build loads every source record"""
    r.expect_dbt_success("dbt build succeeds", "build", "--full-refresh")
    r.assert_eq("orders loaded", orders_summary(r), "2/30.00")


def test_incremental_append(r: Runner) -> None:
    """Incremental run appends a new record"""
    r.sql(RAW, "insert into app.orders values ('o3', 5.00, '2026-02-01')")
    r.expect_dbt_success("dbt build succeeds", "build")
    r.assert_eq("record appended", orders_summary(r), "3/35.00")


def test_resent_record_fails_unique_test(r: Runner) -> None:
    """A re-sent record fails the unique test"""
    r.sql(RAW, "update app.orders set updated_at = '2026-03-01' where id = 'o1'")
    r.expect_dbt_failure("dbt build fails", "FAIL 1 unique_orders_id", "build")
    # dbt tests run after the model is built, so the duplicate is already appended.
    r.assert_eq("duplicate appended", orders_summary(r), "4/45.00")
