import gzip
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from decimal import Decimal

from bs4 import BeautifulSoup
from flask import template_rendered

from cardchart import create_app
from cardchart.goal_definitions import goal_entry_versions
from cardchart.performance import record_observation
from cardchart.models import Card, CollectionGoal, GoalCard, GoalCardPrinting, GuideObservation, PriceSnapshot, db
from cardchart.pricing import load_scryfall_price_index, price_for_printing
from cardchart.scryfall_bulk import CACHE_JSON, CACHE_META, bulk_cards_path


class CollectorRouteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": False})
        self.app.instance_path = self.directory.name
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
        self.directory.cleanup()

    def test_binder_keeps_manifest_pockets_and_focus_across_filters(self):
        path = "/goals/japanese-mystical-archive"
        with self.app.app_context():
            ids = [card.id for card in CollectionGoal.query.filter_by(slug="japanese-mystical-archive").one().cards]
        for selected_filter in ("all", "owned", "missing"):
            response = self.client.get(f"{path}?view=binder&filter={selected_filter}&page=2")
            self.assertEqual(response.status_code, 200)
            soup = BeautifulSoup(response.data, "html.parser")
            pockets = soup.select("article.goal-pocket")
            self.assertEqual([p["id"] for p in pockets], [f"card-{value}" for value in ids[9:18]])
        focused = self.client.get(f"{path}?view=binder&focus={ids[20]}")
        self.assertIn(b"Page 3 of 8", focused.data)
        self.assertIn(f'id="card-{ids[20]}"', focused.text)
        export = self.client.get(f"{path}/exports/cardmarket-wants.txt")
        self.assertEqual(len(export.text.splitlines()), 65)

    def test_dashboard_values_inventory_once_and_does_not_invent_history(self):
        with self.app.app_context():
            card = Card(scryfall_id="11111111-1111-4111-8111-111111111111", name="Tracked card", set_code="tst", set_name="Test", collector_number="1", rarity="rare", finish="nonfoil", finish_display="Non-foil", quantity=2)
            db.session.add(card)
            db.session.flush()
            db.session.add(PriceSnapshot(card=card, source="cardmarket_uk", price_gbp=99999, source_url="https://example.test"))
            for number in range(2):
                goal = CollectionGoal(slug=f"mirror-{number}", name=f"Mirror {number}")
                entry = GoalCard(goal=goal, stable_key="card", position=1, name=card.name, accepted_scryfall_ids=card.scryfall_id)
                db.session.add(GoalCardPrinting(goal_card=entry, card=card, scryfall_id=card.scryfall_id, set_code="tst", collector_number="1", finish="nonfoil", language="en", quantity=2))
            db.session.commit()
        self.app.config["MARKET_PRICING_ENABLED"] = True
        with patch("cardchart.routes.load_scryfall_price_index", return_value={"11111111-1111-4111-8111-111111111111": {"prices": {"eur": "10.00"}}}), patch("cardchart.routes.load_eur_to_gbp_rate", return_value={"rate": "0.85", "rate_date": "2026-11-06"}):
            for path in ("/", "/performance", "/performance?movers=fallers"):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                soup = BeautifulSoup(response.data, "html.parser")
                content = soup.get_text()
                self.assertEqual(soup.select_one(".hero-value-amount").get_text(strip=True), "≈ £17.00")
                self.assertNotIn("99999", content)
                self.assertIn("No collection value snapshots yet", content)

    def test_guide_refresh_requires_csrf_and_reports_failure(self):
        self.assertEqual(self.client.post("/guides/refresh").status_code, 400)
        self.client.get("/inventory")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        with patch("cardchart.routes.load_bulk_lookup", side_effect=requests.Timeout("timeout")):
            response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": "/inventory"}, follow_redirects=True)
        self.assertIn(b"Guide refresh failed", response.data)
        self.assertNotIn(b"guide data updated", response.data)

    def test_guide_refresh_uses_bulk_pipeline_and_distinguishes_unchanged(self):
        self.client.get("/inventory")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        with patch("cardchart.routes.load_bulk_lookup") as bulk, patch("cardchart.routes.load_eur_to_gbp_rate", return_value={"rate": "0.85", "rate_date": "2026-11-06"}):
            response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": "/inventory"}, follow_redirects=True)
        bulk.assert_called_once_with(refresh=True)
        self.assertIn(b"unchanged upstream", response.data)

    def test_malformed_refresh_retains_guide_cache_and_records_no_observation(self):
        self.app.config["MARKET_PRICING_ENABLED"] = True
        printing = "11111111-1111-4111-8111-111111111111"
        cache = Path(self.directory.name) / "scryfall"
        cache.mkdir()
        valid = {"id": printing, "prices": {"eur": "10.00", "eur_foil": None}}
        old_cards = json.dumps([valid]).encode()
        old_meta = json.dumps({"updated_at": "2026-01-01T00:00:00Z"}).encode()
        (cache / CACHE_JSON).write_bytes(old_cards)
        (cache / CACHE_META).write_bytes(old_meta)
        with self.app.app_context():
            db.session.add(Card(scryfall_id=printing, name="Tracked card", set_code="tst", set_name="Test", collector_number="1", rarity="rare", finish="nonfoil", finish_display="Non-foil", quantity=1))
            db.session.commit()
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        invalid_cards = [
            {**valid, "prices": "malformed"},
            {**valid, "prices": []},
            *({**valid, "prices": {"eur": value}} for value in ({}, [], True, 10, "bad", "NaN", "-1")),
            {**valid, "prices": {"eur_foil": []}},
            {**valid, "purchase_uris": "malformed"},
        ]
        cases = [(card, "2026-01-02T00:00:00Z") for card in invalid_cards]
        cases += [(valid, value) for value in ("bad", "2026-01-02", {}, (datetime.now(timezone.utc)+timedelta(days=1)).isoformat())]
        for card, timestamp in cases:
            with self.subTest(card=card, timestamp=timestamp):
                (cache / CACHE_JSON).write_bytes(old_cards)
                (cache / CACHE_META).write_bytes(old_meta)
                self.app.extensions.pop("cardchart_scryfall_prices", None)
                metadata = {"data": [{"type": "default_cards", "updated_at": timestamp, "jsonl_download_uri": "https://data.scryfall.io/cards.jsonl.gz"}]}
                responses = [Mock(json=Mock(return_value=metadata)), Mock(content=gzip.compress(json.dumps(card).encode()+b"\n"))]
                with patch("cardchart.scryfall_bulk.requests.get", side_effect=responses):
                    response = self.client.post("/guides/refresh", data={"csrf_token":token,"return_to":"/reconcile"}, follow_redirects=True)
                self.assertIn(b"Guide refresh failed", response.data)
                self.assertNotIn(b"guide data updated", response.data)
                self.assertNotIn(b"Collection observation saved", response.data)
                self.assertEqual((cache/CACHE_META).read_bytes(), old_meta)
                self.assertEqual(bulk_cards_path(cache).read_bytes(), old_cards)
                with self.app.app_context():
                    self.assertEqual(GuideObservation.query.count(), 0)
                    price = price_for_printing(printing, "nonfoil", load_scryfall_price_index([printing]), {"rate":"1"})
                    self.assertEqual(price["gbp"], "10.00")


