"""Rendered Goals library and goal detail pages, through the real routes on an isolated database."""
import json
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from cardchart import create_app
from cardchart.goal_definitions import goal_entry_versions
from cardchart.models import CollectionGoal, GoalCard, GoalCardPrinting, db
from cardchart.scryfall_bulk import CACHE_JSON, CACHE_META

HOC = "middle-earth-classic-artists"
SOA = "japanese-mystical-archive"
QUICK_FIELDS = {"csrf_token", "filter", "page", "view", "version", "status"}


class GoalPageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": False})
        self.app.instance_path = self.temp.name
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp.cleanup()

    def soup(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return BeautifulSoup(response.data, "html.parser")

    def token(self, client=None):
        client = client or self.client
        client.get("/reconcile")
        with client.session_transaction() as session:
            return session["reconciliation_csrf"]

    def card_ids(self, slug):
        with self.app.app_context():
            return [card.id for card in CollectionGoal.query.filter_by(slug=slug).one().cards]

    def own(self, slug, positions):
        """Mark goal cards owned through the real quick-update route."""
        ids = self.card_ids(slug)
        for position in positions:
            with self.app.app_context():
                card = CollectionGoal.query.filter_by(slug=slug).one().cards[position]
                version = goal_entry_versions(slug, card.stable_key)[0].key
            response = self.client.post(f"/goals/{slug}/cards/{ids[position]}/quick-update", data={"csrf_token": self.token(), "status": "owned", "version": version})
            self.assertEqual(response.status_code, 302)

    def test_quick_save_confirmation_names_the_card_and_the_saved_status(self):
        card_id = self.card_ids(HOC)[0]
        with self.app.app_context():
            card = CollectionGoal.query.filter_by(slug=HOC).one().cards[0]
            name, version = card.name, goal_entry_versions(HOC, card.stable_key)[0]
        path = f"/goals/{HOC}/cards/{card_id}/quick-update"
        owned = BeautifulSoup(self.client.post(path, data={"csrf_token": self.token(), "status": "owned", "version": version.key}, follow_redirects=True).data, "html.parser")
        self.assertEqual(owned.select_one("[data-toast-region] .notice-body").get_text(" ", strip=True), f"{name} saved as Owned ({version.label}).")
        missing = BeautifulSoup(self.client.post(path, data={"csrf_token": self.token(), "status": "missing"}, follow_redirects=True).data, "html.parser")
        self.assertEqual(missing.select_one("[data-toast-region] .notice-body").get_text(" ", strip=True), f"{name} marked Missing.")
        self.assertNotIn("Collection updated", missing.get_text())

    def test_library_renders_one_shared_card_per_goal_with_the_goal_page_numbers(self):
        self.own(HOC, [0, 1, 2])
        library = self.soup("/goals")
        cards = library.select("article.goal-card")
        with self.app.app_context():
            goals = CollectionGoal.query.order_by(CollectionGoal.id).all()
            expected = {goal.name: (goal.slug, goal.owned_count, goal.total_count, goal.percentage) for goal in goals}
        self.assertEqual(len(cards), len(expected))
        for card in cards:
            title = card.select_one("h2.goal-card-title a")
            slug, owned, total, percent = expected[title.get_text(strip=True)]
            self.assertEqual(title["href"], f"/goals/{slug}")
            self.assertEqual(card.select_one(".goal-card-meta").get_text(" ", strip=True), f"{owned} of {total} owned {percent}%")
            cost = card.select_one(".goal-card-cost").get_text(" ", strip=True)
            self.assertTrue(cost.startswith(f"{total - owned} to go"), cost)
            self.assertIsNotNone(card.select_one(".goal-card-action"))
            detail = self.soup(f"/goals/{slug}")
            figure = detail.select_one(".goal-progress-figure").get_text(" ", strip=True)
            self.assertTrue(figure.startswith(f"{percent}% {owned} of {total} owned"), figure)
        add = library.select_one(".page-header .btn-primary")
        self.assertEqual((add.get_text(strip=True), add["href"]), ("Add goal", "/goals/new"))

    def test_home_and_library_render_the_same_goal_card(self):
        home = self.soup("/").select("article.goal-card")
        library = self.soup("/goals").select("article.goal-card")
        if not home:
            self.skipTest("Home shows no goal cards without inventory")
        normalise = lambda card: re.sub(r"<(/?)h[23]", r"<\1h", str(card))
        self.assertEqual([normalise(card) for card in home], [normalise(card) for card in library])

    def test_library_without_goals_offers_add_goal(self):
        with self.app.app_context():
            for goal in CollectionGoal.query.all():
                db.session.delete(goal)
            db.session.commit()
        page = self.soup("/goals")
        self.assertIsNone(page.select_one("article.goal-card"))
        empty = page.select_one(".empty-state")
        self.assertEqual(empty.select_one(".btn-primary")["href"], "/goals/new")

    def test_filter_chip_counts_match_the_filtered_results(self):
        self.own(SOA, [0, 3, 30])
        for selected in ("all", "missing", "owned"):
            page = self.soup(f"/goals/{SOA}?filter={selected}")
            chips = {re.search(r"filter=(\w+)", chip["href"]).group(1): chip for chip in page.select("nav.goal-chips a.chip")}
            self.assertEqual(set(chips), {"all", "missing", "owned", "drops"})
            self.assertIsNone(chips["drops"].select_one("[data-chip-count]"), "no comparison yet, so no count")
            shown = int(page.select_one(".goal-page-info").get_text().split()[0])
            if selected == "all":
                self.assertIsNone(chips[selected].select_one("[data-chip-count]"), "the All chip carries no count")
            else:
                self.assertEqual(int(chips[selected].select_one("[data-chip-count]").get_text()), shown, selected)
            self.assertEqual(chips[selected].get("aria-current"), "page")
        counts = [int(self.soup(f"/goals/{SOA}").select_one(f'nav.goal-chips a[href*="filter={value}"] [data-chip-count]').get_text()) for value in ("missing", "owned")]
        self.assertEqual(counts, [62, 3])
        self.assertEqual(self.soup(f"/goals/{SOA}").select_one(".goal-page-info").get_text().split()[0], "65")

    def test_binder_aside_lists_the_missing_pockets_and_opens_their_inspectors(self):
        page = self.soup(f"/goals/{HOC}?view=binder&page=1")
        missing = [p for p in page.select("article.goal-pocket") if "is-missing" in p["class"]]
        links = page.select(".binder-aside .binder-missing-list a[data-open-pocket]")
        self.assertEqual(len(links), len(missing))
        for link, pocket in zip(links, missing):
            card_id = pocket["id"].split("-")[1]
            self.assertEqual(link["href"], f"#card-{card_id}")
            self.assertEqual(link["data-open-pocket"], f"inspect-{card_id}")
            self.assertIsNotNone(page.select_one(f'button[data-open-dialog="inspect-{card_id}"]'))
            price = link.select_one(".binder-missing-price").get_text(strip=True)
            self.assertTrue(price.startswith("≈ £") or price == "No guide price", price)
            # Each name carries the in-page link chevron that marks it as opening the inspector.
            self.assertIsNotNone(link.select_one("svg.icon-chevron-right[aria-hidden=true]"))

    def test_card_identity_uses_the_shared_separator_form(self):
        page = self.soup(f"/goals/{HOC}")
        meta = page.select_one("article.goal-pocket .card-tile-meta .sep-list")
        items = [item.get_text(strip=True) for item in meta.select(".sep-item")]
        self.assertEqual(items[0], "HOC")
        self.assertTrue(items[1].startswith("#"))

    def test_binder_keeps_nine_manifest_pockets_and_marks_non_matching_ones(self):
        self.own(HOC, [9, 11, 17])
        ids = self.card_ids(HOC)
        owned = {ids[9], ids[11], ids[17]}
        for selected in ("all", "missing", "owned"):
            page = self.soup(f"/goals/{HOC}?view=binder&filter={selected}&page=2")
            pockets = page.select("article.goal-pocket")
            self.assertEqual([p["id"] for p in pockets], [f"card-{value}" for value in ids[9:18]])
            self.assertEqual([p.select_one(".pocket-number").get_text() for p in pockets], [f"Pocket {n}" for n in range(10, 19)])
            dimmed = {int(p["id"].split("-")[1]) for p in pockets if "is-filtered-out" in p["class"]}
            expected = set() if selected == "all" else (set(ids[9:18]) - owned if selected == "owned" else owned)
            self.assertEqual(dimmed, expected, selected)
            note = page.select_one(".goal-highlight-note")
            self.assertEqual(note is None, selected == "all")
            if note:
                self.assertIn("highlighted", note.get_text())
        drops = self.soup(f"/goals/{HOC}?view=binder&filter=drops")
        self.assertEqual(len(drops.select("article.goal-pocket")), 9)
        self.assertEqual(len(drops.select("article.goal-pocket.is-filtered-out")), 9, "no comparison: nothing matches")

    def test_pagination_and_view_switch_keep_view_filter_and_position(self):
        page = self.soup(f"/goals/{SOA}?filter=missing&page=2")
        links = [a["href"] for a in page.select("nav.goal-cards-pager a")]
        self.assertEqual([a.get_text(" ", strip=True) for a in page.select("nav.goal-cards-pager a.goal-step")], ["Previous: page 1", "Next: page 3"])
        self.assertTrue(links)
        for href in links:
            self.assertIn("view=cards", href)
            self.assertIn("filter=missing", href)
            self.assertTrue(href.endswith("#checklist"))
        first = page.select_one("article.goal-pocket")["id"].split("-")[1]
        binder_link = page.select_one('nav.segmented a[href*="view=binder"]')["href"]
        self.assertIn("filter=missing", binder_link)
        self.assertIn(f"focus={first}", binder_link)
        self.assertTrue(binder_link.endswith(f"#card-{first}"))

        binder = self.soup(f"/goals/{SOA}?view=binder&filter=owned&page=2")
        steps = {a.get_text(" ", strip=True): a["href"] for a in binder.select("nav.binder-pager a.binder-step")}
        self.assertEqual(set(steps), {"Previous: page 1", "Next: page 3"})
        self.assertIn("page=1", steps["Previous: page 1"])
        self.assertIn("page=3", steps["Next: page 3"])
        numbered = binder.select("nav.binder-pager ol a.page-link")
        self.assertEqual([a.get_text() for a in numbered], [str(n) for n in range(1, 9)])
        self.assertEqual(binder.select_one('nav.binder-pager a[aria-current="page"]').get_text(), "2")
        for href in list(steps.values()) + [a["href"] for a in numbered]:
            self.assertIn("view=binder", href)
            self.assertIn("filter=owned", href)

    def test_inspector_form_posts_the_same_quick_update_fields(self):
        ids = self.card_ids(HOC)
        page = self.soup(f"/goals/{HOC}?view=binder&filter=missing&page=1")
        dialog = page.select_one(f"dialog#inspect-{ids[2]}")
        form = dialog.select_one("form")
        self.assertEqual(form["method"], "post")
        self.assertEqual(form["action"], f"/goals/{HOC}/cards/{ids[2]}/quick-update")
        fields = {element["name"]: element for element in form.select("[name]")}
        self.assertEqual(set(fields), QUICK_FIELDS)
        self.assertEqual((fields["filter"]["value"], fields["page"]["value"], fields["view"]["value"]), ("missing", "1", "binder"))
        save = dialog.select_one(f'.inspector-foot button[type=submit][form="quick-{ids[2]}"]')
        self.assertEqual(save.get_text(strip=True), "Save ownership")
        note = dialog.select_one(".inspector-foot .inspector-note").get_text(" ", strip=True)
        # Nothing is recorded for this missing card, so the note has no deletion warning.
        self.assertNotIn("Saving as Missing deletes", note)
        self.assertIn("Your collection is not changed.", note)
        self.assertEqual(fields["status"]["data-saved"], "missing")
        unsaved = dialog.select_one("[data-unsaved-badge]")
        self.assertTrue(unsaved.has_attr("hidden"))
        self.assertEqual(unsaved.get_text(strip=True), "Unsaved change")
        self.assertEqual(len(dialog.select("[data-market-link]")), 1)
        self.assertEqual(len([a for a in dialog.select("a") if "Cardmarket" in a.get_text()]), 1)

        version = fields["version"].select_one("option[selected]")["value"]
        response = self.client.post(form["action"], data={"csrf_token": fields["csrf_token"]["value"], "filter": "missing", "page": "1", "view": "binder", "version": version, "status": "owned"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("view=binder", response.location)
        self.assertIn("filter=missing", response.location)
        with self.app.app_context():
            self.assertTrue(CollectionGoal.query.filter_by(slug=HOC).one().cards[2].is_owned)
        # Now that the card has a recorded printing, the inspector warns what saving as Missing deletes.
        owned = self.soup(f"/goals/{HOC}?view=binder&page=1").select_one(f"dialog#inspect-{ids[2]}")
        self.assertEqual(owned.select_one("[data-status]")["data-saved"], "owned")
        warning = owned.select_one('[data-consequence-for="missing"]').get_text(" ", strip=True)
        self.assertIn("Saving as Missing deletes everything this goal has recorded for this card", warning)
        self.assertIn("Your collection is not changed.", warning)

    def test_inspector_warns_from_the_start_when_an_unchanged_save_would_change_records(self):
        ids = self.card_ids(HOC)

        def note():
            return self.soup(f"/goals/{HOC}").select_one(f"dialog#inspect-{ids[0]} [data-consequence]")

        self.assertFalse(note().has_attr("data-consequence-open"), "nothing recorded: saving as Missing changes nothing")
        self.own(HOC, [0])
        self.assertFalse(note().has_attr("data-consequence-open"), "one recorded version: saving it again changes nothing")
        with self.app.app_context():
            card = CollectionGoal.query.filter_by(slug=HOC).one().cards[0]
            other = goal_entry_versions(HOC, card.stable_key)[-1]
            self.assertNotEqual(other.key, goal_entry_versions(HOC, card.stable_key)[0].key)
            db.session.add(GoalCardPrinting(
                goal_card=card, scryfall_id=other.scryfall_id, set_code=other.set_code or card.expected_set_code,
                collector_number=other.collector_number, finish=other.finish, language=other.language, quantity=2,
            ))
            db.session.commit()
        self.assertTrue(note().has_attr("data-consequence-open"), "saving as Owned would zero the other recorded version")
        # A card shown as Missing can keep zero-quantity records; an unchanged save would delete them.
        with self.app.app_context():
            for printing in CollectionGoal.query.filter_by(slug=HOC).one().cards[0].printings:
                printing.quantity = 0
            db.session.commit()
        missing = note()
        self.assertTrue(missing.has_attr("data-consequence-open"), "saving as Missing would delete the retained records")
        self.assertIsNotNone(missing.select_one('[data-consequence-for="missing"]'))

    def test_empty_filters_have_their_own_heading(self):
        page = self.soup(f"/goals/{HOC}?filter=owned")
        self.assertIsNone(page.select_one(".goal-page-info"), "no page information when the filter has no cards")
        # Zero-count chips are dimmed like Collection's; the selected chip stays at full strength.
        owned_chip = page.select_one('nav.goal-chips a[href*="filter=owned"]')
        self.assertIn("is-zero", owned_chip["class"])
        self.assertNotIn("is-zero", page.select_one('nav.goal-chips a[href*="filter=missing"]')["class"])
        self.assertEqual(page.select_one(".empty-state-title").get_text(strip=True), "No owned cards in this goal")

    def test_inspector_identity_and_finish_follow_the_version_options(self):
        ids = self.card_ids(HOC)
        dialog = self.soup(f"/goals/{HOC}").select_one(f"dialog#inspect-{ids[0]}")
        badge = dialog.select_one("[data-finish-badge]")
        identity = dialog.select_one("[data-identity]")
        options = dialog.select("select[data-version] option")
        selected = dialog.select_one("select[data-version] option[selected]")
        self.assertEqual(badge.get_text(strip=True), selected["data-finish"])
        # The header identity is the shared separator list (ui.card_identity); collector.js rebuilds the
        # same spans from the option's plain-text data-identity, joined by " · ".
        self.assertEqual(len(identity.select(":scope > span.sep-list")), 1)
        items = [item.get_text(strip=True) for item in identity.select("span.sep-list > span.sep-item")]
        self.assertEqual(" · ".join(items), selected["data-identity"])
        self.assertRegex(selected["data-identity"], r"^[A-Z0-9]+ · #\w+$")
        self.assertTrue(all(option["data-finish"] and not option["data-finish"].endswith("(special)") for option in options))
        special = [option for option in options if option["data-special"]]
        self.assertTrue(special, "the HOC fixture has a special foil version")
        self.assertEqual(dialog.select_one("[data-price]").get_text(strip=True) if not selected["data-gbp"] else "No guide price", "No guide price")

    def test_export_button_counts_every_missing_entry(self):
        self.own(HOC, [0, 5])
        page = self.soup(f"/goals/{HOC}")
        export = page.select_one("a.goal-export")
        lines = self.client.get(export["href"]).text.splitlines()
        self.assertEqual(len(lines), 38)
        self.assertEqual(export["aria-label"], f"Export Cardmarket Wants List, {len(lines)} missing cards")
        self.assertIn(f"{len(lines)} missing for Cardmarket", export.get_text(" ", strip=True))
        # Below 481px only the short sub-line shows; the accessible name keeps the full count.
        meta = export.select_one(".goal-export-meta")
        self.assertEqual(meta.contents[0].strip(), f"{len(lines)} missing")
        self.assertEqual(meta.select_one(".goal-export-meta-long").get_text(), " for Cardmarket")


class GoalPriceDropPageTests(unittest.TestCase):
    """A real guide refresh pair produces a drop; the tile and the inspector show amount and percent."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": True})
        self.app.instance_path = self.temp.name
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        self.goal = CollectionGoal.query.filter_by(slug=HOC).one()
        self.card = self.goal.cards[0]
        versions = goal_entry_versions(HOC, self.card.stable_key)
        self.base, self.foil = versions[0], versions[-1]
        now = datetime.now(timezone.utc)
        self.now = now
        self.rate = {"rate": "1", "rate_date": now.date().isoformat(), "fetched_on": now.date().isoformat()}
        self.cache = Path(self.temp.name) / "scryfall"
        self.cache.mkdir()
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            self.token = session["reconciliation_csrf"]

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.temp.cleanup()

    def refresh(self, days, normal, foil):
        from datetime import timedelta
        rows = [
            {"id": self.base.scryfall_id, "prices": {"eur": normal}, "purchase_uris": {"cardmarket": "https://example.test/base"}},
            {"id": self.foil.scryfall_id, "prices": {"eur_foil": foil}, "purchase_uris": {"cardmarket": "https://example.test/foil"}},
        ]
        (self.cache / CACHE_JSON).write_text(json.dumps(rows), encoding="utf-8")
        (self.cache / CACHE_META).write_text(json.dumps({"updated_at": (self.now - timedelta(days=days)).isoformat()}), encoding="utf-8")
        with patch("cardchart.routes.load_bulk_lookup"), patch("cardchart.routes.load_eur_to_gbp_rate", return_value=self.rate):
            return self.client.post("/guides/refresh", data={"csrf_token": self.token, "return_to": f"/goals/{HOC}"}, follow_redirects=True)

    def test_missing_card_tile_and_pocket_show_from_the_cheapest_version(self):
        self.refresh(1, "20", "10")
        single = CollectionGoal(slug="one-version", name="One version", cards=[GoalCard(
            stable_key="only", position=1, name="Only", accepted_scryfall_ids=self.base.scryfall_id)])
        db.session.add(single)
        db.session.commit()

        def page(path):
            with patch("cardchart.routes.load_eur_to_gbp_rate", return_value=self.rate):
                return BeautifulSoup(self.client.get(path).data, "html.parser")

        def text(element):
            return element.get_text(" ", strip=True)

        cards = page(f"/goals/{HOC}")
        tile = cards.select_one(f"#card-{self.card.id}")
        self.assertEqual(text(tile.select_one(".card-tile-price")), "from \u2248 \u00a310.00")
        self.assertTrue(text(tile.select_one("dialog [data-price]")).startswith("\u2248 \u00a320.00"))
        unpriced = cards.select("article.goal-pocket")[1]
        self.assertEqual(text(unpriced.select_one(".card-tile-price")), "No guide price")
        binder = page(f"/goals/{HOC}?view=binder")
        pocket = binder.select_one(f"#card-{self.card.id} .pocket-price")
        self.assertEqual(text(pocket), "from \u2248 \u00a310.00")
        listed = binder.select_one(f'.binder-missing-list a[href="#card-{self.card.id}"] .binder-missing-price')
        self.assertEqual(text(listed), "from \u2248 \u00a310.00")
        self.assertEqual(text(page("/goals/one-version").select_one(".card-tile-price")), "\u2248 \u00a320.00")

    def goal_prices(self):
        """The first card's tile and pocket price text."""
        found = []
        for view, selector in (("cards", ".card-tile-price"), ("binder", ".pocket-price")):
            with patch("cardchart.routes.load_eur_to_gbp_rate", return_value=self.rate):
                page = BeautifulSoup(self.client.get(f"/goals/{HOC}?view={view}").data, "html.parser")
            found.append(page.select_one(f"#card-{self.card.id} {selector}").get_text(" ", strip=True))
        return found

    def test_owned_card_tile_and_pocket_show_the_owned_price_without_from(self):
        self.refresh(1, "20", "10")
        response = self.client.post(f"/goals/{HOC}/cards/{self.card.id}/quick-update", data={"csrf_token": self.token, "status": "owned", "version": self.base.key})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.goal_prices(), ["\u2248 \u00a320.00"] * 2)

    def test_missing_card_with_an_unpriced_first_version_shows_from_the_later_price(self):
        self.refresh(1, None, "10")
        self.assertEqual(self.goal_prices(), ["from \u2248 \u00a310.00"] * 2)

    def test_price_drop_tile_and_inspector_show_amount_and_percent(self):
        self.refresh(2, "10", "20")
        self.refresh(1, "12", "15")
        with patch("cardchart.routes.load_eur_to_gbp_rate", return_value=self.rate):
            page = BeautifulSoup(self.client.get(f"/goals/{HOC}?filter=drops").data, "html.parser")
        tiles = page.select("article.goal-pocket")
        self.assertEqual([tile["id"] for tile in tiles], [f"card-{self.card.id}"])
        self.assertEqual(tiles[0].select_one(".goal-drop-flag").get_text(" ", strip=True), "Down £5.00 (25.0%)")
        drop = tiles[0].select_one("dialog .goal-price-drop").get_text(" ", strip=True)
        self.assertIn(f"{self.foil.label.removesuffix(' (special)')}: down £5.00 (25.0%)", drop)
        self.assertEqual(tiles[0].select_one("dialog [data-drop-panel] [data-drop-version]")["data-drop-version"], self.foil.key)
        self.assertIn("≈ £20.00 → ≈ £15.00 per copy", drop)
        chip = page.select_one('nav.goal-chips a[href*="filter=drops"] [data-chip-count]')
        self.assertEqual(chip.get_text(), "1")
        # The separator is drawn by CSS (.dot-item), so it can never end or start a line.
        self.assertEqual([item.get_text(strip=True) for item in page.select(".goal-page-info .dot-item")], ["1 card", "Page 1 of 1"])
        # The binder pocket uses the same name as the filter: "Price drop", with the price after the badges.
        with patch("cardchart.routes.load_eur_to_gbp_rate", return_value=self.rate):
            binder = BeautifulSoup(self.client.get(f"/goals/{HOC}?view=binder&filter=drops").data, "html.parser")
        foot = binder.select_one(f"#card-{self.card.id} .pocket-foot")
        self.assertIn("Price drop", foot.select_one(".badge-row").get_text(" ", strip=True))
        self.assertEqual(foot.find_all(recursive=False)[-1]["class"][0], "pocket-price")
        self.assertIn("1 missing card has a lower guide price", binder.get_text(" ", strip=True))


if __name__ == "__main__":
    unittest.main()
