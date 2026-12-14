import pymssql
import pytest

SEED = "patterns/01_rerunnable_seed.sql"
STATUSES = [("NEW", "New", 10), ("PAID", "Paid", 20), ("SHIPPED", "Shipped", 30), ("CANCELLED", "Cancelled", 90)]
ALL_STATUSES = "SELECT StatusCode, Label, SortOrder FROM dbo.OrderStatus ORDER BY SortOrder"


class TestRerunnableSeed:
    def test_first_run_loads_every_row(self, db):
        assert db.run(SEED) == [{"Inserted": 4, "Updated": 0}]
        assert db.query(ALL_STATUSES) == STATUSES

    def test_second_run_changes_nothing(self, db):
        db.run(SEED)
        assert db.run(SEED) == [{"Inserted": 0, "Updated": 0}]
        assert db.query(ALL_STATUSES) == STATUSES

    def test_it_repairs_a_missing_row_and_a_changed_one(self, db):
        db.run(SEED)
        db.execute("DELETE FROM dbo.OrderStatus WHERE StatusCode = 'SHIPPED'")
        db.execute("UPDATE dbo.OrderStatus SET Label = N'Payed', SortOrder = 25 WHERE StatusCode = 'PAID'")

        assert db.run(SEED) == [{"Inserted": 1, "Updated": 1}]
        assert db.query(ALL_STATUSES) == STATUSES

    def test_it_leaves_alone_a_row_it_does_not_know(self, db):
        db.execute("INSERT INTO dbo.OrderStatus (StatusCode, Label, SortOrder) VALUES ('ON_HOLD', N'On hold', 15)")
        db.run(SEED)
        assert ("ON_HOLD", "On hold", 15) in db.query(ALL_STATUSES)

    def test_rows_that_orders_point_at_survive_a_rerun(self, shop):
        customer = shop.customer("a@example.com")
        order = shop.order(customer, status="PAID")

        shop.run(SEED)

        assert shop.query("SELECT StatusCode FROM dbo.CustomerOrder WHERE OrderId = %s", (order,)) == [("PAID",)]


class TestDeduplicate:
    PREVIEW = "patterns/02_deduplicate_preview.sql"
    DEDUPE = "patterns/02_deduplicate.sql"

    @pytest.fixture
    def people(self, shop):
        """Three rows for one person (case and spaces differ), two for another, and one who is unique."""
        ids = {
            "ann": shop.customer("ann@example.com", "Ann"),
            "bob": shop.customer("bob@example.com", "Bob"),
            "ann2": shop.customer("ANN@Example.com", "Ann B"),
            "cat": shop.customer("cat@example.com", "Cat"),
            "ann3": shop.customer("  ann@example.com ", "A. B."),
            "bob2": shop.customer("Bob@example.com", "Robert"),
        }
        return shop, ids

    def test_the_preview_lists_what_would_go_and_changes_nothing(self, people):
        shop, ids = people
        shop.order(ids["ann2"])
        shop.order(ids["ann2"])

        rows = shop.run(self.PREVIEW)

        assert [(r["RemoveId"], r["KeepId"], r["OrdersToMove"]) for r in rows] == [
            (ids["ann2"], ids["ann"], 2),
            (ids["ann3"], ids["ann"], 0),
            (ids["bob2"], ids["bob"], 0),
        ]
        assert shop.column("SELECT COUNT(*) FROM dbo.Customer") == [6]

    def test_the_oldest_row_of_each_person_is_kept(self, people):
        shop, ids = people

        assert shop.run(self.DEDUPE) == [{"CustomersRemoved": 3, "OrdersMoved": 0}]

        assert shop.column("SELECT CustomerId FROM dbo.Customer ORDER BY CustomerId") == [ids["ann"], ids["bob"], ids["cat"]]
        assert shop.column("SELECT FullName FROM dbo.Customer WHERE CustomerId = %s", (ids["ann"],)) == ["Ann"]

    def test_orders_follow_the_customer_and_none_is_lost(self, people):
        shop, ids = people
        orders = [shop.order(ids["ann"]), shop.order(ids["ann2"]), shop.order(ids["ann3"]), shop.order(ids["bob2"]), shop.order(ids["cat"])]
        total_before = shop.column("SELECT SUM(Total) FROM dbo.CustomerOrder")

        assert shop.run(self.DEDUPE) == [{"CustomersRemoved": 3, "OrdersMoved": 3}]

        assert shop.query("SELECT OrderId, CustomerId FROM dbo.CustomerOrder ORDER BY OrderId") == [
            (orders[0], ids["ann"]), (orders[1], ids["ann"]), (orders[2], ids["ann"]), (orders[3], ids["bob"]), (orders[4], ids["cat"]),
        ]
        assert shop.column("SELECT SUM(Total) FROM dbo.CustomerOrder") == total_before

    def test_guest_orders_are_untouched(self, people):
        shop, _ = people
        guest = shop.order(None)

        shop.run(self.DEDUPE)

        assert shop.query("SELECT CustomerId FROM dbo.CustomerOrder WHERE OrderId = %s", (guest,)) == [(None,)]

    def test_referrals_move_to_the_survivor(self, people):
        shop, ids = people
        dan = shop.customer("dan@example.com", "Dan", referred_by=ids["bob2"])

        shop.run(self.DEDUPE)

        assert shop.column("SELECT ReferredBy FROM dbo.Customer WHERE CustomerId = %s", (dan,)) == [ids["bob"]]

    def test_a_survivor_is_never_left_referring_to_itself(self, people):
        shop, ids = people
        shop.execute("UPDATE dbo.Customer SET ReferredBy = %s WHERE CustomerId = %s", (ids["ann2"], ids["ann"]))

        shop.run(self.DEDUPE)

        assert shop.column("SELECT ReferredBy FROM dbo.Customer WHERE CustomerId = %s", (ids["ann"],)) == [None]

    def test_a_second_run_finds_nothing_to_do(self, people):
        shop, _ = people
        shop.run(self.DEDUPE)

        assert shop.run(self.DEDUPE) == [{"CustomersRemoved": 0, "OrdersMoved": 0}]
        assert shop.run(self.PREVIEW) == []


