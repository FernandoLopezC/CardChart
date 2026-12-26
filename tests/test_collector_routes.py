import gzip
import io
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
from cardchart.importer import REQUIRED_HEADERS
from cardchart.performance import record_observation
from cardchart.models import Card, CollectionGoal, GoalCard, GoalCardPrinting, GuideObservation, GuideObservationValue, PriceSnapshot, QuantityLot, db
from cardchart.pricing import load_scryfall_price_index, price_for_printing
from cardchart.scryfall_bulk import CACHE_JSON, CACHE_META, ScryfallBulkLookup, bulk_cards_path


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
                # Home leads with the hero value; Performance leads with the same value in its first stat tile.
                value = soup.select_one(".hero-value-amount") or soup.select_one(".performance-stats .stat-value")
                self.assertEqual(value.get_text(strip=True), "≈ £17.00")
                self.assertNotIn("99999", content)
                self.assertIn("No collection value snapshots yet", content)

    def test_every_state_changing_form_route_requires_the_session_token(self):
        printing = "11111111-1111-4111-8111-111111111111"
        with self.app.app_context():
            goal = CollectionGoal.query.filter_by(slug="japanese-mystical-archive").one()
            card = goal.cards[0]
            card_id = card.id
            db.session.add(GoalCardPrinting(goal_card=card, scryfall_id=printing, set_code="tst", collector_number="1", finish="nonfoil", language="en", quantity=1))
            db.session.commit()
        quick_update = f"/goals/japanese-mystical-archive/cards/{card_id}/quick-update"
        csv = (",".join(REQUIRED_HEADERS) + f"\n{printing},Test Card,tst,Test,1,rare,nonfoil,Non-foil,1\n").encode()
        upload = lambda **fields: {**fields, "csv_file": (io.BytesIO(csv), "cards.csv")}
        self.client.get("/reconcile")  # A token exists in the session, but none is submitted.
        for path, data in (
            ("/goals/new", {"slug": "no-token"}),
            ("/goals/new/refresh-bulk", {}),
            ("/goals/new/draft/review", {}),
            ("/goals/new/draft/discard", {}),
            (quick_update, {"status": "missing"}),
            ("/upload", upload()),
            ("/upload", upload(csrf_token="wrong")),
        ):
            with self.subTest(path=path), patch("cardchart.routes.load_bulk_lookup") as bulk:
                self.assertEqual(self.client.post(path, data=data).status_code, 400)
                bulk.assert_not_called()
        with self.app.app_context():
            self.assertEqual(GoalCardPrinting.query.filter_by(goal_card_id=card_id).count(), 1)
            self.assertEqual(Card.query.count(), 0)

        # The same upload imports once it carries the token the page renders.
        page = BeautifulSoup(self.client.get("/upload").data, "html.parser")
        token = page.select_one('input[name="csrf_token"]')["value"]
        lookup = ScryfallBulkLookup([{"id": printing, "name": "Test Card", "set": "tst", "collector_number": "1", "lang": "en"}])
        with patch("cardchart.importer.load_bulk_lookup", return_value=lookup):
            response = self.client.post("/upload", data=upload(csrf_token=token))
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(Card.query.count(), 1)

    def test_guide_refresh_requires_csrf_and_reports_failure(self):
        self.assertEqual(self.client.post("/guides/refresh").status_code, 400)
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        with patch("cardchart.routes.load_bulk_lookup", side_effect=requests.Timeout("timeout")):
            response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": "/inventory"}, follow_redirects=True)
        self.assertIn(b"Guide refresh failed", response.data)
        self.assertNotIn(b"Guide prices updated", response.data)

    def test_guide_refresh_return_to_stays_on_this_site(self):
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        with patch("cardchart.routes.load_bulk_lookup", side_effect=requests.Timeout("timeout")):
            for destination in ("/\t/evil.example", "/inventory\r\nX: y", "//evil.example", "https://evil.example"):
                response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": destination})
                self.assertEqual((response.status_code, response.location), (302, "/"), destination)
            response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": "/inventory?q=a b"})
            self.assertEqual(response.location, "/inventory?q=a%20b")

    def test_guide_refresh_uses_bulk_pipeline_and_distinguishes_unchanged(self):
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            token = session["reconciliation_csrf"]
        with patch("cardchart.routes.load_bulk_lookup") as bulk, patch("cardchart.routes.load_eur_to_gbp_rate", return_value={"rate": "0.85", "rate_date": "2026-11-06"}):
            response = self.client.post("/guides/refresh", data={"csrf_token": token, "return_to": "/inventory"}, follow_redirects=True)
        bulk.assert_called_once_with(refresh=True)
        self.assertIn(b"Scryfall has no newer prices", response.data)
        self.assertIn(b"ECB exchange rate from 6\xc2\xa0Nov\xc2\xa02026.", response.data)
        self.assertNotIn(b"2026-11-06", response.data)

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
                self.assertNotIn(b"Guide prices updated", response.data)
                self.assertNotIn(b"collection value is recorded on the chart", response.data)
                self.assertEqual((cache/CACHE_META).read_bytes(), old_meta)
                self.assertEqual(bulk_cards_path(cache).read_bytes(), old_cards)
                with self.app.app_context():
                    self.assertEqual(GuideObservation.query.count(), 0)
                    price = price_for_printing(printing, "nonfoil", load_scryfall_price_index([printing]), {"rate":"1"})
                    self.assertEqual(price["gbp"], "10.00")


