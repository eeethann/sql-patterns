-- Pattern 3: NOT IN and NULL. This is the query that looks right and is wrong.
--
-- Question: which customers have never placed an order?
--
-- This returns the right answer until the day one order has no customer (a guest checkout,
-- CustomerId NULL). From then on it returns NO ROWS AT ALL, with no error.
--
-- Why: "x NOT IN (1, 2, NULL)" means "x <> 1 AND x <> 2 AND x <> NULL". Comparing anything
-- with NULL is neither true nor false but unknown, so the whole condition is never true, for
-- any x. One NULL in the list empties the result.

SET NOCOUNT ON;

SELECT c.CustomerId
FROM   dbo.Customer AS c
WHERE  c.CustomerId NOT IN (SELECT o.CustomerId FROM dbo.CustomerOrder AS o)
ORDER  BY c.CustomerId;