class TestNotInAndNull:
    WRONG = "patterns/03_not_in_wrong.sql"
    RIGHT = "patterns/03_not_in_right.sql"

    @pytest.fixture
    def customers(self, shop):
        """Two customers who have ordered and two who have not."""
        buyers = [shop.customer("a@example.com"), shop.customer("b@example.com")]
        others = [shop.customer("c@example.com"), shop.customer("d@example.com")]
        for buyer in buyers:
            shop.order(buyer)
        return shop, others

    @staticmethod
    def ids(rows):
        return [row["CustomerId"] for row in rows]

    def test_both_queries_agree_while_every_order_has_a_customer(self, customers):
        shop, never_ordered = customers
        assert self.ids(shop.run(self.WRONG)) == never_ordered
        assert self.ids(shop.run(self.RIGHT)) == never_ordered

    def test_one_guest_order_empties_the_not_in_result(self, customers):
        shop, never_ordered = customers
        shop.order(None)   # a guest checkout: CustomerId is NULL

        # This is the defect, pinned down: no error, no rows, and two customers silently missing.
        assert shop.run(self.WRONG) == []
        assert self.ids(shop.run(self.RIGHT)) == never_ordered


class TestGuardedUpdate:
    FIX = "patterns/04_guarded_update.sql"
    STATUS_OF = "SELECT OrderId, StatusCode FROM dbo.CustomerOrder ORDER BY OrderId"

    @pytest.fixture
    def orders(self, shop):
        customer = shop.customer("a@example.com")
        return shop, customer, {
            "old1": shop.order(customer, "NEW", placed="2025-03-01"),
            "old2": shop.order(customer, "NEW", placed="2025-12-31"),
            "recent": shop.order(customer, "NEW", placed="2026-01-01"),
            "old_paid": shop.order(customer, "PAID", placed="2025-03-01"),
        }

    def test_it_changes_exactly_the_rows_it_was_written_for(self, orders):
        shop, _, ids = orders

        assert shop.run(self.FIX) == [{"OrdersCancelled": 2}]

        assert dict(shop.query(self.STATUS_OF)) == {
            ids["old1"]: "CANCELLED", ids["old2"]: "CANCELLED", ids["recent"]: "NEW", ids["old_paid"]: "PAID",
        }

    def test_it_refuses_when_the_data_has_moved_and_changes_nothing(self, orders):
        shop, customer, _ = orders
        shop.order(customer, "NEW", placed="2024-07-01")   # a third match that nobody counted
        before = shop.query(self.STATUS_OF)

        with pytest.raises(pymssql.Error, match="Expected to change 2 rows but would have changed 3"):
            shop.run(self.FIX)

        assert shop.query(self.STATUS_OF) == before
        assert shop.column("SELECT @@TRANCOUNT") == [0]    # and no transaction was left open

    def test_running_it_twice_refuses_the_second_time(self, orders):
        shop, _, _ = orders
        shop.run(self.FIX)
        after_first = shop.query(self.STATUS_OF)

        with pytest.raises(pymssql.Error, match="would have changed 0"):
            shop.run(self.FIX)

        assert shop.query(self.STATUS_OF) == after_first
