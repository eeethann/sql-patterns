-- Pattern 3: the same question, asked so that a NULL cannot change the answer.
--
-- NOT EXISTS asks "is there a matching row?", which is always yes or no. A NULL CustomerId
-- matches no customer, so it is simply not a match. Use NOT EXISTS for "rows with no partner"
-- as a habit, and the question of whether the column allows NULL never comes up.
--
-- (Adding "WHERE o.CustomerId IS NOT NULL" to the NOT IN version also works, and has to be
-- remembered every time. NOT EXISTS does not.)

SET NOCOUNT ON;

SELECT c.CustomerId
FROM   dbo.Customer AS c
WHERE  NOT EXISTS (SELECT 1 FROM dbo.CustomerOrder AS o WHERE o.CustomerId = c.CustomerId)
ORDER  BY c.CustomerId;
