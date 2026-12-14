-- Pattern 1: a seed script that is safe to run again.
--
-- Reference data (statuses, types, settings) is loaded by a script, and that script gets run
-- more than once: on every deployment, on a fresh test database, by a second person who was
-- not sure the first run finished. A plain INSERT fails the second time on the primary key,
-- or worse, on a table without one, quietly doubles the rows.
--
-- This script states the rows that should exist, then makes the table agree:
--   - a row that is missing is inserted
--   - a row whose label or order differs is corrected
--   - a row that is already right is not touched (so "0 inserted, 0 updated" means "in sync")
--   - a row that is in the table but not in the list is LEFT ALONE: orders may point at it,
--     and removing reference data is a decision, not a side effect of a seed script
--
-- Why not MERGE: it does all of this in one statement, but it has a history of defects and
-- needs a HOLDLOCK hint to be safe under concurrency. Two plain statements in a transaction
-- are easier to read and to trust.

SET NOCOUNT ON;
SET XACT_ABORT ON;   -- any error rolls the whole transaction back

DECLARE @wanted TABLE (
    StatusCode varchar(20)  NOT NULL PRIMARY KEY,
    Label      nvarchar(50) NOT NULL,
    SortOrder  int          NOT NULL
);

INSERT INTO @wanted (StatusCode, Label, SortOrder)
VALUES ('NEW',       N'New',       10),
       ('PAID',      N'Paid',      20),
       ('SHIPPED',   N'Shipped',   30),
       ('CANCELLED', N'Cancelled', 90);

BEGIN TRANSACTION;

UPDATE s
SET    s.Label = w.Label,
       s.SortOrder = w.SortOrder
FROM   dbo.OrderStatus AS s
JOIN   @wanted AS w ON w.StatusCode = s.StatusCode
WHERE  s.Label <> w.Label
   OR  s.SortOrder <> w.SortOrder;

DECLARE @updated int = @@ROWCOUNT;

INSERT INTO dbo.OrderStatus (StatusCode, Label, SortOrder)
SELECT w.StatusCode, w.Label, w.SortOrder
FROM   @wanted AS w
WHERE  NOT EXISTS (SELECT 1 FROM dbo.OrderStatus AS s WHERE s.StatusCode = w.StatusCode);

DECLARE @inserted int = @@ROWCOUNT;

COMMIT TRANSACTION;

-- Report what was done, so the person running it can tell a first run from a repeat.
SELECT @inserted AS Inserted, @updated AS Updated;
