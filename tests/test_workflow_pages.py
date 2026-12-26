"""Rendered workflow pages: import, reconcile, add goal and the ownership editor.

Each test renders the real route on an isolated in-memory database and checks the
page structure the redesign promises: one h1, the current stepper step, labelled
controls, and forms that still post every field name the route reads.
"""

import csv
import io
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from bs4 import BeautifulSoup

from cardchart import create_app
from cardchart.goal_authoring import apply_goal_review, load_goal_draft
from cardchart.goal_definitions import middle_earth_classic_artists, synchronize_goals
from cardchart.models import Card, CollectionGoal, ReconciliationSourceRow, db
from cardchart.reconciliation import FIELDS
from cardchart.scryfall_bulk import ScryfallBulkLookup


PRINTING_ID = middle_earth_classic_artists.entries[0].versions[0].scryfall_id
NEW_PRINTING_ID = "33333333-3333-4333-8333-333333333333"
ORACLE_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
GOAL_PRINTING_ID = "11111111-1111-4111-8111-111111111111"
CONTROL_TAGS = {"input", "select", "textarea"}
UNLABELLED_TYPES = {"hidden", "submit", "button", "reset", "image"}


class PageParser(HTMLParser):
    """Collects headings, stepper steps, forms, controls, labels and ids."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.h1_count = 0
        self.ids = set()
        self.steps = []
        self.forms = []
        self.controls = []
        self.label_for = set()
        self.images = []
        self._form = None
        self._label_depth = 0
        self._step = None
        self._hidden_text = 0
        self._stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag not in {"input", "img", "br", "meta", "link", "source"}:
            self._stack.append((tag, attrs))
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "h1":
            self.h1_count += 1
        if tag == "img":
            self.images.append(attrs)
        if tag == "li" and "step" in attrs.get("class", "").split():
            self._step = {"current": "aria-current" in attrs, "complete": "is-complete" in attrs.get("class", ""), "label": ""}
            self.steps.append(self._step)
        if self._step is not None and tag == "span" and "visually-hidden" in attrs.get("class", "").split():
            self._hidden_text += 1
        if tag == "form":
            self._form = {"attrs": attrs, "names": set()}
            self.forms.append(self._form)
        if tag == "label":
            self._label_depth += 1
            if attrs.get("for"):
                self.label_for.add(attrs["for"])
        if tag in CONTROL_TAGS or (tag == "button" and attrs.get("name")):
            control = dict(attrs, tag=tag, wrapped=self._label_depth > 0)
            self.controls.append(control)
            if self._form is not None and attrs.get("name"):
                self._form["names"].add(attrs["name"])

    def handle_endtag(self, tag):
        while self._stack:
            open_tag, attrs = self._stack.pop()
            if open_tag == "span" and self._step is not None and "visually-hidden" in attrs.get("class", "").split():
                self._hidden_text -= 1
            if open_tag == tag:
                break
        if tag == "form":
            self._form = None
        if tag == "label":
            self._label_depth -= 1
        if tag == "li":
            self._step = None

    def handle_data(self, data):
        if self._step is not None and not self._hidden_text and data.strip() and not data.strip().isdigit():
            self._step["label"] += data.strip()


def parse(html):
    parser = PageParser()
    parser.feed(html)
    return parser


class WorkflowPageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.app = create_app({
            "TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "MARKET_PRICING_ENABLED": False,
            "SECRET_KEY": "test", "GOAL_DRAFT_DIRECTORY": root / "drafts",
        })
        self.app.instance_path = self.directory.name
        self.client = self.app.test_client()
        with self.app.app_context():
            card = Card(scryfall_id=PRINTING_ID, name="Test Card", set_code="hoc", set_name="Test Set", collector_number="13", rarity="rare", finish="nonfoil", finish_display="Non-foil", quantity=5)
            db.session.add(card)
            db.session.commit()
            synchronize_goals()
        self.client.get("/reconcile")
        with self.client.session_transaction() as session:
            self.csrf = session["reconciliation_csrf"]

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.directory.cleanup()

    # Shared assertions --------------------------------------------------------------
    def page(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text[:500])
        return response.text, parse(response.text)

    def assert_structure(self, page, current_step=None, steps=None):
        self.assertEqual(page.h1_count, 1)
        if steps is not None:
            self.assertEqual([step["label"] for step in page.steps], steps)
            current = [step["label"] for step in page.steps if step["current"]]
            self.assertEqual(current, [current_step])
            index = steps.index(current_step)
            self.assertTrue(all(step["complete"] for step in page.steps[:index]), page.steps)
            self.assertTrue(not any(step["complete"] for step in page.steps[index + 1:]) , page.steps)
        for control in page.controls:
            if control["tag"] == "button" or control.get("type") in UNLABELLED_TYPES:
                continue
            labelled = control["wrapped"] or control.get("aria-label") or control.get("id") in page.label_for
            self.assertTrue(labelled, f"unlabelled control {control}")
            for reference in control.get("aria-describedby", "").split():
                self.assertIn(reference, page.ids, f"{control.get('name')} describes missing #{reference}")

    def form_names(self, page, action_suffix=None, method="post"):
        forms = [form for form in page.forms if form["attrs"].get("method", "get").lower() == method
                 and (action_suffix is None or form["attrs"].get("action", "").endswith(action_suffix))]
        self.assertTrue(forms, f"no form ending with {action_suffix}")
        return forms[0]["names"]

    def upload(self, kind="snapshot", basis=""):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["Name", "ID", "Finish", "Qty"])
        writer.writerow(["Test Card", PRINTING_ID, "nonfoil", 3])
        writer.writerow(["Brand New Card", NEW_PRINTING_ID, "foil", 1])
        response = self.client.post("/reconcile", data={
            "csrf_token": self.csrf, "source": "collectr", "kind": kind, "basis": basis,
            "observed_on": "2026-01-01",
            "csv_file": (io.BytesIO(output.getvalue().encode()), "collectr-snapshot-with-a-long-file-name.csv"),
        })
        self.assertEqual(response.status_code, 302, response.text)
        return int(response.location.split("/")[-2])

    def bulk_lookup(self):
        return ScryfallBulkLookup([
            {"id": NEW_PRINTING_ID, "oracle_id": ORACLE_ID, "name": "Brand New Card", "set": "tst", "set_name": "Test Set",
             "collector_number": "7", "lang": "en", "finishes": ["foil"], "games": ["paper"],
             "image_uris": {"normal": "https://cards.example/new.jpg", "small": "https://cards.example/new-small.jpg"}},
            {"id": GOAL_PRINTING_ID, "oracle_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "name": "Goal Card", "set": "tst",
             "set_name": "Test Set", "collector_number": "1", "lang": "en", "finishes": ["nonfoil", "foil"], "games": ["paper"],
             "image_uris": {"normal": "https://cards.example/goal.jpg"}},
        ])

    # Import --------------------------------------------------------------------------
    def test_upload_page_keeps_its_form_without_a_stepper(self):
        html, page = self.page("/upload")
        # Import is one step, so the page has no stepper and no step status.
        self.assert_structure(page)
        self.assertEqual(page.steps, [])
        self.assertNotIn("Step 1 of", html)
        self.assertEqual(self.form_names(page), {"csrf_token", "csv_file"})
        form = page.forms[0]["attrs"]
        self.assertEqual(form.get("enctype"), "multipart/form-data")
        self.assertIn('accept=".csv"', html)
        self.assertIn("data-file-name", html)
        self.assertIn("Accepted format: .csv", html)

    def test_upload_error_is_shown_at_the_file_field(self):
        response = self.client.post("/upload", data={"csrf_token": self.csrf, "csv_file": (io.BytesIO(b"Name,Qty\nTest,1\n"), "wrong.csv")})
        self.assertEqual(response.status_code, 200)
        page = parse(response.text)
        self.assert_structure(page)
        self.assertEqual(page.steps, [])
        field = next(control for control in page.controls if control.get("name") == "csv_file")
        self.assertEqual(field.get("aria-invalid"), "true")
        self.assertIn("csv_file-error", field.get("aria-describedby", "").split())
        # The summary is short and links to the field; the detail appears once, at the field.
        self.assertIn('1 problem. <a href="#csv_file">Go to the field</a>.', response.text)
        self.assertRegex(response.text, r'class="field-error" id="csv_file-error">.*This file is missing \d+ required columns, marked in the list below\. Choose a corrected file, then select Import cards again\.')
        # Missing columns are marked in the required-header list instead of repeated in a message.
        self.assertNotIn("Missing CSV headers", response.text)
        self.assertRegex(response.text, r'<li class="is-missing"><code>.*?Card Scryfall ID<span class="visually-hidden"> \(missing\)</span></code></li>')
        self.assertIn("<li><code>Name</code></li>", response.text)
        self.assertNotIn("data-toast-region", response.text)
        # The header chips carry no punctuation.
        self.assertNotRegex(response.text, r"</code></li>\s*[,.]")

    def test_upload_without_a_file_shows_one_summary_and_one_field_error(self):
        response = self.client.post("/upload", data={"csrf_token": self.csrf})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text.count('1 problem. <a href="#csv_file">Go to the field</a>.'), 1)
        self.assertEqual(response.text.count('class="field-error" id="csv_file-error"'), 1)
        self.assertEqual(response.text.count("Choose a CSV file to upload."), 1)
        self.assertNotIn("corrected file", response.text)
        self.assertNotIn("data-toast-region", response.text)

    # Reconcile -----------------------------------------------------------------------
    def test_reconcile_upload_error_is_shown_at_its_field_and_keeps_the_choices(self):
        response = self.client.post("/reconcile", data={
            "csrf_token": self.csrf, "source": "ebay", "kind": "disposal", "observed_on": "2026-01-01",
            "csv_file": (io.BytesIO(b"Name,Qty\nTest Card,1\n"), "sales.csv"),
        })
        self.assertEqual(response.status_code, 200)
        page = parse(response.text)
        self.assert_structure(page, "Upload", ["Upload", "Map columns", "Review", "Applied"])
        self.assertIn('id="form-error-summary" role="alert"', response.text)
        self.assertIn('1 problem. <a href="#basis-unreflected">Go to the field</a>.', response.text)
        self.assertEqual(response.text.count("Choose whether these disposals are already removed"), 1)
        self.assertIn('id="csv_file-again"', response.text)
        basis = [control for control in page.controls if control.get("name") == "basis"]
        self.assertTrue(basis and all(control.get("aria-invalid") == "true" for control in basis))
        self.assertIn('id="form-error-field"', response.text)
        self.assertIn("Choose whether these disposals are already removed", response.text)
        # The submitted choices stay selected, so the basis question the message refers to is visible.
        self.assertRegex(response.text, r'value="disposal" checked')
        self.assertRegex(response.text, r'<option value="ebay" selected>')
        self.assertNotIn("data-toast-region", response.text)

    def test_reconcile_upload_page_posts_every_field_the_route_reads(self):
        html, page = self.page("/reconcile")
        self.assert_structure(page, "Upload", ["Upload", "Map columns", "Review", "Applied"])
        names = self.form_names(page, "/reconcile")
        self.assertEqual(names, {"csrf_token", "csv_file", "source", "kind", "basis", "observed_on", "source_account", "reference"})
        self.assertIn('value="snapshot" checked', html)
        self.assertIn('name="observed_on" type="date"', html)
        for choice in ("Snapshot: current counts", "Disposal: sold or removed cards"):
            self.assertIn(choice, html)
        self.assertIn("No reconciliations yet", html)
        self.assertEqual(self.form_names(page, "/reconcile/refresh-bulk"), {"csrf_token"})

    def test_reconcile_history_lists_uploaded_files_with_status(self):
        self.upload()
        html, page = self.page("/reconcile")
        self.assert_structure(page, "Upload", ["Upload", "Map columns", "Review", "Applied"])
        self.assertIn("collectr-snapshot-with-a-long-file-name.csv", html)
        self.assertIn("Needs mapping", html)
        self.assertIn('data-label="File"', html)

    def test_mapping_page_posts_every_mapping_field(self):
        batch = self.upload(kind="disposal", basis="unreflected")
        html, page = self.page(f"/reconcile/{batch}/map")
        self.assert_structure(page, "Map columns", ["Upload", "Map columns", "Review", "Applied"])
        names = self.form_names(page, f"/reconcile/{batch}/map")
        expected = {"csrf_token", "default_finish", "default_language", "eligible_statuses", "confirmed_completed"}
        expected |= {key for key, _ in FIELDS}
        self.assertEqual(names, expected)
        # One lede names the file; the sample table is named by the section heading and described by it.
        self.assertIn('id="sample-lede">The first rows of <span class="break-anywhere">collectr-snapshot-with-a-long-file-name.csv</span>, to help you match each column.</p>', html)
        self.assertNotIn("First rows from", html)
        self.assertIn('class="data-table sample-table" aria-labelledby="sample-title" aria-describedby="sample-lede"', html)
        # A name with spaces gets the two-line phone minimum; a long identifier is cut with its tooltip.
        self.assertIn('<td class="sample-text">Brand New Card</td>', html)
        self.assertIn(f'<td title="{PRINTING_ID}"><span class="sample-id">{PRINTING_ID}</span></td>', html)
        self.assertIn(">Scryfall language code. For example: ja (Japanese)</p>", html)
        self.assertIn("Comma-separated, exact values from the status column. For example: Completed</p>", html)

    def test_mapping_error_is_shown_at_the_quantity_column(self):
        batch = self.upload()
        response = self.client.post(f"/reconcile/{batch}/map", data={"csrf_token": self.csrf, "name": "Name"})
        self.assertEqual(response.status_code, 200)
        page = parse(response.text)
        self.assert_structure(page, "Map columns", ["Upload", "Map columns", "Review", "Applied"])
        quantity = next(control for control in page.controls if control.get("name") == "quantity")
        self.assertEqual(quantity.get("aria-invalid"), "true")
        self.assertEqual(quantity.get("aria-describedby"), "form-error-field")
        self.assertIn('id="form-error-summary" role="alert"', response.text)
        self.assertIn('1 problem. <a href="#map_quantity">Go to the field</a>.', response.text)

    def test_review_page_keeps_row_fields_and_shows_new_printing_thumbnail(self):
        batch = self.upload()
        with patch("cardchart.reconciliation.load_bulk_lookup", return_value=self.bulk_lookup()):
            response = self.client.post(f"/reconcile/{batch}/map", data={
                "csrf_token": self.csrf, "name": "Name", "scryfall_id": "ID", "finish": "Finish", "quantity": "Qty",
            })
            self.assertEqual(response.status_code, 302, response.text)
            html, page = self.page(f"/reconcile/{batch}/review")
        self.assert_structure(page, "Review", ["Upload", "Map columns", "Review", "Applied"])
        names = self.form_names(page, f"/reconcile/{batch}/review")
        rows = {"apply_{}", "card_{}", "quantity_{}"}
        expected = {"csrf_token", "preview_token", "confirmed", "action"}
        expected |= {name.format(index) for name in rows for index in (0, 1)}
        self.assertEqual(names, expected)
        self.assertEqual(html.count("data-reconcile-row"), 2)
        thumbnails = [image for image in page.images if "review-thumb" in image.get("class", "")]
        self.assertEqual([image["src"] for image in thumbnails], ["https://cards.example/new.jpg"])
        self.assertIn("data-apply-count", html)
        self.assertIn("data-apply-button", html)
        self.assertIn('name="confirmed"', html)
        self.assertIn("Applying sets each selected printing", html)
        for label in ("CSV row", "Inventory printing", "Current", "CSV quantity", "Proposed", "Review note"):
            self.assertIn(f'data-label="{label}"', html)
        # The chosen printing's facts after its name, under its select (shown without scripts); none for a new printing.
        self.assertIn(
            '<p class="printing-facts" data-printing-facts aria-hidden="true"><span class="sep-list">'
            '<span class="sep-item">HOC</span><span class="sep-item">#13</span>'
            '<span class="sep-item">Non-foil</span><span class="sep-item">Qty 5</span></span></p>', html)
        self.assertIn('<p class="printing-facts" data-printing-facts aria-hidden="true" hidden></p>', html)

    def test_review_page_asks_about_a_possible_repeat_of_a_hand_matched_sale(self):
        def review():
            response = self.client.post("/reconcile", data={
                "csrf_token": self.csrf, "source": "ebay", "kind": "disposal", "basis": "unreflected", "observed_on": "2026-01-01",
                "reference": "order-1", "csv_file": (io.BytesIO(b"Name,Finish,Qty\nListing,nonfoil,1\n"), "sales.csv"),
            })
            batch = int(response.location.split("/")[-2])
            self.client.post(f"/reconcile/{batch}/map", data={"csrf_token": self.csrf, "name": "Name", "finish": "Finish", "quantity": "Qty", "confirmed_completed": "yes"})
            html, page = self.page(f"/reconcile/{batch}/review")
            self.assert_structure(page, "Review", ["Upload", "Map columns", "Review", "Applied"])
            return batch, html, self.form_names(page, f"/reconcile/{batch}/review")

        with patch("cardchart.reconciliation.load_bulk_lookup", return_value=None):
            batch, html, first_names = review()
            fields = {name: re.search(rf'name="{name}" value="([^"]+)"', html).group(1) for name in ("csrf_token", "preview_token")}
            self.client.post(f"/reconcile/{batch}/review", data={**fields, "confirmed": "yes", "apply_0": "yes", "card_0": "1", "action": "apply"})
            with self.app.app_context():
                # Stands for a sale recorded before the app stored source rows.
                ReconciliationSourceRow.query.delete()
                db.session.commit()
            _, html, names = review()
        self.assertEqual(first_names, {"csrf_token", "preview_token", "confirmed", "action", "apply_0", "card_0", "printing_0", "printing_finish_0"})
        self.assertEqual(names, first_names | {"different_0"})
        # Every control of a row names the CSV row that the page and the error messages show.
        for label in ("Apply CSV row 2<", "Inventory printing for CSV row 2<", "(CSV row 2)<"):
            self.assertIn(label, html)

    def test_applied_review_marks_the_applied_step(self):
        batch = self.upload()
        with patch("cardchart.reconciliation.load_bulk_lookup", return_value=None):
            self.client.post(f"/reconcile/{batch}/map", data={"csrf_token": self.csrf, "name": "Name", "scryfall_id": "ID", "finish": "Finish", "quantity": "Qty"})
            self.client.get(f"/reconcile/{batch}/review")
            with self.app.app_context():
                from cardchart.models import ReconciliationBatch
                token = db.session.get(ReconciliationBatch, batch).preview_token
            applied = self.client.post(f"/reconcile/{batch}/review", data={
                "csrf_token": self.csrf, "preview_token": token, "confirmed": "yes", "apply_0": "yes", "action": "apply",
            }, follow_redirects=True)
        self.assertIn("Reconciliation saved", applied.text)
        page = parse(applied.text)
        self.assert_structure(page, "Applied", ["Upload", "Map columns", "Review", "Applied"])
        # One confirmation only: the applied page itself, with no toast repeating it.
        self.assertEqual(applied.text.count("Your inventory and linked goal quantities are up to date."), 1)
        self.assertNotIn("Selected rows recorded.", applied.text)
        self.assertNotIn("This reconciliation has been applied", applied.text)
        self.assertNotIn('data-toast-region', applied.text)
        self.assertIn("data-reconcile-applied", applied.text)
        self.assertRegex(applied.text, r'<svg class="icon icon-plus"[^>]*>(?:(?!</svg>).)*</svg>Upload another file')

    # Add goal ------------------------------------------------------------------------
    def goal_patches(self):
        lookup = self.bulk_lookup()
        return (
            patch("cardchart.routes.load_bulk_lookup", return_value=lookup),
            patch("cardchart.routes.bulk_cache_available", return_value=True),
            patch("cardchart.routes.load_bulk_metadata", return_value=None),
        )

    def test_new_goal_page_posts_every_field_the_route_reads(self):
        first, second, third = self.goal_patches()
        with first, second, third:
            html, page = self.page("/goals/new")
        self.assert_structure(page, "Choose cards", ["Choose cards", "Review", "Activate"])
        names = next(form["names"] for form in page.forms if form["attrs"].get("id") == "goal-authoring-form")
        self.assertEqual(self.form_names(page, "/goals/new/refresh-bulk"), {"csrf_token"})
        self.assertEqual(
            names,
            {"csrf_token", "title", "slug", "description", "set_code", "language", "collector_from", "collector_to",
             "metadata_filters", "cardmarket_expansion", "cardmarket_version", "selected_entry_keys"},
        )
        self.assertIn("Short name for the web address", html)
        # Examples sit in help text below text inputs, so a narrow field never cuts them.
        self.assertNotRegex(html, r'<input[^>]*placeholder="For example')
        # One pattern: the example is the last sentence, "For example: X", with no final period.
        hints = re.findall(r'<p class="field-hint" id="[^"]+">(.*?)</p>', html)
        examples = [hint for hint in hints if "For example: " in hint]
        self.assertEqual(len(examples), 7)
        for hint in examples:
            self.assertRegex(hint, r"For example: (?!.*For example)[^.]*(\.\d[^.]*)*$")
            self.assertFalse(hint.rstrip().endswith("."), hint)
        self.assertIn("It cannot change after the goal is created. For example: source-material</p>", html)
        self.assertIn('id="cardmarket-expansion-hint">For example: Marvel Universe</p>', html)
        self.assertIn('id="cardmarket-version-hint">For example: V.1</p>', html)
        # The collector-number pair shares one legend and one example line, above both fields.
        self.assertRegex(html, r'<fieldset class="field-group">\s*<legend class="field-label">Collector numbers</legend>\s*'
                               r'<p class="field-hint" id="collector-hint">For example: 1 to 300</p>\s*<div class="field-row">')
        self.assertIn('aria-describedby="goal-slug-hint"', html)
        # The preview starts with only the prompt visible.
        for state in ("preview-loading", "preview-error", "preview-results"):
            self.assertRegex(html, rf'id="{state}"[^>]*\shidden')
        self.assertNotRegex(html, r'id="preview-empty"[^>]*\shidden')
        self.assertIn('id="selection-count"', html)
        self.assertIn('id="preview-error-message"', html)

    def test_new_goal_errors_are_shown_at_their_fields(self):
        first, second, third = self.goal_patches()
        with first, second, third:
            response = self.client.post("/goals/new", data={
                "csrf_token": self.csrf,
                "slug": "range-goal", "title": "Range Goal", "description": "A goal.", "set_code": "tst",
                "language": "en", "collector_from": "50", "collector_to": "1",
            })
            preview = self.client.get("/goals/new/preview?set_code=tst&language=en&collector_from=50&collector_to=1")
        self.assertEqual(response.status_code, 200)
        page = parse(response.text)
        self.assert_structure(page, "Choose cards", ["Choose cards", "Review", "Activate"])
        for name in ("collector_from", "collector_to"):
            control = next(control for control in page.controls if control.get("name") == name)
            self.assertEqual(control.get("aria-invalid"), "true")
            self.assertEqual(control.get("aria-describedby"), "collector-error collector-hint")
        self.assertRegex(response.text, r'id="collector-error" data-field-error="collector_from collector_to">')
        self.assertIn('id="goal-form-error" role="alert"', response.text)
        self.assertIn('1 problem. <a href="#collector-from">Go to the field</a>.', response.text)
        self.assertEqual(response.text.count("The first collector number must not be higher than the last."), 1)
        self.assertRegex(response.text, r'<details class="details advanced-goal-options" open>')
        self.assertNotIn("data-toast-region", response.text)
        # The live preview names the same fields, so the page can mark them too.
        self.assertEqual(preview.status_code, 400)
        self.assertEqual(preview.get_json()["fields"], ["collector_from", "collector_to"])

    def test_new_goal_cardmarket_error_names_its_own_fields(self):
        data = {"csrf_token": self.csrf, "slug": "market-goal", "title": "Market", "description": "A goal.", "set_code": "tst", "language": "en"}
        for extra, invalid, link in (
            ({"cardmarket_expansion": "Marvel Universe"}, ["cardmarket_expansion", "cardmarket_version"], "#cardmarket-expansion"),
            # The word in another field's message does not mark the Cardmarket fields.
            ({"metadata_filters": "Cardmarket"}, ["metadata_filters"], "#metadata-filters"),
        ):
            with self.subTest(extra=extra):
                first, second, third = self.goal_patches()
                with first, second, third:
                    response = self.client.post("/goals/new", data={**data, **extra})
                page = parse(response.text)
                self.assertEqual([control["name"] for control in page.controls if control.get("aria-invalid") == "true"], invalid)
                self.assertIn(f'1 problem. <a href="{link}">Go to the field</a>.', response.text)

    def test_goal_review_and_ownership_editor_keep_their_fields(self):
        first, second, third = self.goal_patches()
        with first, second, third:
            response = self.client.post("/goals/new", data={
                "csrf_token": self.csrf,
                "slug": "page-goal", "title": "Page Goal", "description": "A goal for page tests.",
                "set_code": "tst", "language": "en", "cardmarket_expansion": "Test Expansion",
                "cardmarket_version": "V.1",
            })
        self.assertEqual(response.status_code, 302, response.text[:500])
        html, page = self.page(response.location)
        self.assert_structure(page, "Review", ["Choose cards", "Review", "Activate"])
        names = self.form_names(page, "")
        draft_entries = len(re.findall(r'name="include_entry_\d+"', html))
        self.assertGreaterEqual(draft_entries, 1)
        self.assertTrue({"title", "description", "include_entry_0", "entry_name_0", "treatment_0",
                         "include_version_0_0", "version_label_0_0", "wants_default_0"} <= names)
        self.assertTrue(all(re.fullmatch(r"csrf_token|title|description|include_entry_\d+|entry_name_\d+|treatment_\d+|include_version_\d+_\d+|version_label_\d+_\d+|wants_default_\d+", name) for name in names), names)
        self.assertIn("Validate and create goal", html)
        status = BeautifulSoup(html, "html.parser").select(".action-bar-status .sep-list > .sep-item")
        self.assertEqual([item.get_text(strip=True) for item in status], ["Step 2 of 3", f"{draft_entries} cards"])
        self.assertIn("Discard draft", html)
        self.assertEqual(self.form_names(page, "/discard"), {"csrf_token"})
        self.assertIn("csrf_token", names)
        # A version title repeats the collector number only when it differs from the card's number.
        soup = BeautifulSoup(html, "html.parser")
        for card in soup.select(".candidate-card"):
            number = card.select_one(".candidate-metadata .sep-item").get_text(strip=True)
            titles = card.select('label:has(> input[name^="include_version_"]) .choice-title')
            for title in titles:
                items = [item.get_text(strip=True) for item in title.select(".sep-item")]
                if items:
                    self.assertNotEqual(items[0], number)
                    self.assertRegex(" · ".join(items), r"^#\w+ · \S")
                else:
                    self.assertRegex(title.get_text(strip=True), r"^Include [A-Z][\w -]+$")
                    self.assertNotIn("#", title.get_text())
        self.assertNotIn(">nonfoil<", html)

    def test_goal_review_shows_one_checkbox_for_a_card_with_one_version(self):
        cards = [{
            "id": f"{number}1111111-1111-4111-8111-111111111111", "oracle_id": f"{number}aaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            "name": f"Card {number}", "set": "tst", "set_name": "Test Set", "collector_number": str(number), "lang": "en",
            "finishes": finishes, "games": ["paper"],
        } for number, finishes in ((1, ["nonfoil"]), (2, ["nonfoil", "foil"]))]
        lookup = ScryfallBulkLookup(cards)
        with patch("cardchart.routes.load_bulk_lookup", return_value=lookup), patch("cardchart.routes.bulk_cache_available", return_value=True), patch("cardchart.routes.load_bulk_metadata", return_value=None):
            response = self.client.post("/goals/new", data={"csrf_token": self.csrf, "slug": "one-version", "title": "One", "description": "One.", "set_code": "tst", "language": "en"})
        html, page = self.page(response.location)
        single, double = BeautifulSoup(html, "html.parser").select(".candidate-card")
        self.assertEqual([box["name"] for box in single.select("input[type=checkbox]")], ["include_entry_0"])
        self.assertEqual([box["name"] for box in double.select("input[type=checkbox]")], ["include_entry_1", "include_version_1_0", "include_version_1_1"])
        # The page still names the version and posts its field without a script.
        self.assertIn("Non-foil", single.select_one(".candidate-version").get_text())
        self.assertEqual(single.select_one('input[type=hidden][name="include_version_0_0"]')["value"], "yes")
        with self.app.app_context():
            draft = load_goal_draft(response.location.split("/")[-2])
        form = {"title": "One", "description": "One.", "include_version_0_0": "yes", "include_version_1_1": "yes", "include_entry_1": "yes",
                "entry_name_0": "Card 1", "entry_name_1": "Card 2", "version_label_0_0": "Non-foil", "version_label_1_1": "Foil"}
        self.assertEqual([entry["name"] for entry in apply_goal_review(draft, form)["entries"]], ["Card 2"], "an unticked card is left out")
        both = apply_goal_review(draft, {**form, "include_entry_0": "yes"})["entries"]
        self.assertEqual([[version["finish"] for version in entry["versions"]] for entry in both], [["nonfoil"], ["foil"]])

    def test_ownership_editor_posts_the_fields_the_route_reads(self):
        with self.app.app_context():
            goal = CollectionGoal.query.filter_by(slug="middle-earth-classic-artists").one()
            path = f"/goals/{goal.slug}/cards/{goal.cards[0].id}"
        html, page = self.page(path + "/edit")
        self.assert_structure(page)
        self.assertEqual(page.steps, [])
        names = self.form_names(page, path)
        self.assertEqual(names, {"csrf_token", "printing_id", "status", "version", "card_id", "quantity", "acquired_at", "notes"})
        self.assertIn('type="radio" name="version"', html)
        # The edit page and the goal inspector share one Save label and one consequence message.
        self.assertIn("Saving as Missing deletes everything this goal has recorded for this card, including quantities, notes and dates.", html)
        self.assertIn("Save ownership", html)
        self.assertNotIn(" ? ", html)
        # The copy fields carry the Missing note; scripts disable them while Missing is chosen.
        self.assertIn("data-ownership-form", html)
        self.assertIn("Not used while the status is Missing.", html)
        self.assertRegex(html, r'data-copy-fields>[\s\S]*name="version"[\s\S]*name="notes"[\s\S]*</div>\s*<div class="save-bar">')

    def test_ownership_editor_has_no_deletion_warning_when_nothing_is_recorded(self):
        with self.app.app_context():
            goal = CollectionGoal.query.filter_by(slug="middle-earth-classic-artists").one()
            card = next(card for card in goal.cards if not card.printings)
            path = f"/goals/{goal.slug}/cards/{card.id}"
        html, page = self.page(path + "/edit")
        self.assertNotIn("Saving as Missing deletes", html)
        self.assertNotIn("data-missing-describedby", html)
        self.assertRegex(html, r'name="status" value="missing" checked')


if __name__ == "__main__":
    unittest.main()
