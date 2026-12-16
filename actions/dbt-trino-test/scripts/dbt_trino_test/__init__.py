"""End-to-end tests for dbt projects against a throwaway Trino + PostgreSQL stack."""

from dbt_trino_test.runner import Runner

__all__ = ["Runner"]
