-- Pattern 2, step 2: remove duplicate customers without losing their orders.
--
-- The short version of a de-duplication is "DELETE WHERE ROW_NUMBER() > 1". On a table that
-- other tables point at, that either fails on a foreign key or, where there is no key, leaves
-- orders that belong to nobody. So the work is done in this order, in one transaction:
--
--   1. decide which row survives in each group (the oldest)
--   2. move everything that points at a duplicate to the survivor
--   3. delete the duplicates
--
-- If any step fails, nothing is changed. Running it a second time finds no duplicates and
-- reports zeros.

SET NOCOUNT ON;
SET XACT_ABORT ON;

DROP TABLE IF EXISTS #duplicate;

BEGIN TRANSACTION;

-- 1. Every duplicate row, with the id of the row that replaces it.
SELECT ranked.CustomerId, ranked.KeepId
INTO   #duplicate
FROM (
    SELECT c.CustomerId,
           MIN(c.CustomerId) OVER (PARTITION BY LOWER(LTRIM(RTRIM(c.Email)))) AS KeepId
    FROM   dbo.Customer AS c WITH (UPDLOCK, HOLDLOCK)   -- nobody adds a customer while we work
) AS ranked
WHERE  ranked.CustomerId <> ranked.KeepId;

-- 2a. Orders move to the surviving customer.
UPDATE o
SET    o.CustomerId = d.KeepId
FROM   dbo.CustomerOrder AS o
JOIN   #duplicate AS d ON d.CustomerId = o.CustomerId;

DECLARE @ordersMoved int = @@ROWCOUNT;

-- 2b. So do referrals. A survivor that was "referred by" its own duplicate would now refer
--     to itself, which means nothing, so that link is cleared.
UPDATE c
SET    c.ReferredBy = CASE WHEN d.KeepId = c.CustomerId THEN NULL ELSE d.KeepId END
FROM   dbo.Customer AS c
JOIN   #duplicate AS d ON d.CustomerId = c.ReferredBy;

-- 3. Nothing points at the duplicates any more.
DELETE c
FROM   dbo.Customer AS c
JOIN   #duplicate AS d ON d.CustomerId = c.CustomerId;

DECLARE @customersRemoved int = @@ROWCOUNT;

COMMIT TRANSACTION;

DROP TABLE #duplicate;

SELECT @customersRemoved AS CustomersRemoved, @ordersMoved AS OrdersMoved;

-- Afterwards, stop it from happening again. A de-duplication without a constraint is a
-- job that has to be done again next quarter:
--
--   ALTER TABLE dbo.Customer ADD EmailKey AS LOWER(LTRIM(RTRIM(Email))) PERSISTED;
--   CREATE UNIQUE INDEX UX_Customer_EmailKey ON dbo.Customer (EmailKey);
