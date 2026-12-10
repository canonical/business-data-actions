# dbt-trino-test (action)

Composite action that installs the `dbt-trino-test` package into the current Python
environment and runs the scenarios. Use it inside an existing job, for example a matrix over dbt
projects; otherwise use the [reusable workflow](../workflows/dbt-trino-test.md), which also
documents the config file and scenarios API.

The job must already have Python 3.12 or later and dbt-trino installed, and docker available
(GitHub-hosted Ubuntu runners have it).

```yaml
steps:
  - uses: canonical/business-data-actions/actions/dbt-trino-test@<sha> # vX.Y.Z
    with:
      working-directory: my-dbt-project
      config: e2e_test/dbt-trino-test.toml
      run-prefix: poetry run
```

| Input | Default | Description |
|-------|---------|-------------|
| `config` | `e2e_test/dbt-trino-test.toml` | Config path, relative to `working-directory` |
| `working-directory` | `.` | Directory to run from |
| `run-prefix` | empty | Prefix for commands in the dbt environment, such as `poetry run` |
| `artifact-name` | `dbt-trino-test` | Artifact with the `target_dir` contents, uploaded on failure |

| Output | Description |
|--------|-------------|
| `target-dir` | Absolute path of the resolved `target_dir` |
