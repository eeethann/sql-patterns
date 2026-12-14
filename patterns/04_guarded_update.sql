-- Pattern 4: a data fix that refuses to do more than it was meant to.
--
-- A one-off UPDATE on production data is written after someone has counted the rows it should
-- touch. Between the counting and the running, the data moves, or the WHERE clause loses a
-- line in an edit. The usual result is an UPDATE that touches 40,000 rows instead of 2.
--
-- So the expected count is written into the script, and the script checks it before it
-- commits. A different count rolls everything back and says so.
--
-- The fix here: cancel orders that have sat in NEW since before 2026.

SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @expected int = 2;   -- counted beforehand with the same WHERE clause

BEGIN TRANSACTION;

UPDATE dbo.CustomerOrder
SET    StatusCode = 'CANCELLED'
WHERE  StatusCode = 'NEW'
  AND  PlacedAt < '2026-01-01';

DECLARE @touched int = @@ROWCOUNT;

IF @touched <> @expected
BEGIN
    ROLLBACK TRANSACTION;
    DECLARE @message nvarchar(200) =
        CONCAT(N'Expected to change ', @expected, N' rows but would have changed ', @touched, N'. Nothing was changed.');
    THROW 50001, @message, 1;
END;

COMMIT TRANSACTION;

SELECT @touched AS OrdersCancelled;
