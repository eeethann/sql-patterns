# sql-patterns

[![Tests](https://github.com/eeethann/sql-patterns/actions/workflows/tests.yml/badge.svg)](https://github.com/eeethann/sql-patterns/actions/workflows/tests.yml)

Four T-SQL patterns for changing data safely, each with tests that run against a real SQL
Server in the pipeline.

They come from the same kind of work: scripts that touch data someone cares about, run by
hand or on deployment, often more than once. Each pattern answers one question about such a
script. What happens if it runs twice? What happens to the rows that point at the ones it
deletes? What does it do when the data is not what its author assumed?

The schema is a made-up shop with three tables. Nothing here comes from a real database.

## The patterns

| # | Pattern | The mistake it prevents |
|---|---|---|
| 1 | [A seed script that is safe to run again](patterns/01_rerunnable_seed.sql) | A second run fails on a key, or doubles the rows |
| 2 | [De-duplicate without losing child rows](patterns/02_deduplicate.sql), with a [preview](patterns/02_deduplicate_preview.sql) | Orders left pointing at a customer who was deleted |
| 3 | `NOT IN` and `NULL`: [wrong](patterns/03_not_in_wrong.sql) and [right](patterns/03_not_in_right.sql) | A query that returns no rows, and no error, once one `NULL` appears |
| 4 | [A data fix that checks its own row count](patterns/04_guarded_update.sql) | An `UPDATE` that changes 40,000 rows instead of 2 |

Each file opens with a comment that explains the problem and the reasoning.

### 1. A seed script that is safe to run again

The script lists the rows that should exist, then inserts the missing ones and corrects the
ones that differ. A run that finds everything in place reports `0 inserted, 0 updated`, which
is how you tell a repeat from a first run. Rows that are in the table but not in the list are
left alone, because other tables may point at them.

It uses an `UPDATE` and an `INSERT ... WHERE NOT EXISTS` in one transaction, not `MERGE`.
`MERGE` needs a `HOLDLOCK` hint to be safe under concurrency and has a long list of known
defects. Two plain statements are easier to read and to trust.

### 2. De-duplicate without losing child rows

`DELETE ... WHERE ROW_NUMBER() > 1` is the usual answer, and it is only half of one. On a
table that others refer to, it fails on a foreign key, or, where there is no key, it leaves
orphans. This script picks the surviving row in each group, moves the orders and referrals to
it, and then deletes, all in one transaction. A preview script shows what would be removed and
changes nothing.

One edge case has its own test: a customer who was "referred by" their own duplicate would end
up referring to themselves. That link is cleared.

### 3. `NOT IN` and `NULL`

```sql
SELECT c.CustomerId
FROM   dbo.Customer AS c
WHERE  c.CustomerId NOT IN (SELECT o.CustomerId FROM dbo.CustomerOrder AS o);
```

This finds customers who have never ordered, until one order has a `NULL` customer. Then it
returns nothing. `x NOT IN (1, 2, NULL)` means `x <> 1 AND x <> 2 AND x <> NULL`, and a
comparison with `NULL` is never true. The test for this pattern asserts the wrong result on
purpose, so the trap is demonstrated and not just described. `NOT EXISTS` does not have the
problem.

### 4. A data fix that checks its own row count

The number of rows the fix should touch is written into the script. If the `UPDATE` touches
any other number, the script rolls back and raises an error that gives both numbers. This also
makes the fix safe against a second run: the second time it would touch 0 rows, not 2, so it
refuses.

## Tests

17 tests in [tests/test_patterns.py](tests/test_patterns.py), written with pytest. The pipeline
starts a SQL Server 2022 container, and each test rebuilds the schema, loads its own rows, runs
the `.sql` file as it is in the repository, and checks the tables afterwards.

What they check, beyond "it ran":

- every script is run **twice**, and the second run must change nothing or refuse
- the de-duplication loses no order: the count and the sum of totals are the same before and after
- the guarded update, when it refuses, leaves every row as it was and no transaction open

To run them yourself you need Docker and Python:

```bash
docker run -d --name sql-patterns -p 1433:1433 \
  -e ACCEPT_EULA=Y -e MSSQL_PID=Developer -e MSSQL_SA_PASSWORD='Throwaway-CI-only-2026' \
  mcr.microsoft.com/mssql/server:2022-latest

pip install -r requirements-dev.txt
MSSQL_SA_PASSWORD='Throwaway-CI-only-2026' pytest -v
```

The password is for a database that lives only in that container. It guards nothing.

## Limits

- T-SQL for SQL Server 2016 or newer (`DROP TABLE IF EXISTS`). The ideas carry to other
  databases; the syntax does not.
- The tables hold a handful of rows. On a large table the de-duplication should run in batches
  and the locking hint in it deserves a second look.
- "Same email" is the only rule for "same customer". Real duplicate matching is harder.

## Licence

MIT. See [LICENSE](LICENSE).
