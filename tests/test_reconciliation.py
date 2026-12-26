import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from cardchart import create_app
from cardchart.goal_definitions import middle_earth_classic_artists, synchronize_goals
from cardchart.models import (
    Card, GoalCardPrinting, QuantityLot, ReconciliationBatch, ReconciliationEntry, ReconciliationSourceRow, db,
)
from cardchart.reconciliation import ReconciliationError, apply_review


PRINTING_ID = middle_earth_classic_artists.entries[0].versions[0].scryfall_id
OTHER_ID = "22222222-2222-4222-8222-222222222222"
HEADERS = ["Name", "ID", "Finish", "Qty", "Order", "Line", "Status"]


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": False, "SECRET_KEY": "test"})
        self.app.instance_path = self.directory.name
        self.client = self.app.test_client()
        with self.app.app_context():
            card = Card(scryfall_id=PRINTING_ID, name="Test Card", set_code="hoc", set_name="Test Set", collector_number="13", rarity="rare", finish="nonfoil", finish_display="Non-foil", quantity=5)
            db.session.add(card)
            db.session.commit()
            self.card_id = card.id
            synchronize_goals()
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            self.csrf = session["reconciliation_csrf"]

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.directory.cleanup()

    def upload(self, rows, *, source="ebay", kind="disposal", basis="unreflected", **settings):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(HEADERS)
        writer.writerows(rows)
        response = self.client.post("/reconcile", data={
            "csrf_token": self.csrf, "source": source, "kind": kind,
            "basis": basis, "observed_on": "2026-01-01", **settings,
            "csv_file": (io.BytesIO(output.getvalue().encode()), "export.csv"),
        })
        self.assertEqual(response.status_code, 302, response.text)
        batch_id = int(response.location.split("/")[-2])
        return batch_id

    def map(self, batch_id, **overrides):
        fields = {"name": "Name", "scryfall_id": "ID", "finish": "Finish", "quantity": "Qty", "reference": "Order", "line_id": "Line", "status": "Status", "eligible_statuses": "Completed"}
        response = self.client.post(f"/reconcile/{batch_id}/map", data={"csrf_token": self.csrf, **fields, **overrides})
        self.assertEqual(response.status_code, 302, response.text)
        page = self.client.get(response.location)
        self.assertEqual(page.status_code, 200, page.text)
        return page

    def apply(self, batch_id, rows=(0,), **overrides):
        with self.app.app_context():
            token = db.session.get(ReconciliationBatch, batch_id).preview_token
        form = {"csrf_token": self.csrf, "preview_token": token, "confirmed": "yes"}
        form.update({f"apply_{i}": "yes" for i in rows})
        form.update(overrides)
        return self.client.post(f"/reconcile/{batch_id}/review", data=form, follow_redirects=True)

    def stock(self, card_id=None):
        with self.app.app_context():
            return db.session.get(Card, card_id or self.card_id).quantity

    def other(self, **overrides):
        """Add a second inventory line, foil with quantity 4 unless overridden."""
        fields = dict(scryfall_id=OTHER_ID, name="Sol Ring", set_code="hoc", set_name="Test Set", collector_number="14", rarity="rare", finish="foil", finish_display="Foil", quantity=4)
        with self.app.app_context():
            card = Card(**{**fields, **overrides})
            db.session.add(card)
            db.session.commit()
            return card.id

    def sale(self, order="order-1", amount=2, **overrides):
        row = {"Name": "Test Card", "ID": PRINTING_ID, "Finish": "nonfoil", "Qty": amount, "Order": order, "Line": "item-1", "Status": "Completed", **overrides}
        return [row[k] for k in HEADERS]

    def forget_source_rows(self):
        """Stand for sales recorded before the app stored source rows."""
        with self.app.app_context():
            ReconciliationSourceRow.query.delete()
            db.session.commit()

    def records(self):
        """Everything an apply may change: counts, lots, ledger and source rows."""
        with self.app.app_context():
            return ([(c.id, c.quantity) for c in Card.query.order_by(Card.id)],
                    [(lot.card_id, lot.remaining_quantity) for lot in QuantityLot.query.order_by(QuantityLot.id)],
                    ReconciliationEntry.query.count(), ReconciliationSourceRow.query.count())

    def test_staging_and_mapping_do_not_change_stock_and_show_source_samples(self):
        batch = self.upload([self.sale()])
        mapping = self.client.get(f"/reconcile/{batch}/map")
        self.assertIn("order-1", mapping.text)
        page = self.map(batch)
        self.assertIn("Review matched rows", page.text)
        self.assertEqual(self.stock(), 5)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 0)
            self.assertNotIn("csrf_token", db.session.get(ReconciliationBatch, batch).mapping_json)

    def test_review_guidance_for_repeated_cards_matches_the_file_kind(self):
        # Disposal quantities cannot be edited, so only a snapshot is told to enter a combined total.
        disposal = self.map(self.upload([self.sale()]))
        self.assertIn("select every row you want to record", disposal.text)
        self.assertNotIn("enter the combined total", disposal.text)
        self.assertIn("each need their own line reference", disposal.text)
        self.assertIn("unless that sale and the row both have a line reference from the same column", disposal.text)
        snapshot = self.map(self.upload([self.sale()], source="collectr", kind="snapshot"))
        self.assertIn("select one of them and enter the combined total", snapshot.text)
        self.assertNotIn("select every row you want to record", snapshot.text)
        self.assertNotIn("line reference", snapshot.text)

    def test_review_marks_a_matched_name_that_differs_from_the_file(self):
        # Phones hide the set, number and finish beside the select that repeats them, but keep a marked name.
        page = self.map(self.upload([self.sale(), self.sale(Name="Listing title", Order="order-2")]))
        facts = '<span class="sep-item">HOC</span><span class="sep-item">#13</span><span class="sep-item">Non-foil</span></span></small>'
        self.assertIn('<small class="review-identity break-anywhere"><span class="sep-list">' + facts, page.text)
        self.assertIn('<small class="review-identity has-match-name break-anywhere"><span class="sep-list"><span class="sep-item">Test Card</span>' + facts, page.text)

    def test_mapping_page_says_when_a_disposal_needs_line_references(self):
        disposal = self.client.get(f"/reconcile/{self.upload([self.sale()])}/map").text
        self.assertRegex(disposal, r'<select id="map_line_id"[^>]*aria-describedby="map_line_id-hint"')
        self.assertIn("Each row in the order must then have its own value.", disposal)
        snapshot = self.client.get(f"/reconcile/{self.upload([self.sale()], source='collectr', kind='snapshot')}/map").text
        self.assertNotIn("map_line_id-hint", snapshot)

    def test_sale_updates_linked_goal_quantities_and_records_history_atomically(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        page = self.apply(batch)
        self.assertIn("Reconciliation saved", page.text)
        self.assertEqual(self.stock(), 3)
        with self.app.app_context():
            self.assertEqual(GoalCardPrinting.query.filter_by(card_id=self.card_id).one().quantity, 3)
            entry = ReconciliationEntry.query.one()
            self.assertEqual((entry.before_quantity, entry.after_quantity), (5, 3))
            self.assertEqual(db.session.get(ReconciliationBatch, batch).raw_json, "{}")

    def test_saved_page_names_the_printing_of_each_result(self):
        self.other()
        batch = self.upload([self.sale("order-2", 1, ID=OTHER_ID, Finish="foil", Line="item-2"), self.sale()])
        self.map(batch)
        page = self.apply(batch, rows=(0, 1))
        self.assertIn("Reconciliation saved", page.text)
        identity = r'<small class="review-identity break-anywhere">.*?HOC</span><span class="sep-item">#%s</span><span class="sep-item">%s</span>'
        self.assertRegex(page.text, r"(?s)Sol Ring" + identity % (14, "Foil") + ".*Test Card" + identity % (13, "Non-foil"))

    def test_goal_card_marked_owned_again_follows_a_later_sale_to_zero(self):
        # Missing then Owned on the goal page must keep the inventory link, so a sale still reaches the goal.
        with self.app.app_context():
            goal_card = GoalCardPrinting.query.filter_by(card_id=self.card_id).one().goal_card
            path = f"/goals/{goal_card.goal.slug}/cards/{goal_card.id}/quick-update"
            goal_card_id = goal_card.id
        version = middle_earth_classic_artists.entries[0].versions[0].key
        for status in ("missing", "owned"):
            response = self.client.post(path, data={"csrf_token": self.csrf, "status": status, "version": version})
            self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            printing = GoalCardPrinting.query.filter_by(goal_card_id=goal_card_id).one()
            self.assertEqual((printing.card_id, printing.quantity), (self.card_id, 5))
        batch = self.upload([self.sale(amount=5)])
        self.map(batch)
        self.apply(batch)
        self.assertEqual(self.stock(), 0)
        with self.app.app_context():
            self.assertFalse(GoalCardPrinting.query.filter_by(goal_card_id=goal_card_id).one().goal_card.is_owned)

    def test_relink_ownership_command_lists_by_default_and_links_only_with_apply(self):
        with self.app.app_context():
            printing = GoalCardPrinting.query.filter_by(card_id=self.card_id).one()
            printing.card_id, printing.quantity, printing_id = None, 1, printing.id
            db.session.commit()
        runner = self.app.test_cli_runner()
        listed = runner.invoke(args=["goals", "relink-ownership"])
        self.assertIn("1 goal printing(s) would be linked", listed.output)
        with self.app.app_context():
            self.assertIsNone(db.session.get(GoalCardPrinting, printing_id).card_id)
        applied = runner.invoke(args=["goals", "relink-ownership", "--apply"])
        self.assertIn("1 goal printing(s) linked", applied.output)
        with self.app.app_context():
            printing = db.session.get(GoalCardPrinting, printing_id)
            self.assertEqual((printing.card_id, printing.quantity), (self.card_id, 5))

    def test_relink_ownership_repairs_exactly_the_broken_links_and_only_with_apply(self):
        """Synthetic database with the broken links that quick update created before the fix."""
        versions = [entry.versions[0] for entry in middle_earth_classic_artists.entries[:5]]
        with self.app.app_context():
            goal_cards = {p.scryfall_id: p.goal_card for p in GoalCardPrinting.query.all()}
            from cardchart.models import GoalCard
            goal_cards = [GoalCard.query.filter_by(stable_key=entry.key).first() for entry in middle_earth_classic_artists.entries[:5]]
            def line(version, quantity):
                card = Card(scryfall_id=version.scryfall_id, name="Synthetic", set_code="hoc", set_name="Test Set", collector_number=version.collector_number, rarity="rare", finish=version.finish, finish_display="x", quantity=quantity)
                db.session.add(card)
                return card
            def owned(goal_card, version, quantity, card=None):
                printing = GoalCardPrinting(goal_card=goal_card, card=card, scryfall_id=version.scryfall_id, set_code="hoc", collector_number=version.collector_number, finish=version.finish, language=version.language, quantity=quantity)
                db.session.add(printing)
                return printing
            GoalCardPrinting.query.delete()
            in_stock, sold_out, linked_line = line(versions[1], 3), line(versions[2], 0), line(versions[4], 2)
            rows = {
                "broken, line in stock": owned(goal_cards[1], versions[1], 1),
                "broken, line sold out": owned(goal_cards[2], versions[2], 1),
                "owned outside the inventory": owned(goal_cards[3], versions[3], 2),
                "already linked": owned(goal_cards[4], versions[4], 2, linked_line),
            }
            db.session.commit()
            ids = {name: printing.id for name, printing in rows.items()}
            expected_links = {"broken, line in stock": (in_stock.id, 3), "broken, line sold out": (sold_out.id, 0), "owned outside the inventory": (None, 2), "already linked": (linked_line.id, 2)}

        def state():
            with self.app.app_context():
                return {name: (db.session.get(GoalCardPrinting, key).card_id, db.session.get(GoalCardPrinting, key).quantity) for name, key in ids.items()}, self.stock()

        before = state()
        runner = self.app.test_cli_runner()
        dry = runner.invoke(args=["goals", "relink-ownership"])
        self.assertEqual(dry.exit_code, 0, dry.output)
        self.assertIn("2 goal printing(s) would be linked", dry.output)
        self.assertIn("(goal card becomes Missing)", dry.output)
        self.assertEqual(state(), before, "the dry run changes nothing")
        applied = runner.invoke(args=["goals", "relink-ownership", "--apply"])
        self.assertIn("2 goal printing(s) linked", applied.output)
        self.assertEqual(state(), (expected_links, before[1]))
        again = runner.invoke(args=["goals", "relink-ownership", "--apply"])
        self.assertIn("0 goal printing(s) linked", again.output)
        self.assertEqual(state(), (expected_links, before[1]))

    def test_goal_card_marked_owned_on_a_sold_out_line_is_saved_as_owned(self):
        batch = self.upload([self.sale(amount=5)])
        self.map(batch)
        self.apply(batch)
        with self.app.app_context():
            printing = GoalCardPrinting.query.filter_by(card_id=self.card_id).one()
            path, goal_card_id = f"/goals/{printing.goal_card.goal.slug}/cards/{printing.goal_card_id}/quick-update", printing.goal_card_id
        version = middle_earth_classic_artists.entries[0].versions[0].key
        for status in ("missing", "owned"):
            self.assertEqual(self.client.post(path, data={"csrf_token": self.csrf, "status": status, "version": version}).status_code, 302)
        with self.app.app_context():
            printing = GoalCardPrinting.query.filter_by(goal_card_id=goal_card_id).one()
            self.assertEqual((printing.card_id, printing.quantity), (self.card_id, 1))
            self.assertTrue(printing.goal_card.is_owned)
        # A sale that the count already reflects changes no count, so the card stays Owned.
        older = self.upload([self.sale("order-old", 1)], basis="already_reflected")
        self.map(older)
        self.assertIn("Reconciliation saved", self.apply(older).text)
        self.assertEqual(self.stock(), 0)
        with self.app.app_context():
            self.assertTrue(GoalCardPrinting.query.filter_by(goal_card_id=goal_card_id).one().goal_card.is_owned)
        # The link is kept, so the goal follows the line when it is restocked and sold again.
        restock = self.upload([self.sale(amount=3)], source="collectr", kind="snapshot")
        self.map(restock)
        self.apply(restock)
        sold = self.upload([self.sale("order-9", 3)])
        self.map(sold)
        self.apply(sold)
        self.assertEqual(self.stock(), 0)
        with self.app.app_context():
            self.assertFalse(GoalCardPrinting.query.filter_by(goal_card_id=goal_card_id).one().goal_card.is_owned)

    def test_an_ordinary_apply_error_keeps_its_own_message(self):
        batch = self.upload([self.sale(amount=9)])
        self.map(batch)
        page = self.apply(batch)
        self.assertIn("disposal exceeds owned quantity", page.text)
        self.assertNotIn("lot records", page.text)

    def test_lot_records_that_disagree_with_the_quantity_stop_the_apply_with_a_message(self):
        with self.app.app_context():
            db.session.add(QuantityLot(card_id=self.card_id, scryfall_id=PRINTING_ID, finish="nonfoil", original_quantity=9, remaining_quantity=9))
            db.session.commit()
        batch = self.upload([self.sale()])
        self.map(batch)
        page = self.apply(batch)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Nothing was applied", page.text)
        self.assertEqual(self.stock(), 5)
        with self.app.app_context():
            self.assertEqual(db.session.get(ReconciliationBatch, batch).state, "review")

    def test_overlapping_repeat_file_skips_recorded_rows_and_applies_only_new_sales(self):
        first = self.upload([self.sale()])
        self.map(first)
        self.apply(first)
        second = self.upload([self.sale(), self.sale("order-2", 1)])
        page = self.map(second)
        self.assertIn("Already applied", page.text)
        self.apply(second, rows=(0, 1))
        self.assertEqual(self.stock(), 2)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 2)

    def test_multiple_transactions_for_one_printing_deduct_the_combined_amount(self):
        batch = self.upload([self.sale("a", 1), self.sale("b", 2)])
        self.map(batch)
        self.apply(batch, rows=(0, 1))
        self.assertEqual(self.stock(), 2)
        with self.app.app_context():
            self.assertEqual([(e.before_quantity, e.after_quantity) for e in ReconciliationEntry.query.order_by(ReconciliationEntry.id)], [(5, 4), (4, 2)])

    def test_already_reflected_sales_are_recorded_without_subtracting_again(self):
        batch = self.upload([self.sale()], basis="already_reflected")
        self.map(batch)
        self.apply(batch)
        self.assertEqual(self.stock(), 5)
        repeated = self.upload([self.sale()])
        self.map(repeated)
        self.apply(repeated)
        self.assertEqual(self.stock(), 5)

    def test_tracker_snapshots_replace_counts_instead_of_adding_them(self):
        for source in ("collectr", "deckcheck"):
            batch = self.upload([self.sale(amount=3)], source=source, kind="snapshot")
            self.map(batch)
            self.apply(batch)
        self.assertEqual(self.stock(), 3)

    def test_repeat_snapshot_cannot_restore_stock_after_a_sale(self):
        rows = [self.sale(amount=5)]
        snapshot = self.upload(rows, source="collectr", kind="snapshot")
        self.map(snapshot)
        self.apply(snapshot)
        sale = self.upload([self.sale()])
        self.map(sale)
        self.apply(sale)
        repeated = self.upload(rows, source="collectr", kind="snapshot")
        self.map(repeated)
        self.apply(repeated)
        self.assertEqual(self.stock(), 3)

    def test_same_snapshot_file_under_another_account_cannot_restore_stock_after_a_sale(self):
        rows = [self.sale(amount=5)]
        snapshot = self.upload(rows, source="collectr", kind="snapshot")
        self.map(snapshot)
        self.apply(snapshot)
        sale = self.upload([self.sale()])
        self.map(sale)
        self.apply(sale)
        repeated = self.upload(rows, source="collectr", source_account="Main", kind="snapshot")
        self.assertIn("already applied to this printing", self.map(repeated).text)
        self.assertIn("Row 2: This snapshot file was already applied", self.apply(repeated).text)
        self.assertEqual(self.stock(), 3)

    def test_same_snapshot_file_with_a_later_date_cannot_restore_stock_after_a_sale(self):
        rows = [self.sale(amount=5)]
        snapshot = self.upload(rows, source="collectr", kind="snapshot")
        self.map(snapshot)
        self.apply(snapshot)
        sale = self.upload([self.sale()])
        self.map(sale)
        self.apply(sale)
        repeated = self.upload(rows, source="collectr", kind="snapshot", observed_on="2026-01-02")
        page = self.map(repeated)
        self.assertIn("Already applied", page.text)
        self.assertRegex(page.text, r"already applied to this printing on \d+ \w+ \d{4} \(export date 1 Jan 2026\)\. To correct a count, export a new file .* or use CSV import")
        self.assertRegex(page.text, r'name="apply_0" value="yes" disabled')
        # A forged tick changes nothing, also with an edited total.
        for overrides in ({}, {"quantity_0": "9"}):
            refused = self.apply(repeated, **overrides)
            self.assertIn("Row 2: This snapshot file was already applied", refused.text)
            self.assertEqual(self.stock(), 3)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 2)
            self.assertEqual(db.session.get(ReconciliationBatch, repeated).state, "review")

    def test_snapshot_row_left_out_the_first_time_can_be_applied_from_the_same_file(self):
        other_id = self.other()
        rows = [self.sale(amount=3), self.sale(amount=7, ID=OTHER_ID, Finish="foil")]
        first = self.upload(rows, source="collectr", kind="snapshot")
        self.map(first)
        self.apply(first)
        again = self.upload(rows, source="collectr", kind="snapshot", observed_on="2026-01-02")
        page = self.map(again)
        self.assertRegex(page.text, r'name="apply_0" value="yes" disabled')
        self.assertNotRegex(page.text, r'name="apply_1" value="yes" disabled')
        self.apply(again, rows=(1,))
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 7))

    def test_unmatched_snapshot_row_is_refused_for_a_printing_the_file_already_set(self):
        rows = [self.sale(ID="", amount=5)]
        first = self.upload(rows, source="collectr", kind="snapshot")
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        sale = self.upload([self.sale()])
        self.map(sale)
        self.apply(sale)
        again = self.upload(rows, source="collectr", kind="snapshot", observed_on="2026-01-02")
        self.map(again)
        page = self.apply(again, card_0=str(self.card_id))
        self.assertIn("This snapshot file was already applied", page.text)
        self.assertEqual(self.stock(), 3)

    def test_cancelled_rows_and_missing_references_cannot_be_applied(self):
        for row in (self.sale(Status="Cancelled"), self.sale(Order="")):
            with self.subTest(row=row):
                batch = self.upload([row])
                self.map(batch)
                self.apply(batch)
                self.assertEqual(self.stock(), 5)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 0)

    def test_duplicate_line_references_and_overselling_roll_back_the_whole_batch(self):
        for rows in ([self.sale(), self.sale()], [self.sale("a", 2), self.sale("b", 4)]):
            with self.subTest(rows=rows):
                batch = self.upload(rows)
                self.map(batch)
                self.apply(batch, rows=(0, 1))
                self.assertEqual(self.stock(), 5)
                with self.app.app_context():
                    self.assertEqual(ReconciliationEntry.query.count(), 0)
                    self.assertEqual(db.session.get(ReconciliationBatch, batch).state, "review")

    def test_changed_transaction_contents_are_a_conflict(self):
        first = self.upload([self.sale()])
        self.map(first)
        self.apply(first)
        second = self.upload([self.sale(amount=3)])
        page = self.map(second)
        self.assertIn("different contents", page.text)
        self.apply(second)
        self.assertEqual(self.stock(), 3)

    def test_changing_line_id_mapping_cannot_deduct_the_same_sale_again(self):
        for original, repeated in (("", "Line"), ("Line", "")):
            with self.subTest(original=original):
                reference = "mode-" + (original or "none")
                first = self.upload([self.sale(reference, 1)])
                self.map(first, line_id=original)
                self.apply(first)
                self.forget_source_rows()
                before = self.stock()
                second = self.upload([self.sale(reference, 1)])
                page = self.map(second, line_id=repeated)
                self.assertIn("mapping changed", page.text)
                self.apply(second)
                self.assertEqual(self.stock(), before)

    def test_remapping_invalidates_an_open_review_before_redirect_is_followed(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        with self.app.app_context():
            old_token = db.session.get(ReconciliationBatch, batch).preview_token
        response = self.client.post(f"/reconcile/{batch}/map", data={
            "csrf_token": self.csrf, "name": "Name", "quantity": "Qty", "finish": "Finish",
            "scryfall_id": "ID", "reference": "Order", "line_id": "Line", "confirmed_completed": "yes",
        })
        self.assertEqual(response.status_code, 302)
        page = self.apply(batch, preview_token=old_token)
        self.assertIn("out of date", page.text)
        self.assertEqual(self.stock(), 5)

    def test_name_only_match_requires_explicit_inventory_selection(self):
        batch = self.upload([self.sale(ID="")])
        page = self.map(batch)
        self.assertIn("No unique exact match", page.text)
        self.apply(batch)
        self.assertEqual(self.stock(), 5)
        self.apply(batch, card_0=str(self.card_id))
        self.assertEqual(self.stock(), 3)

    def hand_sale(self, name="Sol Ring", **overrides):
        """A title-only sale row: no printing ID and no line reference."""
        return self.sale(overrides.pop("order", "order-1"), ID="", Line="", Name=name, **overrides)

    def assert_held_back(self, page, line, text="This is a different item"):
        self.assertIn(f"Row {line}: reference order-1 already has recorded sales", page.text)
        self.assertIn(text, page.text)
        self.assertNotIn("Reconciliation saved", page.text)

    def test_repeated_hand_matched_sale_is_held_back_when_another_printing_is_chosen(self):
        other_id = self.other()
        rows = [self.hand_sale()]
        first = self.upload(rows)
        self.assertNotIn("different_0", self.map(first).text)
        self.apply(first, card_0=str(self.card_id))
        self.forget_source_rows()
        self.assertEqual(self.stock(), 3)
        again = self.upload(rows)
        page = self.map(again)
        self.assertIn("Reference order-1 already has recorded sales", page.text)
        self.assertRegex(page.text, r'Test Card</span><span class="sep-item">HOC</span><span class="sep-item">#13</span><span class="sep-item">Non-foil</span><span class="sep-item">Qty 2</span><span class="sep-item">recorded \d+ \w+ \d{4}</span>')
        self.assertRegex(page.text, r'<input id="different_0" name="different_0" type="checkbox" value="yes">.*This is a different item<span class="visually-hidden"> \(CSV row 2\)</span>')
        for value in ("", "no"):
            self.assert_held_back(self.apply(again, card_0=str(other_id), different_0=value), 2, "tick &#34;This is a different item&#34;")
            self.assertEqual((self.stock(), self.stock(other_id)), (3, 4))
        # The printing it was recorded for is still skipped as a repeat. With the tick the apply says
        # that the row cannot be recorded, instead of skipping it in silence.
        self.assertIn("Already recorded rows are skipped", self.apply(again, card_0=str(self.card_id)).text)
        self.assertIn("Row 2: a sale of this printing is already recorded under reference order-1", self.apply(again, card_0=str(self.card_id), different_0="yes").text)
        self.assertEqual(self.stock(), 3)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 1)

    def test_second_statement_part_with_the_same_reference_applies_with_the_tick(self):
        other_id = self.other()
        for basis, after in (("already_reflected", 4), ("unreflected", 3)):
            with self.subTest(basis=basis):
                statement = dict(source="buylist", source_account=basis, reference="order-1", basis=basis)
                first = self.upload([self.hand_sale(f"Listing {basis}", order="", Qty=1)], **statement)
                self.map(first)
                self.apply(first, card_0=str(self.card_id))
                second = self.upload([self.hand_sale(f"Listing {basis}", order="", Qty=1, Finish="foil")], **statement)
                self.map(second)
                self.assert_held_back(self.apply(second, card_0=str(other_id)), 2)
                self.assertEqual(self.stock(other_id), 4)
                self.assertIn("Reconciliation saved", self.apply(second, card_0=str(other_id), different_0="yes").text)
                self.assertEqual(self.stock(other_id), after)

    def test_new_hand_matched_sale_beside_a_recorded_id_row_applies_with_the_tick(self):
        lot_id = self.other()
        new_id = self.other(scryfall_id="33333333-3333-4333-8333-333333333333", collector_number="15")
        known = self.sale(Line="", Name="Sol Ring")
        first = self.upload([known, self.hand_sale("Lot")])
        self.map(first)
        self.apply(first, rows=(0, 1), card_1=str(lot_id))
        later = self.upload([known, self.hand_sale(), self.sale(amount=1, ID="33333333-3333-4333-8333-333333333333", Line="", Finish="foil")])
        page = self.map(later)
        # Row 0 is an exact repeat. Rows 1 and 2 are new under a reference with recorded sales; the
        # ledger cannot tell that from a repeat, so both need the tick, also the automatic match.
        self.assertNotIn('name="different_0"', page.text)
        self.assertIn('name="different_1"', page.text)
        self.assertIn('name="different_2"', page.text)
        self.assert_held_back(self.apply(later, rows=(1,), card_1=str(new_id)), 3)
        self.assertEqual(self.stock(new_id), 4)
        self.apply(later, rows=(1,), card_1=str(new_id), different_1="yes")
        self.assertEqual((self.stock(), self.stock(lot_id), self.stock(new_id)), (3, 2, 2))

    def test_held_back_row_stops_the_whole_apply(self):
        other_id = self.other()
        first = self.upload([self.hand_sale()])
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        self.forget_source_rows()
        again = self.upload([self.sale("order-2", 1), self.hand_sale()])
        self.map(again)
        self.assert_held_back(self.apply(again, rows=(0, 1), card_1=str(other_id)), 3)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 4))
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 1)
            self.assertEqual(db.session.get(ReconciliationBatch, again).state, "review")

    def test_first_file_with_several_hand_matched_rows_of_one_reference_needs_no_tick(self):
        other_id = self.other()
        batch = self.upload([self.hand_sale(), self.hand_sale(Qty=1)])
        self.assertNotIn("different_", self.map(batch).text)
        self.assertIn("Reconciliation saved", self.apply(batch, rows=(0, 1), card_0=str(self.card_id), card_1=str(other_id)).text)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 3))

    def test_earlier_sales_are_read_from_the_ledger_when_the_review_is_applied(self):
        other_id = self.other()
        first, second = self.upload([self.hand_sale()]), self.upload([self.hand_sale(Qty=1)])
        self.map(first)
        self.assertNotIn("different_", self.map(second).text)
        self.apply(first, card_0=str(self.card_id))
        self.assert_held_back(self.apply(second, card_0=str(other_id)), 2)
        self.assertEqual(self.stock(other_id), 4)

    def test_automatic_match_is_held_back_when_the_reference_has_sales(self):
        # A later export can carry a printing ID for a sale that was matched by hand to another printing.
        other_id = self.other()
        first = self.upload([self.hand_sale()])
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        second = self.upload([self.sale(amount=1, ID=OTHER_ID, Line="", Finish="foil")])
        page = self.map(second)
        self.assertIn('name="different_0"', page.text)
        self.assertIn("If it is a different item, tick &#34;This is a different item&#34;", page.text)
        # The page always posts the select, with the matched printing in it.
        self.assert_held_back(self.apply(second, card_0=str(other_id)), 2)
        self.assertEqual(self.stock(other_id), 4)
        self.assertIn("Reconciliation saved", self.apply(second, card_0=str(other_id), different_0="yes").text)
        self.assertEqual(self.stock(other_id), 3)

    def test_printing_id_typed_in_the_review_of_a_repeat_is_held_back(self):
        other_id = self.other()
        first = self.upload([self.hand_sale()])
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        self.forget_source_rows()
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        (cache / "scryfall-default-cards.json").write_text(json.dumps([{"id": OTHER_ID, "name": "Sol Ring", "set": "hoc", "collector_number": "14", "lang": "en", "finishes": ["foil"], "games": ["paper"]}]), encoding="utf-8")
        again = self.upload([self.hand_sale()])
        self.map(again)
        page = self.client.post(f"/reconcile/{again}/review", data={"csrf_token": self.csrf, "action": "match", "printing_0": OTHER_ID, "printing_finish_0": "foil"}, follow_redirects=True)
        self.assertIn('name="different_0"', page.text)
        self.assert_held_back(self.apply(again, card_0=str(other_id)), 2)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 4))

    def test_changed_line_mapping_is_held_back_when_another_printing_is_chosen(self):
        other_id = self.other()
        rows = [self.sale(ID="")]
        for first_mapping, second_mapping in (({"line_id": ""}, {}), ({}, {"line_id": ""})):
            with self.subTest(first=first_mapping):
                scope = dict(source="buylist", source_account=str(bool(first_mapping)))
                first = self.upload(rows, **scope)
                self.map(first, **first_mapping)
                self.apply(first, card_0=str(self.card_id))
                self.forget_source_rows()
                before = (self.stock(), self.stock(other_id))
                again = self.upload(rows, **scope)
                self.assertIn('name="different_0"', self.map(again, **second_mapping).text)
                self.assert_held_back(self.apply(again, card_0=str(other_id)), 2)
                self.assertEqual((self.stock(), self.stock(other_id)), before)

    def test_long_list_of_recorded_sales_shows_the_first_twenty(self):
        first = self.upload([self.sale(amount=1, Line=f"item-{n}") for n in range(22)], basis="already_reflected")
        self.map(first)
        self.apply(first, rows=range(22))
        page = self.map(self.upload([self.hand_sale()]))
        self.assertIn("Recorded sales this row may repeat (22)", page.text)
        self.assertEqual(page.text.count(">recorded "), 20)
        self.assertIn("<li>and 2 more</li>", page.text)

    def test_another_line_column_is_held_back(self):
        # The same sale with its line reference read from another column gets another key.
        rows = [self.sale()]
        first = self.upload(rows)
        self.map(first)
        self.apply(first)
        self.forget_source_rows()
        again = self.upload(rows)
        self.assertIn('name="different_0"', self.map(again, line_id="Name").text)
        self.assert_held_back(self.apply(again), 2)
        self.assertEqual(self.stock(), 3)

    def test_new_printing_row_under_a_recorded_reference_is_held_back(self):
        first = self.upload([self.hand_sale()], basis="already_reflected")
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        (cache / "scryfall-default-cards.json").write_text(json.dumps([{"id": OTHER_ID, "name": "Sol Ring", "set": "hoc", "collector_number": "14", "lang": "en", "finishes": ["foil"], "games": ["paper"]}]), encoding="utf-8")
        later = self.upload([self.sale(amount=1, ID=OTHER_ID, Line="", Finish="foil")], basis="already_reflected")
        self.assertIn('name="different_0"', self.map(later).text)
        self.assert_held_back(self.apply(later), 2)
        with self.app.app_context():
            self.assertEqual((Card.query.count(), ReconciliationEntry.query.count()), (1, 1))

    def test_rows_with_line_references_under_one_order_need_no_tick(self):
        other_id = self.other()
        first = self.upload([self.sale()])
        self.map(first)
        self.apply(first)
        later = self.upload([self.sale(), self.sale(amount=1, ID=OTHER_ID, Finish="foil", Line="item-2")])
        self.assertNotIn("different_", self.map(later).text)
        self.assertIn("Reconciliation saved", self.apply(later, rows=(1,)).text)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 3))

    def test_changed_automatic_match_is_held_back_when_the_reference_has_sales(self):
        other_id = self.other()
        first = self.upload([self.sale(Line="")])
        self.map(first)
        self.apply(first)
        self.forget_source_rows()
        again = self.upload([self.sale(Line="")])
        self.map(again)
        self.assert_held_back(self.apply(again, card_0=str(other_id)), 2)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 4))

    def test_only_sales_of_the_same_source_and_reference_hold_a_row_back(self):
        other_id = self.other()
        first = self.upload([self.hand_sale()])
        self.map(first)
        self.apply(first, card_0=str(self.card_id))
        for rows, settings in (([self.hand_sale(order="order-2", Qty=1)], {}), ([self.hand_sale(Qty=1)], {"source": "buylist", "source_account": "Store"})):
            with self.subTest(settings=settings):
                batch = self.upload(rows, **settings)
                self.assertNotIn("different_", self.map(batch).text)
                self.assertIn("Reconciliation saved", self.apply(batch, card_0=str(other_id)).text)
        self.assertEqual(self.stock(other_id), 2)

    def assert_source_row_repeat(self, batch_id, page, other_id, index=0, recorded="Test Card × 2"):
        """The review shows the row as recorded, and a forged apply to another printing changes nothing."""
        self.assertRegex(page.text, rf"Already recorded on \d+ \w+ \d{{4}} as {recorded}\. This row of the file was applied before")
        self.assertRegex(page.text, rf'name="apply_{index}" value="yes" disabled')
        self.assertNotIn(f'name="different_{index}"', page.text)
        before = self.records()
        ticked = self.apply(batch_id, rows=(index,), **{f"card_{index}": str(other_id), f"different_{index}": "yes"})
        self.assertIn(f"Row {index + 2}: this row of the file was applied before, so it cannot be recorded as a different item", ticked.text)
        self.assertIn("Already recorded rows are skipped", self.apply(batch_id, rows=(index,), **{f"card_{index}": str(other_id)}).text)
        self.assertEqual(self.records(), before)

    def apply_hand_sale(self, **overrides):
        first = self.upload([self.hand_sale(**overrides)])
        self.map(first)
        self.assertIn("Reconciliation saved", self.apply(first, card_0=str(self.card_id)).text)

    def test_repeated_hand_matched_row_is_recognised_without_a_printing(self):
        other_id = self.other()
        self.apply_hand_sale()
        again = self.upload([self.hand_sale()])
        page = self.map(again)
        # No printing is matched, and the row offers none of the controls that would apply it.
        self.assertRegex(page.text, r'name="card_0" data-printing-select disabled>\s*<option value="">No printing needed')
        self.assertNotIn('name="printing_0"', page.text)
        self.assertNotIn("row-blocked", page.text)
        self.assertNotIn("Review required", page.text)
        self.assertIn("A row identical to a row applied before is skipped", page.text)
        self.assert_source_row_repeat(again, page, other_id)

    def test_repeated_row_is_recognised_with_other_capitals_and_spaces(self):
        other_id = self.other()
        self.apply_hand_sale(order="Order A-1")
        again = self.upload([self.hand_sale(order="  ORDER   a-1 ")])
        self.assert_source_row_repeat(again, self.map(again), other_id)

    def assert_held_back_for_another_account(self, batch_id, page, label, card_id):
        """The review names the earlier source and asks for the tick; without it an apply changes nothing."""
        self.assertIn(f"applied before under another source or account: {label}. If it is the same sale, leave Apply unticked.", page.text)
        self.assertIn('name="different_0"', page.text)
        self.assertNotRegex(page.text, r'name="apply_0" value="yes" disabled')
        before = self.records()
        self.assertIn("Row 2: this row of the file was applied before under another source or account", self.apply(batch_id, card_0=str(card_id)).text)
        self.assertEqual(self.records(), before)

    def test_repeated_row_under_another_source_or_account_is_held_back(self):
        other_id = self.other()
        for number, settings in enumerate(({"source_account": "Second shop"}, {"source": "buylist", "source_account": "Store"})):
            with self.subTest(settings=settings):
                sale = {"order": f"order-{number}", "Qty": 1}
                self.apply_hand_sale(**sale)
                again = self.upload([self.hand_sale(**sale)], **settings)
                page = self.map(again)
                self.assertIn("Recorded sales this row may repeat (1)", page.text)
                self.assertRegex(page.text, r'Test Card</span><span class="sep-item">HOC</span><span class="sep-item">#13</span><span class="sep-item">Non-foil</span><span class="sep-item">Qty 1</span>')
                self.assertIn("choose its printing and tick", page.text)
                self.assert_held_back_for_another_account(again, page, "eBay", other_id)
                self.assertIn("Reconciliation saved", self.apply(again, card_0=str(other_id), different_0="yes").text)
                self.assertEqual((self.stock(), self.stock(other_id)), (4 - number, 3 - number))
                third = self.upload([self.hand_sale(**sale)], **settings)
                self.assert_source_row_repeat(third, self.map(third), self.card_id, recorded="Sol Ring × 1")

    def test_repeat_under_the_same_account_wins_over_a_sale_of_another_account(self):
        def upload(vendor):
            batch = self.upload([self.sale(amount=1)], source="buylist", source_account=vendor)
            return batch, self.map(batch)
        other_id = self.other()
        first, _ = upload("Store A")
        self.apply(first)
        second, _ = upload("Store B")
        self.assertIn("Reconciliation saved", self.apply(second, different_0="yes").text)
        for vendor in ("Store A", "Store B"):
            again, page = upload(vendor)
            self.assert_source_row_repeat(again, page, other_id, recorded="Test Card × 1")
        third, page = upload("Store C")
        self.assertIn("Recorded sales this row may repeat (2)", page.text)
        self.assert_held_back_for_another_account(third, page, "Buylist (Store A)", self.card_id)

    def test_row_recorded_elsewhere_and_under_this_reference_names_both(self):
        def upload(vendor):
            batch = self.upload([self.hand_sale()], source="buylist", source_account=vendor)
            return batch, self.map(batch)
        first, _ = upload("Store B")
        self.apply(first, card_0=str(self.card_id))
        self.forget_source_rows()
        second, _ = upload("Store A")
        self.assertIn("Reconciliation saved", self.apply(second, card_0=str(self.card_id)).text)
        _, page = upload("Store B")
        self.assertIn("under another source or account: Buylist (Store A). Reference order-1 also has recorded sales under this account. "
                      "If it is the same sale, leave Apply unticked.", page.text)
        self.assertIn("Recorded sales this row may repeat (2)", page.text)

    def test_equal_rows_of_two_typed_statement_references_are_two_sales(self):
        other_id = self.other()
        for reference, card_id in (("statement-1", self.card_id), ("statement-2", other_id), ("STATEMENT-2 ", other_id)):
            batch = self.upload([self.hand_sale(order="")], reference=reference)
            page = self.map(batch)
            if reference == "STATEMENT-2 ":
                self.assert_source_row_repeat(batch, page, self.card_id, recorded="Sol Ring × 2")
            else:
                self.assertNotIn("Already recorded on", page.text)
                self.assertIn("Reconciliation saved", self.apply(batch, card_0=str(card_id)).text)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 2))

    def test_repeated_row_is_recognised_with_another_mapping(self):
        other_id = self.other()
        for order, first_mapping, second_mapping in (("order-1", {"line_id": ""}, {}), ("order-2", {}, {"reference": "Name"})):
            with self.subTest(second=second_mapping):
                rows = [self.sale(order, ID="")]
                first = self.upload(rows, basis="already_reflected")
                self.map(first, **first_mapping)
                self.apply(first, card_0=str(self.card_id))
                again = self.upload(rows)
                self.assert_source_row_repeat(again, self.map(again, **second_mapping), other_id)

    def test_repeat_is_recognised_before_an_excluded_status_or_a_mapping_error(self):
        other_id = self.other()
        self.apply_hand_sale()
        for mapping in ({"eligible_statuses": "Shipped"}, {"quantity": "Name"}):
            with self.subTest(mapping=mapping):
                again = self.upload([self.hand_sale()])
                self.assert_source_row_repeat(again, self.map(again, **mapping), other_id)

    def test_equal_rows_of_one_file_are_counted(self):
        other_id = self.other()
        rows = [self.hand_sale(), self.hand_sale()]
        first = self.upload(rows)
        self.map(first)
        self.apply(first, rows=(1,), card_1=str(self.card_id))
        second = self.upload(rows)
        page = self.map(second)
        self.assert_source_row_repeat(second, page, other_id)
        self.assertNotRegex(page.text, r'name="apply_1" value="yes" disabled')
        # The first row counts although only the second is ticked, so the second is the new sale.
        self.assert_held_back(self.apply(second, rows=(1,), card_1=str(other_id)), 3)
        self.assertIn("Reconciliation saved", self.apply(second, rows=(1,), card_1=str(other_id), different_1="yes").text)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 2))
        third = self.upload(rows)
        page = self.map(third)
        self.assertRegex(page.text, r"as Sol Ring × 2\. This row of the file was applied before")
        for index in (0, 1):
            self.assert_source_row_repeat(third, page, other_id, index)

    def test_row_with_one_changed_unmapped_cell_is_held_back_not_recognised(self):
        other_id = self.other()
        first = self.upload([self.sale(ID="", Name="Sol Ring", Line="tracking 1")])
        self.map(first, line_id="")
        self.apply(first, card_0=str(self.card_id))
        changed = self.upload([self.sale(ID="", Name="Sol Ring", Line="tracking 2")])
        page = self.map(changed, line_id="")
        self.assertNotIn("applied before and will not", page.text)
        self.assertIn('name="different_0"', page.text)
        self.assert_held_back(self.apply(changed, card_0=str(other_id)), 2)
        self.assertIn("Reconciliation saved", self.apply(changed, card_0=str(other_id), different_0="yes").text)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 2))
        with self.app.app_context():
            self.assertEqual(len({row.key for row in ReconciliationSourceRow.query}), 2)

    def test_sale_without_a_stored_source_row_keeps_the_earlier_repeat_rules(self):
        other_id = self.other()
        self.apply_hand_sale()
        with self.app.app_context():
            self.assertEqual(ReconciliationSourceRow.query.one().entry_id, ReconciliationEntry.query.one().id)
        self.forget_source_rows()
        exact, hand = self.upload([self.sale(Line="")]), self.upload([self.hand_sale()])
        self.assertIn("Already recorded; this row will not be applied again.", self.map(exact).text)
        self.assertIn("Already recorded rows are skipped", self.apply(exact).text)
        self.assertIn('name="different_0"', self.map(hand).text)
        self.assert_held_back(self.apply(hand, card_0=str(other_id)), 2)
        self.assertEqual((self.stock(), self.stock(other_id)), (3, 4))

    def test_only_an_applied_sale_stores_a_source_row(self):
        snapshot = self.upload([self.sale()], source="collectr", kind="snapshot")
        self.map(snapshot)
        self.assertIn("Reconciliation saved", self.apply(snapshot).text)
        self.assertEqual(self.records()[2:], (1, 0))
        # The first row is accepted, the second one exceeds the count and refuses the whole apply.
        refused = self.upload([self.sale("a", 1), self.sale("b", 9)])
        self.map(refused)
        self.assertIn("disposal exceeds owned quantity", self.apply(refused, rows=(0, 1)).text)
        self.assertEqual(self.records()[2:], (1, 0))
        self.apply(refused, rows=(0,))
        self.assertEqual(self.records()[2:], (2, 1))

    def test_repeat_is_read_from_the_ledger_when_the_review_is_applied(self):
        other_id = self.other()
        open_review = self.upload([self.hand_sale()])
        self.assertNotIn("Already recorded on", self.map(open_review).text)
        self.apply_hand_sale()
        before = self.records()
        self.assertIn("Already recorded rows are skipped", self.apply(open_review, card_0=str(other_id)).text)
        self.assertIn("Row 2: this row of the file was applied before", self.apply(open_review, card_0=str(other_id), different_0="yes").text)
        self.assertEqual(self.records(), before)

    def test_disposal_preview_without_source_rows_is_out_of_date(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        with self.app.app_context():
            stored = db.session.get(ReconciliationBatch, batch)
            preview = json.loads(stored.preview_json)
            del preview["rows"][0]["source_row"]
            stored.preview_json = json.dumps(preview)
            db.session.commit()
        self.assertIn("This review is out of date or already applied", self.apply(batch).text)
        self.assertEqual(self.stock(), 5)
        # The refused apply reloads the review, which writes a current preview.
        self.assertIn("Reconciliation saved", self.apply(batch).text)

    def test_startup_adds_the_source_row_table_and_keeps_the_ledger(self):
        path = Path(self.directory.name) / "older.sqlite"
        config = {"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path.as_posix()}", "MARKET_PRICING_ENABLED": False}

        def start(check):
            app = create_app(config)
            with app.app_context():
                try:
                    check()
                finally:
                    db.session.remove()
                    db.engine.dispose()

        def record_sale():
            card = Card(scryfall_id=OTHER_ID, name="Sol Ring", set_code="hoc", set_name="Test Set", collector_number="14", rarity="rare", finish="foil", finish_display="Foil", quantity=4)
            batch = ReconciliationBatch(source="ebay", kind="disposal", observed_on=date(2026, 1, 1), filename="a.csv", content_hash="0", raw_json="{}")
            db.session.add_all([card, batch])
            db.session.flush()
            db.session.add(ReconciliationEntry(batch_id=batch.id, card_id=card.id, source_scope="ebay:", kind="disposal", printing_key="0", event_key="0", signature="0", reference="order-1", quantity=1, before_quantity=5, after_quantity=4))
            db.session.commit()

        def check_upgraded():
            self.assertEqual(ReconciliationSourceRow.query.count(), 0)
            self.assertEqual((Card.query.one().quantity, ReconciliationEntry.query.one().reference), (4, "order-1"))

        start(record_sale)
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("DROP TABLE reconciliation_source_row")
            connection.commit()
        start(check_upgraded)

    def test_cleared_printing_on_a_matched_row_is_rejected(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        page = self.apply(batch, card_0="")
        self.assertIn("Choose a printing from the inventory list.", page.text)
        self.assertEqual(self.stock(), 5)
        with self.app.app_context():
            self.assertEqual(ReconciliationEntry.query.count(), 0)

    def test_review_is_rejected_if_inventory_or_preview_changed(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        with self.app.app_context():
            old_token = db.session.get(ReconciliationBatch, batch).preview_token
            card = db.session.get(Card, self.card_id)
            card.quantity = 4
            db.session.commit()
        self.apply(batch)
        self.assertEqual(self.stock(), 4)
        page = self.apply(batch, preview_token=old_token)
        self.assertIn("out of date", page.text)
        self.assertEqual(self.stock(), 4)

    def test_commit_failure_rolls_back_inventory_links_batch_and_ledger(self):
        batch = self.upload([self.sale()])
        self.map(batch)
        with self.app.app_context():
            obj = db.session.get(ReconciliationBatch, batch)
            form = {"preview_token": obj.preview_token, "confirmed": "yes", "apply_0": "yes"}
            with patch.object(db.session, "commit", side_effect=RuntimeError("failed")):
                with self.assertRaisesRegex(RuntimeError, "failed"):
                    apply_review(obj, form)
            self.assertEqual(db.session.get(Card, self.card_id).quantity, 5)
            self.assertEqual(GoalCardPrinting.query.filter_by(card_id=self.card_id).one().quantity, 5)
            self.assertEqual(ReconciliationEntry.query.count(), 0)
            self.assertEqual(db.session.get(ReconciliationBatch, batch).state, "review")

    def test_new_snapshot_printing_requires_cached_metadata(self):
        batch = self.upload([self.sale(ID=OTHER_ID)], source="collectr", kind="snapshot")
        self.map(batch)
        self.apply(batch)
        with self.app.app_context():
            self.assertEqual(Card.query.count(), 1)
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        metadata = {"id": OTHER_ID, "name": "Other Card", "set": "tst", "set_name": "Test", "collector_number": "7", "rarity": "rare", "lang": "en", "finishes": ["nonfoil"], "games": ["paper"]}
        (cache / "scryfall-default-cards.json").write_text(json.dumps([metadata]), encoding="utf-8")
        self.client.get(f"/reconcile/{batch}/review")
        self.apply(batch)
        with self.app.app_context():
            self.assertEqual(Card.query.filter_by(scryfall_id=OTHER_ID).one().quantity, 2)

    def test_source_namespaces_keep_buylist_vendors_separate(self):
        for vendor in ("Store A", "Store B"):
            batch = self.upload([self.sale(amount=1)], source="buylist", source_account=vendor)
            page = self.map(batch)
            if vendor == "Store B":
                # An equal row of another vendor may be the same sale, so it needs the tick.
                self.assert_held_back_for_another_account(batch, page, "Buylist (Store A)", self.card_id)
                self.assertEqual(self.stock(), 4)
                self.apply(batch, different_0="yes")
            else:
                self.apply(batch)
        self.assertEqual(self.stock(), 3)

    def test_manual_cached_printing_match_is_previewed_before_application(self):
        batch = self.upload([self.sale(ID="")], basis="already_reflected")
        self.map(batch)
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        metadata = {"id": OTHER_ID, "name": "Previously sold card", "set": "tst", "collector_number": "7", "lang": "en", "finishes": ["foil"], "games": ["paper"]}
        (cache / "scryfall-default-cards.json").write_text(json.dumps([metadata]), encoding="utf-8")
        page = self.client.post(f"/reconcile/{batch}/review", data={
            "csrf_token": self.csrf, "action": "match", "printing_0": OTHER_ID, "printing_finish_0": "foil",
        }, follow_redirects=True)
        self.assertIn("Previously sold card", page.text)
        with self.app.app_context():
            self.assertEqual(Card.query.count(), 1)
        self.apply(batch)
        with self.app.app_context():
            card = Card.query.filter_by(scryfall_id=OTHER_ID).one()
            self.assertEqual((card.quantity, card.finish), (0, "foil"))

    def test_already_reflected_absent_printing_is_recorded_at_zero_stock(self):
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        metadata = {"id": OTHER_ID, "name": "Sold Card", "set": "tst", "set_name": "Test", "collector_number": "7", "rarity": "rare", "lang": "en", "finishes": ["nonfoil"], "games": ["paper"]}
        (cache / "scryfall-default-cards.json").write_text(json.dumps([metadata]), encoding="utf-8")
        for _ in range(2):
            batch = self.upload([self.sale(ID=OTHER_ID)], basis="already_reflected")
            self.map(batch)
            self.apply(batch)
        self.assertEqual(self.stock(), 5)
        with self.app.app_context():
            self.assertEqual(Card.query.filter_by(scryfall_id=OTHER_ID).one().quantity, 0)
            self.assertEqual(ReconciliationEntry.query.count(), 1)

    def test_csrf_is_required_and_export_is_downloadable(self):
        self.assertEqual(self.client.post("/reconcile", data={}).status_code, 400)
        response = self.client.get("/reconcile/inventory.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        records = list(csv.DictReader(io.StringIO(response.text)))
        self.assertEqual(records[0]["Quantity"], "5")

    def test_multiple_historical_sales_create_only_one_absent_printing(self):
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir(exist_ok=True)
        metadata = {"id": OTHER_ID, "name": "Sold Card", "set": "tst", "collector_number": "7", "lang": "en", "finishes": ["nonfoil"], "games": ["paper"]}
        (cache / "scryfall-default-cards.json").write_text(json.dumps([metadata]), encoding="utf-8")
        batch = self.upload([self.sale(order, ID=OTHER_ID) for order in ("a", "b", "c")], basis="already_reflected")
        self.map(batch)
        page = self.apply(batch, rows=(0, 1, 2))
        self.assertIn("Reconciliation saved", page.text)
        with self.app.app_context():
            cards = Card.query.filter(Card.scryfall_id.startswith(OTHER_ID)).all()
            self.assertEqual(len(cards), 1)
            self.assertEqual(cards[0].quantity, 0)
            entries = ReconciliationEntry.query.order_by(ReconciliationEntry.id).all()
            self.assertEqual(len(entries), 3)
            self.assertEqual({entry.card_id for entry in entries}, {cards[0].id})
            self.assertEqual([(entry.before_quantity, entry.after_quantity) for entry in entries], [(0, 0)] * 3)