TODAY = datetime.now(timezone.utc).date().isoformat()
SOURCE = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
RATE = {"rate": "1", "rate_date": TODAY, "fetched_on": TODAY}


class RouteContextCase(unittest.TestCase):
    """Real routes on an isolated database, with the price index and FX patched at the route boundary."""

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



class DashboardContextTests(RouteContextCase):
    """Home and Performance aggregates through the real routes on an isolated database."""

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
        # The identity parts render as separate items; CSS draws the separators so none starts or ends a line.
        identity_items = [item.get_text(strip=True) for item in items[0].select(".rank-meta:not(.mover-values) .sep-item")]
        self.assertEqual(identity_items, movers[0]["identity"].split(" · "))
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

    def test_performance_leads_with_one_stat_row_and_counts_unchanged_movers(self):
        rows, _unpriced = self.seed_inventory()
        response, context = self.get("/performance", prices=self.index(rows, "after"))
        soup = BeautifulSoup(response.data, "html.parser")
        stats = soup.select(".performance-stats > .stat")
        self.assertEqual([stat.select_one(".stat-label").get_text(strip=True) for stat in stats],
                         ["Collection guide value", "Period change", "Since added"])
        self.assertIn("Not profit.", stats[2].get_text())
        self.assertEqual(stats[2]["href"], "#since-title")
        self.assertEqual(soup.select_one("#since-title").get_text(strip=True), "Movers since added")
        # Card 06 keeps its starting guide price: it is neither a gainer nor a faller.
        counts = context["mover_counts"]
        self.assertEqual(counts["all"] - counts["gainers"] - counts["fallers"], 1)
        self.assertEqual(soup.select_one(".mover-filters .mover-unchanged").get_text(strip=True), "1 unchanged")
        chips = {chip.get_text(" ", strip=True).split(" ")[0]: chip for chip in soup.select(".mover-filters nav.chip-row a.chip")}
        self.assertIsNone(chips["All"].select_one(".chip-count"), "the All chip carries no count")
        self.assertEqual(chips["Gainers"].select_one(".chip-count").get_text(), str(counts["gainers"]))
        self.assertEqual(chips["Fallers"].select_one(".chip-count").get_text(), str(counts["fallers"]))
        self.assertIn("Bar length is compressed so small changes stay visible.", soup.get_text())
        # Two-column breakdown: sets on one side, rarity and finish stacked on the other.
        self.assertEqual(soup.select_one(".breakdown > .breakdown-group .breakdown-title").get_text(strip=True), "By set")
        self.assertEqual([title.get_text(strip=True) for title in soup.select(".breakdown > .breakdown-side .breakdown-title")],
                         ["By rarity", "By finish"])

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

    def hold_nothing_after_two_snapshots(self):
        """Record two value snapshots, then reconcile every held copy away (quantity 0)."""
        rows, _unpriced = self.seed_inventory()
        with self.app.app_context():
            record_observation(self.index(rows, "after"), RATE, SOURCE)
            for card in Card.query.all():
                card.quantity = 0
            db.session.commit()
        return rows

    def assert_recorded_history(self, soup, shown):
        if shown:
            self.assertIsNotNone(soup.select_one("[data-history-chart]"), "recorded history stays visible")
            self.assertEqual(len(soup.select("details.chart-table tbody[data-snapshot-rows] tr")), 2)
            self.assertIsNone(soup.select_one("[data-history-chart][data-period-target]"), "no hero value to update")
        else:
            self.assertIsNone(soup.select_one(".history-section"))
            self.assertIsNone(soup.select_one("details.chart-table"))

    def test_home_without_held_cards_keeps_recorded_history(self):
        response, context = self.get("/")
        empty_soup = BeautifulSoup(response.data, "html.parser")
        self.assertIn("Start your collection", empty_soup.select_one("h1").get_text())
        self.assert_recorded_history(empty_soup, shown=False)
        rows = self.hold_nothing_after_two_snapshots()
        response, context = self.get("/", prices=self.index(rows, "after"))
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertEqual(context["portfolio"]["inventory_count"], 0)
        self.assertEqual(soup.select(".onboarding-title"), [], "first-use onboarding is replaced when history exists")
        self.assertIn("No cards held right now", soup.select_one(".empty-state-title").get_text())
        self.assertNotIn("Start your collection", soup.get_text())
        self.assertNotIn("while cards were held", soup.get_text())
        self.assertNotIn("track holdings again", soup.get_text())
        self.assertIn("snapshots show values as recorded at each date", soup.select_one(".history-head .section-sub").get_text())
        self.assertIsNone(soup.select_one(".hero-value-amount"))
        self.assertNotIn("£0.00", soup.get_text())
        self.assert_recorded_history(soup, shown=True)

    def test_performance_without_held_cards_keeps_recorded_history(self):
        response, _context = self.get("/performance")
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertIn("No cards to measure yet", soup.select_one(".empty-state-title").get_text())
        self.assertIn("Import your collection first.", soup.select_one(".empty-state-text").get_text())
        self.assert_recorded_history(soup, shown=False)
        rows = self.hold_nothing_after_two_snapshots()
        response, context = self.get("/performance", prices=self.index(rows, "after"))
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertEqual(context["portfolio"]["inventory_count"], 0)
        self.assertIn("No cards held right now", soup.select_one(".empty-state-title").get_text())
        self.assertNotIn("Import your collection first", soup.get_text())
        self.assertNotIn("while cards were held", soup.get_text())
        self.assertNotIn("track holdings again", soup.get_text())
        self.assertIn("snapshots show values as recorded at each date", soup.select_one(".history-head .section-sub").get_text())
        self.assertIsNone(soup.select_one(".performance-stats"))
        self.assert_recorded_history(soup, shown=True)

    def test_zero_holding_observation_uses_neutral_empty_copy(self):
        """Reconciling away final copies records a 0-card observation; copy stays truthful for it."""
        rows = self.hold_nothing_after_two_snapshots()
        with self.app.app_context():
            record_observation(self.index(rows, "after"), RATE, SOURCE)
            db.session.commit()
        for path in ("/", "/performance"):
            with self.subTest(path=path):
                response, context = self.get(path, prices=self.index(rows, "after"))
                soup = BeautifulSoup(response.data, "html.parser")
                self.assertEqual(context["portfolio"]["inventory_count"], 0)
                self.assertIn("No cards held right now", soup.select_one(".empty-state-title").get_text())
                self.assertNotIn("while cards were held", soup.get_text())
                self.assertNotIn("track holdings again", soup.get_text())
                self.assertIn("snapshots show values as recorded at each date", soup.select_one(".history-head .section-sub").get_text())
                table_rows = soup.select("details.chart-table tbody[data-snapshot-rows] tr")
                self.assertEqual(len(table_rows), 3)
                self.assertIn("£0.00", table_rows[0].get_text(), "newest row shows the recorded zero-holding observation")

    def test_stale_notice_appears_only_when_guides_are_stale(self):
        rows, _unpriced = self.seed_inventory()
        fresh = {"source_updated_at": SOURCE, "stale": False}
        stale = {"source_updated_at": "2026-12-10T05:30:00+00:00", "stale": True}
        response, _context = self.get("/", prices=self.index(rows, "after"), metadata=fresh)
        soup = BeautifulSoup(response.data, "html.parser")
        self.assertIsNone(soup.select_one(".stale-banner"))
        self.assertIsNone(soup.select_one(".trust-line .badge-warn"))
        self.assertIsNotNone(soup.select_one(".hero-refresh"))
        with self.app.app_context():
            card_id = Card.query.filter_by(name="Card 05").one().id
        # One stale presentation on every priced page: the banner above the value block with the exact
        # date and one secondary Refresh guides button; the trust line keeps a Stale badge by the date.
        for path in ("/", "/performance", "/inventory", f"/cards/{card_id}"):
            with self.subTest(path=path):
                response, _context = self.get(path, prices=self.index(rows, "after"), metadata=stale)
                soup = BeautifulSoup(response.data, "html.parser")
                banners = soup.select(".stale-banner")
                self.assertEqual(len(banners), 1)
                notice = banners[0]
                self.assertIn("Guide prices were last updated on 10 Dec 2026.", notice.get_text())
                self.assertIsNotNone(notice.select_one("svg.icon-warning"))
                self.assertIsNotNone(notice.select_one("form.refresh-form button.btn-secondary[type=submit]"))
                self.assertEqual(len(soup.select("main form.refresh-form")), 1, "the banner holds the only refresh button")
                updated = soup.select_one(".trust-line .trust-item .nowrap")
                self.assertIn("10 Dec 2026", updated.get_text())
                self.assertIsNotNone(updated.select_one(".badge-warn"), "the Stale badge stays on the Updated date's line")
                self.assertIsNone(soup.select_one(".stale-notice, .collection-stale"))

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
        table_rows = soup.select("details.chart-table tbody[data-snapshot-rows] tr")
        self.assertEqual(len(table_rows), 2)
        # Every snapshot row is in the HTML with its date, so the script can filter by range and expand in place.
        self.assertTrue(all(row.get("data-observed-at") for row in table_rows))
        self.assertTrue(all(cell.get("data-label") for row in table_rows for cell in row.select("td")))
        toggle = soup.select_one("details.chart-table button[data-snapshot-toggle]")
        self.assertIsNotNone(toggle)
        self.assertTrue(toggle.has_attr("hidden"), "the script shows the toggle only when there are more than 10 rows")
        self.assertIn("2 snapshots", soup.select_one("[data-snapshot-count]").get_text())
        self.assertIsNone(soup.select_one(".chart-readout[aria-live], .chart-readout [aria-live]"), "the readout itself is not a live region")
        self.assertEqual([node.get("data-chart-status") for node in soup.select(".history-chart [aria-live]")], [""])
        # At rest the readout names the range only; the hero above already shows the value and change.
        readout = soup.select_one(".chart-readout")
        self.assertEqual(readout["data-readout-state"], "rest")
        self.assertEqual(readout.select_one("[data-readout-value]").get_text(), "")
        self.assertIn("2 snapshots", readout.get_text())
        self.assertNotIn("£", readout.get_text())

    def test_period_change_starts_at_the_first_priced_snapshot(self):
        from cardchart.routes import period_change

        history = [{"observed_at": "a", "gbp": None}, {"observed_at": "b", "gbp": "10.00"}, {"observed_at": "c", "gbp": "12.50"}]
        self.assertEqual(period_change(history), {"since": "b", "change_gbp": "2.50", "percent": "25.00"})
        self.assertIsNone(period_change(history[:2])["change_gbp"])

    def test_error_pages_keep_the_site_layout_and_a_way_back(self):
        missing = self.client.get("/no-such-page")
        expired = self.client.post("/upload", data={})
        for response, status, text in ((missing, 404, "Page not found"), (expired, 400, "This form expired")):
            soup = BeautifulSoup(response.data, "html.parser")
            self.assertEqual(response.status_code, status)
            self.assertIn(text, soup.select_one("main h1").get_text() + soup.select_one("main").get_text())
            self.assertIsNotNone(soup.select_one("nav a[href='/']"), "site navigation is present")
            self.assertIsNotNone(soup.select_one("main a.btn[href]"), "a way back is offered")

    def test_non_ascii_form_token_is_refused_not_an_error(self):
        self.client.get("/reconcile")  # the token is compared only when the session holds one
        self.assertEqual(self.client.post("/upload", data={"csrf_token": "caf\u00e9"}).status_code, 400)

    def test_error_page_offers_only_a_plain_same_site_way_back(self):
        for referer, expected in (("http://localhost/upload", "/upload"), ("http://localhost/goals/x?view=binder&page=2", "/goals/x?view=binder&page=2"), ("http://localhost//evil.example/x", None), ("http://localhost/\\evil.example", None), ("http://evil.example/upload", None), ("http://[bad", None)):
            with self.subTest(referer=referer):
                response = self.client.post("/upload", data={"csrf_token": "caf\u00e9"}, headers={"Referer": referer})
                self.assertEqual(response.status_code, 400)
                link = BeautifulSoup(response.data, "html.parser").select_one("main a.btn-primary")
                self.assertEqual(link["href"] if link else None, expected)

