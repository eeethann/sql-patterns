-- Pattern 2, step 1: look before deleting.
--
-- Lists every customer that 02_deduplicate.sql would remove, beside the row it would keep.
-- It changes nothing. Read the output, and only then run the delete.
--
-- Two customers are the same person when their emails match after trimming spaces and
-- ignoring case. The oldest row (lowest CustomerId) is the one kept.

SET NOCOUNT ON;

WITH ranked AS (
    SELECT c.CustomerId,
           c.Email,
           c.FullName,
           MIN(c.CustomerId) OVER (PARTITION BY LOWER(LTRIM(RTRIM(c.Email)))) AS KeepId
    FROM   dbo.Customer AS c
)
SELECT r.CustomerId AS RemoveId,
       r.Email      AS RemoveEmail,
       r.KeepId,
       k.Email      AS KeepEmail,
       (SELECT COUNT(*) FROM dbo.CustomerOrder AS o WHERE o.CustomerId = r.CustomerId) AS OrdersToMove
FROM   ranked AS r
JOIN   dbo.Customer AS k ON k.CustomerId = r.KeepId
WHERE  r.CustomerId <> r.KeepId
ORDER  BY r.KeepId, r.CustomerId;