TODAY = datetime.now(timezone.utc).date().isoformat()
SOURCE = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
RATE = {"rate": "1", "rate_date": TODAY, "fetched_on": TODAY}


class DashboardContextTests(unittest.TestCase):
    """Home and Performance aggregates through the real routes on an isolated database."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": True})
        self.app.instance_path = self.directory.name
        self.client = self.app.test_client()
        self.rendered = []
        template_rendered.connect(self.record, self.app)

    def tearDown(self):
        template_rendered.disconnect(self.record, self.app)
        with self.app.app_context():
            db.session.remove()
        self.directory.cleanup()

    def record(self, sender, template, context, **extra):
        self.rendered.append((template.name, context))

    def get(self, path, prices=None, metadata=None, goal_index=None):
        self.rendered.clear()
        patches = [
            patch("cardchart.routes.load_scryfall_price_index", return_value=prices or {}),
            patch("cardchart.routes.load_eur_to_gbp_rate", return_value=RATE),
            patch("cardchart.routes.load_goal_price_index", return_value=goal_index or {}),
        ]
        if metadata is not None:
            patches.append(patch("cardchart.routes.guide_metadata", return_value=metadata))
        for item in patches:
            item.start()
        try:
            response = self.client.get(path)
        finally:
            for item in reversed(patches):
                item.stop()
        self.assertEqual(response.status_code, 200)
        return response, self.rendered[-1][1]

    def seed_inventory(self):
        """Twelve priced lines across sets, rarities and finishes, one unpriced line, then a baseline observation."""
        rows = []
        for number in range(12):
            rows.append({
                "id": f"00000000-0000-4000-8000-{number:012d}", "name": f"Card {number:02d}",
                "set_code": ("ltr", "dmu", "neo")[number % 3], "set_name": ("Lord", "Dominaria", "Neon")[number % 3],
                "number": str(100 + number), "rarity": ("mythic", "rare", "common", "uncommon")[number % 4],
                "finish": "foil" if number % 2 else "nonfoil", "quantity": number % 3 + 1,
                "before": f"{10 + number}.00", "after": f"{10 + number + (number - 6) * (number % 5 + 1)}.00",
            })
        unpriced = {"id": "00000000-0000-4000-8000-999999999999", "name": "Unpriced line", "set_code": "ltr", "set_name": "Lord",
                    "number": "999", "rarity": "rare", "finish": "nonfoil", "quantity": 4}
        with self.app.app_context():
            for row in rows + [unpriced]:
                db.session.add(Card(scryfall_id=row["id"], name=row["name"], set_code=row["set_code"], set_name=row["set_name"],
                                    collector_number=row["number"], rarity=row["rarity"], finish=row["finish"],
                                    finish_display="Foil" if row["finish"] == "foil" else "Non-foil", quantity=row["quantity"]))
            db.session.flush()
            record_observation(self.index(rows, "before"), RATE, SOURCE)
            db.session.commit()
        return rows, unpriced

    @staticmethod
    def index(rows, column):
        return {row["id"]: {"prices": {"eur_foil" if row["finish"] == "foil" else "eur": row[column]}} for row in rows}

    def test_breakdown_totals_top_holdings_and_sorted_movers(self):
        rows, unpriced = self.seed_inventory()
        _response, context = self.get("/", prices=self.index(rows, "after"))
        portfolio = Decimal(context["portfolio"]["gbp"])
        expected = sum(Decimal(row["after"]) * row["quantity"] for row in rows)
        self.assertEqual(portfolio, expected)
        breakdown = context["breakdown"]
        self.assertEqual(Decimal(breakdown["total_gbp"]), portfolio)
        self.assertEqual(breakdown["line_count"], 12)
        for key in ("set", "rarity", "finish"):
            with self.subTest(group=key):
                self.assertEqual(sum(Decimal(item["gbp"]) for item in breakdown[key]), portfolio)
                self.assertEqual(sum(item["line_count"] for item in breakdown[key]), 12)
                values = [Decimal(item["gbp"]) for item in breakdown[key]]
                self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual({item["label"] for item in breakdown["rarity"]}, {"Mythic", "Rare", "Common", "Uncommon"})
        self.assertEqual({item["label"] for item in breakdown["finish"]}, {"Foil", "Non-foil"})

        holdings = context["top_holdings"]
        self.assertEqual(len(holdings), 5)
        values = [Decimal(view["line_gbp"]) for view in holdings]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertNotIn(unpriced["name"], [view["card"].name for view in holdings])
        best = max(rows, key=lambda row: Decimal(row["after"]) * row["quantity"])
        self.assertEqual(holdings[0]["card"].name, best["name"])

        movers = context["performance"]["movers"]
        self.assertEqual(len(movers), 12)
        changes = [abs(Decimal(mover["change_gbp"])) for mover in movers]
        self.assertEqual(changes, sorted(changes, reverse=True))
        first = movers[0]
        row = next(row for row in rows if row["name"] == first["card"].name)
        self.assertEqual(first["identity"], f"{row['set_code'].upper()} · #{row['number']} · {'Foil' if row['finish'] == 'foil' else 'Non-foil'}")
        self.assertTrue(all(Decimal(mover["change_gbp"]) > 0 for mover in context["mover_preview"]["gainers"]))
        self.assertTrue(all(Decimal(mover["change_gbp"]) < 0 for mover in context["mover_preview"]["fallers"]))

        response, context = self.get("/performance", prices=self.index(rows, "after"))
        soup = BeautifulSoup(response.data, "html.parser")
        items = soup.select("ol.mover-list > li")
        self.assertEqual(len(items), 10)
        self.assertEqual(items[0].select_one(".rank-label").get_text(strip=True), movers[0]["card"].name)
        self.assertIn(movers[0]["identity"], items[0].get_text())
        self.assertIn("Show all 12 movers", soup.get_text())
        bars = [float(mover["bar_percent"]) for mover in context["mover_rows"]]
        self.assertEqual(bars[0], 100.0)
        self.assertEqual(bars, sorted(bars, reverse=True))
        response, context = self.get("/performance?show=all", prices=self.index(rows, "after"))
        self.assertTrue(context["show_all"])
        self.assertEqual(len(BeautifulSoup(response.data, "html.parser").select("ol.mover-list > li")), 12)
        self.assertIn('href="/performance?movers=all#movers">Show top 10', response.text)
        _response, context = self.get("/performance?movers=fallers", prices=self.index(rows, "after"))
        self.assertEqual(context["selected_movers"], "fallers")
        self.assertTrue(context["mover_rows"])
        self.assertTrue(all(Decimal(mover["change_gbp"]) < 0 for mover in context["mover_rows"]))

    def test_goal_views_match_the_goal_page_summary(self):
        with self.app.app_context():
            goal = CollectionGoal.query.filter_by(slug="middle-earth-classic-artists").one()
            versions = [version for card in goal.cards[:5] for version in goal_entry_versions(goal.slug, card.stable_key)]
        goal_index = {version.scryfall_id: {"prices": {"eur": "2.50", "eur_foil": "4.00"}} for version in versions}
        _response, home = self.get("/", goal_index=goal_index)
        _response, goals_page = self.get("/goals", goal_index=goal_index)
        _response, detail = self.get("/goals/middle-earth-classic-artists", goal_index=goal_index)
        view = next(item for item in home["goal_views"] if item["goal"].slug == "middle-earth-classic-artists")
        self.assertEqual(view["owned"], detail["price_summary"]["owned"])
        self.assertEqual(view["missing"], detail["price_summary"]["missing"])
        self.assertIsNotNone(view["missing"]["gbp"])
        self.assertLess(view["missing"]["priced_count"], view["missing"]["card_count"])
        self.assertEqual(view["drop_status"], detail["price_drops"]["status"])
        self.assertIsNone(view["drop_count"], "no comparison exists yet")
        self.assertEqual((view["owned_count"], view["total_count"], view["remaining"]), (view["goal"].owned_count, view["goal"].total_count, view["goal"].total_count - view["goal"].owned_count))
        self.assertEqual([item["goal"].slug for item in goals_page["goal_views"]], [item["goal"].slug for item in home["goal_views"]])

    def test_empty_home_shows_onboarding_and_no_zero_value(self):
        response, context = self.get("/")
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertEqual(context["portfolio"]["inventory_count"], 0)
        self.assertEqual([h.get_text(strip=True) for h in soup.select(".onboarding-title")], ["Import cards", "Refresh guides", "Add a goal"])
        primary = soup.select("main .btn-primary")
        self.assertEqual([(link.get_text(strip=True), link["href"]) for link in primary], [("Import cards", "/upload")])
        self.assertIsNone(soup.select_one(".hero-value-amount"))
        self.assertIsNone(soup.select_one("form.refresh-form"))
        self.assertIsNone(soup.select_one("[data-history-chart]"))
        self.assertNotIn("£0.00", soup.get_text())

    def test_stale_notice_appears_only_when_guides_are_stale(self):
        rows, _unpriced = self.seed_inventory()
        fresh = {"source_updated_at": SOURCE, "stale": False}
        stale = {"source_updated_at": "2026-12-10T05:30:00+00:00", "stale": True}
        response, _context = self.get("/", prices=self.index(rows, "after"), metadata=fresh)
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertIsNone(soup.select_one(".stale-notice"))
        self.assertIsNotNone(soup.select_one(".hero-refresh"))
        response, _context = self.get("/", prices=self.index(rows, "after"), metadata=stale)
        notice = BeautifulSoup(response.data, "html.parser").select_one(".stale-notice")
        self.assertIsNotNone(notice)
        self.assertIn("10 Dec 2026", notice.get_text())
        self.assertIsNotNone(notice.select_one("svg.icon-warning"))
        self.assertIsNotNone(notice.select_one("form.refresh-form button[type=submit]"))

    def test_period_change_and_snapshot_table_follow_recorded_history(self):
        rows, _unpriced = self.seed_inventory()
        with self.app.app_context():
            record_observation(self.index(rows, "after"), RATE, SOURCE)
            db.session.commit()
        response, context = self.get("/", prices=self.index(rows, "after"))
        history = context["history"]
        self.assertEqual(len(history), 2)
        change = Decimal(history[1]["gbp"]) - Decimal(history[0]["gbp"])
        self.assertEqual(context["period"]["change_gbp"], f"{change:.2f}")
        self.assertEqual(context["history_rows"][0]["change_gbp"], f"{change:.2f}")
        self.assertIsNone(context["history_rows"][-1]["change_gbp"])
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertEqual(len(soup.select("details.chart-table tbody tr")), 2)
        self.assertIsNone(soup.select_one(".chart-readout[aria-live], .chart-readout [aria-live]"), "the readout itself is not a live region")
        self.assertEqual([node.get("data-chart-status") for node in soup.select(".history-chart [aria-live]")], [""])


if __name__ == "__main__":
    unittest.main()