class CollectionPageTests(RouteContextCase):
    """Collection filters, sorts, list view and pagination, and card detail, through the real routes."""

    def collection(self, query="", rows=None):
        rows = rows if rows is not None else self.rows
        response, context = self.get(f"/inventory{query}", prices=self.index(rows, "after"))
        return BeautifulSoup(response.data, "html.parser"), context

    def setUp(self):
        super().setUp()
        self.rows, self.unpriced = self.seed_inventory()

    @staticmethod
    def line_total(rows):
        return sum((Decimal(row["after"]) * row["quantity"] for row in rows), Decimal("0"))

    def test_each_filter_alone_and_with_search_keeps_the_whole_collection_total(self):
        whole = self.line_total(self.rows)
        cases = {
            "?finish=foil": [row for row in self.rows if row["finish"] == "foil"],
            "?finish=nonfoil": [row for row in self.rows if row["finish"] == "nonfoil"] + [self.unpriced],
            "?rarity=mythic": [row for row in self.rows if row["rarity"] == "mythic"],
            "?set=ltr": [row for row in self.rows if row["set_code"] == "ltr"] + [self.unpriced],
            "?priced=no": [self.unpriced],
            "?q=Card+0&finish=foil": [row for row in self.rows if row["finish"] == "foil" and row["name"].startswith("Card 0")],
            "?q=Card&rarity=rare&set=dmu": [row for row in self.rows if row["rarity"] == "rare" and row["set_code"] == "dmu"],
            "?finish=bogus&rarity=nope&set=zzz&priced=yes": self.rows + [self.unpriced],
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                soup, context = self.collection(query)
                self.assertEqual(Decimal(context["inventory_total"]), whole, "whole-collection total keeps its scope")
                self.assertEqual(context["inventory_count"], 13)
                self.assertEqual({view["card"].name for view in context["card_views"]}, {row["name"] for row in expected})
                matching = context["matching_total"]
                self.assertEqual(matching["line_count"], len(expected))
                self.assertEqual(matching["quantity"], sum(row["quantity"] for row in expected))
                priced = [row for row in expected if "after" in row]
                self.assertEqual(matching["gbp"], f"{self.line_total(priced):.2f}" if priced else None)
                self.assertEqual(matching["unpriced_count"], len(expected) - len(priced))
                self.assertIn(f"≈ {whole:,.2f}".replace("≈ ", "≈ £"), soup.select_one(".collection-summary").get_text())
        soup, context = self.collection("?set=ltr")
        results = soup.select_one(".collection-results").get_text(" ", strip=True)
        # Cards first, then lines, as in the whole-collection summary.
        cards = context["matching_total"]["quantity"]
        items = [item.get_text(" ", strip=True) for item in soup.select(".collection-results .sep-item")]
        self.assertEqual(items[:2], [f"{cards} matching {'card' if cards == 1 else 'cards'}", "5 lines"])
        self.assertIn("1 unpriced line is not counted", results)
        self.assertEqual(context["active_filters"][0]["remove_url"], "/inventory")
        self.assertIn("whole collection", soup.select_one(".collection-summary").get_text())

    def test_facet_counts_follow_the_search_and_other_filters(self):
        _soup, context = self.collection("?rarity=mythic")
        finish = {item["value"]: (item["label"], item["count"]) for item in context["facets"]["finish"]}
        mythic = [row for row in self.rows if row["rarity"] == "mythic"]
        self.assertEqual(finish["all"], ("All", len(mythic)))
        self.assertEqual(finish["foil"][1], sum(1 for row in mythic if row["finish"] == "foil"))
        rarity = {item["value"]: item["count"] for item in context["facets"]["rarity"]}
        self.assertEqual(rarity[""], 13, "a dimension's own filter does not narrow its counts")
        self.assertEqual(list(rarity), ["", "mythic", "rare", "uncommon", "common"])
        sets = {item["value"]: item["count"] for item in context["facets"]["set"]}
        self.assertEqual(sets, {code: sum(1 for row in mythic if row["set_code"] == code) for code in ("ltr", "dmu", "neo")})
        self.assertEqual(context["facets"]["unpriced"], 0)
        self.assertEqual(context["filter_count"], 1)
        # The All chips carry no count; every other chip shows its matching count.
        for group in ("finish", "rarity"):
            with self.subTest(group=group):
                chips = _soup.select(f'#collection-filters [aria-labelledby="filter-{group}"] a.chip')
                self.assertTrue(chips)
                self.assertTrue(chips[0].get_text(strip=True).startswith("All"))
                self.assertIsNone(chips[0].select_one(".chip-count"))
                self.assertTrue(all(chip.select_one(".chip-count") for chip in chips[1:]))

        with self.app.app_context():
            db.session.add(Card(scryfall_id="00000000-0000-4000-8000-888888888888", name="Etched line", set_code="neo",
                                set_name="Neon", collector_number="430", rarity="mythic", finish="etched",
                                finish_display="Etched foil", quantity=1))
            db.session.commit()
        soup, context = self.collection("?finish=foil")
        labels = {item["value"]: item["label"] for item in context["facets"]["finish"]}
        self.assertEqual(labels["foil"], "Foil and etched foil", "etched groups with foil and the label uses the badge's words")
        self.assertIn("Etched line", {view["card"].name for view in context["card_views"]})
        chip = soup.select_one('.active-filters a[href="/inventory"]')
        self.assertIn("Foil and etched foil", chip.get_text())
        badges = {badge.get_text(strip=True) for badge in soup.select(".card-tile .tile-holding .badge")}
        self.assertIn("Etched foil", badges)
        self.assertEqual(soup.select(".card-tile .badge-accent"), [], "finish is a neutral badge, never teal")

    def test_filter_badge_counts_panel_filters_and_controls_need_no_inline_script(self):
        soup, _context = self.collection("?q=a&finish=foil")
        chips = soup.select(".active-filters .chip-remove")
        self.assertEqual(len(chips), 2, "search and finish both show as removable chips")
        # The badge sits on the Filters panel toggle, so it counts only the filters inside the panel.
        self.assertEqual(soup.select_one(".filter-toggle .filter-count").get_text(), "1")
        soup, _context = self.collection("?q=a")
        self.assertIsNone(soup.select_one(".filter-toggle .filter-count"), "a search alone is not a panel filter")
        self.assertEqual(len(soup.select(".active-filters .chip-remove")), 1)
        self.assertEqual(soup.select("script:not([src])"), [s for s in soup.select("head script:not([src])")], "no inline script in the page body")
        self.assertIsNone(soup.select_one("[onchange]"))
        self.assertEqual({select["name"] for select in soup.select("select[data-auto-submit]")}, {"sort", "set"})
        self.assertIsNotNone(soup.select_one("#collection-filters[data-collapse-on-phone]"))
        # Phones show Filters after search, so its button comes there in the page; the panel it opens follows the form.
        controls = soup.select('#collection-tools :is(input[type="search"], button[aria-controls], select, .collection-views a)')
        self.assertEqual([control.get("name") or control.get("aria-controls") or control.get_text() for control in controls], ["q", "collection-filters", "sort", "Grid", "List"])
        self.assertIn('type="submit"', str(soup.select_one("form#collection-tools noscript")), "Apply stays available without scripts")

    def test_new_sorts_and_unpriced_lines_last(self):
        units = {row["name"]: Decimal(row["after"]) for row in self.rows}
        for sort, reverse in (("unit-desc", True), ("unit-asc", False)):
            with self.subTest(sort=sort):
                rows = sorted(self.rows, key=lambda row: (units[row["name"]], row["name"]), reverse=reverse)
                expected = [row["name"] for row in rows] + [self.unpriced["name"]]
                _soup, context = self.collection(f"?sort={sort}")
                self.assertEqual([view["card"].name for view in context["card_views"]], expected)
        _soup, context = self.collection("?sort=price-asc")
        self.assertEqual(context["card_views"][-1]["card"].name, self.unpriced["name"])
        with self.app.app_context():
            card = Card.query.filter_by(name="Card 05").one()
            card.created_at = datetime(2030, 1, 1)
            db.session.commit()
        _soup, context = self.collection("?sort=added-desc")
        self.assertEqual(context["card_views"][0]["card"].name, "Card 05")
        self.assertEqual(context["selected_sort"], "added-desc")

    def test_list_view_and_pagination_keep_every_parameter(self):
        with self.app.app_context():
            for number in range(15):
                db.session.add(Card(scryfall_id=f"extra-{number}", name=f"Extra {number:02d}", set_code="ltr", set_name="Lord",
                                    collector_number=str(500 + number), rarity="common", finish="nonfoil",
                                    finish_display="Non-foil", quantity=1))
            db.session.commit()
        soup, context = self.collection("?view=list&finish=nonfoil&sort=name-desc&q=a")
        self.assertEqual(context["selected_view"], "list")
        self.assertEqual(context["total_pages"], 2)
        self.assertEqual(len(soup.select(".card-list article.card-row")), 20)
        self.assertEqual(soup.select(".card-tile"), [])
        row = soup.select_one("article.card-row")
        self.assertIsNotNone(row.select_one(".card-row-unit"))
        self.assertIsNotNone(row.select_one("a.card-row-link[href^='/cards/']"))
        # Phone rows have no column heads, so each figure carries its own label; multi-copy rows add the unit price.
        for article, view in zip(soup.select("article.card-row"), context["card_views"]):
            quantity = view["card"].quantity
            value_label = article.select_one(".card-row-value .row-label").get_text(strip=True)
            self.assertEqual(value_label, f"Line value, {quantity}\u00a0{'copy' if quantity == 1 else 'copies'}", "one form, copy count always shown and kept on one line")
            self.assertEqual(article.select_one(".card-row-delta .row-label").get_text(strip=True), "Since added")
            each = article.select_one(".row-each")
            if quantity > 1 and view["price"]["gbp"] is not None:
                self.assertIn("each", each.get_text())
            else:
                self.assertIsNone(each)
        links = [link["href"] for link in soup.select(".pagination a.page-link")]
        self.assertTrue(links)
        for href in links:
            self.assertIn("view=list", href)
            self.assertIn("finish=nonfoil", href)
            self.assertIn("sort=name-desc", href)
            self.assertIn("q=a", href)
        current = soup.select_one('.collection-views a[aria-current]')
        self.assertEqual(current.get_text(strip=True), "List")
        grid = soup.select_one('.collection-views a:not([aria-current])')["href"]
        self.assertNotIn("view=", grid)
        self.assertIn("finish=nonfoil", grid)
        soup, context = self.collection("?view=list&finish=nonfoil&sort=name-desc&q=a&page=2")
        self.assertEqual(context["page"], 2)
        self.assertEqual(len(soup.select("article.card-row")), context["total_results"] - 20)

    def test_tile_labels_line_value_and_since_added_change(self):
        soup, context = self.collection("?sort=price-desc")
        view = context["card_views"][0]
        self.assertIsNotNone(view["movement"])
        tile = soup.select_one("article.card-tile")
        text = tile.get_text(" ", strip=True)
        self.assertIn(f"×{view['card'].quantity}", text)
        if view["card"].quantity > 1:
            self.assertIn("each", tile.select_one(".card-tile-price").get_text())
        self.assertIn("since added", text)
        self.assertEqual(tile.select_one(".inspector-title").get_text(strip=True), view["card"].name)
        self.assertEqual(tile.select_one("[data-close-dialog]")["aria-label"], "Close inspector")
        soup, _context = self.collection("?priced=no")
        self.assertIn("No guide price", soup.select_one(".card-tile-price").get_text())

    def test_empty_states(self):
        soup, _context = self.collection("?q=zzzz&finish=foil")
        empty = soup.select_one(".empty-state")
        self.assertIn("“zzzz”", empty.get_text())
        self.assertEqual(empty.select_one("a.btn-primary")["href"], "/inventory")
        # The sentence does not repeat the heading; with a filter set, both links clear everything.
        self.assertTrue(empty.select_one(".empty-state-text").get_text(" ", strip=True).startswith("Nothing in your collection matches"))
        self.assertIn("or clear them.", empty.get_text())
        self.assertEqual(empty.select_one("a.btn-primary").get_text(strip=True), "Clear all")
        self.assertEqual(soup.select_one(".active-filters .clear-all").get_text(strip=True), "Clear all")
        # Only a search term: both links name the search.
        soup, _context = self.collection("?q=zzzz")
        empty = soup.select_one(".empty-state")
        self.assertIn("“zzzz”. Try another name, set, number or finish, or clear the search.", empty.get_text(" ", strip=True))
        self.assertEqual(empty.select_one("a.btn-primary").get_text(strip=True), "Clear search")
        self.assertEqual(soup.select_one(".active-filters .clear-all").get_text(strip=True), "Clear search")
        with self.app.app_context():
            QuantityLot.query.delete()
            GuideObservationValue.query.delete()
            Card.query.delete()
            db.session.commit()
        soup, _context = self.collection(rows=[])
        empty = soup.select_one(".empty-state")
        self.assertEqual(empty.select_one("a.btn-primary")["href"], "/upload")
        self.assertIsNone(soup.select_one(".toolbar"))
        self.assertNotIn("£0.00", soup.get_text())


class CardDetailTests(RouteContextCase):
    def setUp(self):
        super().setUp()
        self.rows, self.unpriced = self.seed_inventory()
        with self.app.app_context():
            self.card_id = Card.query.filter_by(name="Card 05").one().id
            self.unpriced_id = Card.query.filter_by(name=self.unpriced["name"]).one().id

    def detail(self, card_id, rows=None):
        response, context = self.get(f"/cards/{card_id}", prices=self.index(rows or self.rows, "after"))
        return BeautifulSoup(response.data, "html.parser"), context

    def test_history_comes_from_stored_observations(self):
        soup, context = self.detail(self.card_id)
        self.assertEqual(len(context["card_history"]), 1)
        self.assertIsNone(soup.select_one("[data-history-chart]"))
        self.assertIn("One guide price recorded", soup.get_text())
        with self.app.app_context():
            record_observation(self.index(self.rows, "after"), RATE, SOURCE)
            db.session.commit()
            stored = [value.gbp_unit for value in GuideObservationValue.query.filter_by(card_id=self.card_id).order_by(GuideObservationValue.id)]
        soup, context = self.detail(self.card_id)
        points = json.loads(soup.select_one("[data-history-chart]")["data-points"])
        self.assertEqual([Decimal(point["gbp"]) for point in points], stored)
        self.assertEqual(soup.select_one("[data-history-chart]")["data-subject"], "card")
        # history-chart.js finds its plot as the chart's one svg[role=img]; the readout icons are svgs too.
        plots = soup.select("[data-history-chart] svg[role=img]")
        self.assertEqual(len(plots), 1)
        self.assertIsNotNone(plots[0].find_parent(class_="chart-body"))
        self.assertEqual(soup.select_one("#history-title").get_text(strip=True), "Guide price history")
        self.assertNotIn("Collection value", soup.select_one(".history-section").get_text())
        self.assertEqual(len(soup.select("details.chart-table tbody tr")), 2)
        with self.app.app_context():
            fresh = Card(scryfall_id="00000000-0000-4000-8000-777777777777", name="New line", set_code="dmu", set_name="Dominaria",
                         collector_number="1", rarity="rare", finish="nonfoil", finish_display="Non-foil", quantity=1)
            db.session.add(fresh)
            db.session.commit()
            fresh_id = fresh.id
        soup, context = self.detail(fresh_id)
        self.assertEqual(context["card_history"], [])
        self.assertIn("No guide prices recorded for this card yet", soup.get_text())
        self.assertIsNone(soup.select_one("[data-history-chart]"))

    def test_lots_and_since_added_change(self):
        row = next(row for row in self.rows if row["name"] == "Card 05")
        soup, context = self.detail(self.card_id)
        before, after, quantity = Decimal(row["before"]), Decimal(row["after"]), row["quantity"]
        change = (after - before) * quantity
        self.assertEqual(Decimal(context["movement"]["change_gbp"]), change)
        lots = context["lots"]
        self.assertEqual(len(lots), 1)
        self.assertEqual((lots[0]["original_quantity"], lots[0]["remaining_quantity"]), (quantity, quantity))
        self.assertEqual(Decimal(lots[0]["baseline_gbp"]), before)
        self.assertEqual(Decimal(lots[0]["change_gbp"]), change)
        self.assertEqual([head.get_text(strip=True) for head in soup.select(".holdings-table thead th")],
                         ["Added", "Copies held", "Guide value when added", "Guide value now", "Change"])
        cells = [cell.get_text(" ", strip=True) for cell in soup.select(".holdings-table tbody tr > *")]
        self.assertIn(f"{quantity} of {quantity} added", cells[1])
        self.assertIn("each", cells[2])
        self.assertIn(f"£{before:.2f}", cells[2])
        self.assertIn(f"£{after:.2f}", cells[3])
        self.assertIn(f"£{abs(change):.2f}", cells[4])
        # The recorded date under the starting value shows only when it differs from the Added date.
        baseline_date = soup.select_one(".holdings-table tbody tr > :nth-child(3) small")
        repeated = lots[0]["baseline_at"].date() == lots[0]["tracked_at"].date()
        self.assertEqual(baseline_date is None, repeated)

    def test_goal_links_and_cardmarket_link(self):
        soup, _context = self.detail(self.card_id)
        self.assertIsNone(soup.select_one("[data-cardmarket-link]"))
        self.assertIn("This card does not count towards any goal yet.", soup.get_text())
        self.assertNotIn("ownership record", soup.get_text())
        with self.app.app_context():
            card = db.session.get(Card, self.card_id)
            card.cardmarket_url = "https://www.cardmarket.com/en/Magic/Products/Singles/test"
            goal = CollectionGoal(slug="test-goal", name="Test goal")
            entry = GoalCard(goal=goal, stable_key="card-05", position=3, name=card.name, accepted_scryfall_ids=card.scryfall_id)
            db.session.add(GoalCardPrinting(goal_card=entry, card=card, scryfall_id=card.scryfall_id, set_code=card.set_code,
                                            collector_number=card.collector_number, finish=card.finish, language="en", quantity=1))
            db.session.commit()
            entry_id = entry.id
        soup, context = self.detail(self.card_id)
        market = soup.select_one("[data-cardmarket-link]")
        self.assertEqual(market["href"], "https://www.cardmarket.com/en/Magic/Products/Singles/test")
        self.assertEqual(market["rel"], ["noopener", "noreferrer"])
        self.assertEqual([link["goal"].slug for link in context["goal_links"]], ["test-goal"])
        href = soup.select_one(".goal-links a")["href"]
        self.assertEqual(href, f"/goals/test-goal?focus={entry_id}#card-{entry_id}")
        self.assertIn("Test goal", soup.select_one(".goal-links").get_text())

    def test_unpriced_card_says_unavailable_and_never_zero(self):
        soup, context = self.detail(self.unpriced_id)
        self.assertIsNone(context["view"]["price"]["gbp"])
        self.assertIsNone(context["movement"])
        self.assertEqual(soup.select_one(".hero-value-amount").get_text(strip=True), "No guide price")
        self.assertIn("exact printing and finish", soup.select_one(".card-detail-why").get_text())
        self.assertNotIn("£0.00", soup.get_text())

    def test_archived_sources_have_readable_labels(self):
        with self.app.app_context():
            card = db.session.get(Card, self.card_id)
            db.session.add(PriceSnapshot(card=card, source="ebay_uk", price_gbp=12.5, source_url="https://example.test/1", title="Listing"))
            db.session.add(PriceSnapshot(card=card, source="cardmarket_uk", price_gbp=14, source_url="https://example.test/2", title="Other"))
            db.session.commit()
        soup, _context = self.detail(self.card_id)
        sources = [cell.get_text(strip=True) for cell in soup.select(".archive-table td[data-label=Source]")]
        self.assertEqual(sorted(sources), ["Cardmarket UK", "eBay UK"])
        self.assertIn("currency uncertain", soup.select_one(".archive-table").get_text())
        self.assertNotIn("ebay_uk", soup.select_one(".archive-table").get_text())


if __name__ == "__main__":
    unittest.main()
