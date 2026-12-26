import csv
import io
import json
import secrets
from datetime import date

import requests

from flask import (
    Blueprint, Response, abort, flash, redirect, render_template, request, session, url_for,
)

from .models import Card, ReconciliationBatch, ReconciliationEntry, db
from .reconciliation import (
    FIELDS, SOURCES, ReconciliationError, apply_review, column_suggestions,
    create_batch, map_batch, prepare_preview, update_matches,
)
from .scryfall_bulk import load_bulk_lookup

bp = Blueprint("reconciliation", __name__, url_prefix="/reconcile")


def csrf_token():
    if "reconciliation_csrf" not in session:
        session["reconciliation_csrf"] = secrets.token_urlsafe(32)
    return session["reconciliation_csrf"]


@bp.app_context_processor
def reconciliation_context():
    return {"csrf_token": csrf_token}


@bp.before_request
def protect_form():
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        expected = session.get("reconciliation_csrf", "")
        if not expected or not secrets.compare_digest(expected.encode(), submitted.encode()):
            abort(400, "This form expired. Open the page again and resend the form.")


# Upload and mapping errors are shown at the field they concern (and in a summary at the top of
# the form). Each pair is (text in the ReconciliationError message, id of the control it concerns);
# the first match wins. A message with no match is shown in the summary only.
UPLOAD_ERROR_FIELDS = (
    ("Choose a CSV export", "csv_file"),
    ("source and an import type", "source"),
    ("already removed", "basis-unreflected"),
    ("buylist store", "source_account"),
    ("date", "observed_on"),
    ("CSV", "csv_file"),
    ("rows", "csv_file"),
)
MAPPING_ERROR_FIELDS = (
    ("quantity column", "map_quantity"),
    ("sale statuses", "eligible_statuses"),
    ("Confirm all rows", "confirmed_completed"),
    ("finish column", "default_finish"),
    ("statement reference", "map_reference"),
    ("line/item mapping", "map_line_id"),
)


def form_error(exc, fields):
    message = str(exc)
    field = next((control for text, control in fields if text in message), None)
    return {"message": message, "field": field}


def batch_or_404(batch_id):
    batch = db.session.get(ReconciliationBatch, batch_id)
    if batch is None:
        abort(404)
    return batch


@bp.route("/refresh-bulk", methods=["POST"])
def refresh_bulk():
    try:
        load_bulk_lookup(refresh=True)
    except (requests.RequestException, KeyError, OSError, ValueError) as exc:
        flash(f"Scryfall card data could not be refreshed: {exc}", "error")
    else:
        flash("Scryfall card data is ready for matching.", "success")
    return redirect(url_for("reconciliation.index"))


@bp.route("", methods=["GET", "POST"])
def index():
    error = None
    if request.method == "POST":
        try:
            upload = request.files.get("csv_file")
            if not upload or not upload.filename:
                raise ReconciliationError("Choose a CSV export to reconcile.")
            batch = create_batch(upload, request.form)
        except ReconciliationError as exc:
            error = form_error(exc, UPLOAD_ERROR_FIELDS)
        else:
            return redirect(url_for("reconciliation.mapping", batch_id=batch.id))
    # After an error the form shows the values that were sent, so the choice the message refers to is visible.
    values = request.form if request.method == "POST" else {}
    return render_template(
        "reconcile.html", batches=ReconciliationBatch.query.order_by(ReconciliationBatch.id.desc()).limit(50).all(),
        sources=SOURCES, today=date.today().isoformat(), error=error, values=values,
    )


@bp.route("/<int:batch_id>/map", methods=["GET", "POST"])
def mapping(batch_id):
    batch = batch_or_404(batch_id)
    if batch.state == "applied":
        return redirect(url_for("reconciliation.review", batch_id=batch.id))
    raw = json.loads(batch.raw_json)
    error = None
    if request.method == "POST":
        try:
            map_batch(batch, request.form)
        except ReconciliationError as exc:
            error = form_error(exc, MAPPING_ERROR_FIELDS)
        else:
            return redirect(url_for("reconciliation.review", batch_id=batch.id))
    suggestions = column_suggestions(raw["headers"])
    values = dict(suggestions, default_language="en")
    values.update(json.loads(batch.mapping_json))
    if request.method == "POST":
        values.update(request.form)
    return render_template(
        "reconcile_map.html", batch=batch, headers=raw["headers"], sample=raw["rows"][:5],
        fields=FIELDS, suggestions=suggestions, values=values, error=error,
    )


@bp.route("/<int:batch_id>/review", methods=["GET", "POST"])
def review(batch_id):
    batch = batch_or_404(batch_id)
    if batch.state == "mapping":
        return redirect(url_for("reconciliation.mapping", batch_id=batch.id))
    if request.method == "POST":
        try:
            if request.form.get("action") == "match":
                update_matches(batch, request.form)
            else:
                apply_review(batch, request.form)
        except ReconciliationError as exc:
            flash(str(exc), "error")
        else:
            # The applied page itself confirms an apply, so only a match update needs a message.
            if request.form.get("action") == "match":
                flash("Printing matches updated. Review the quantities before you apply.", "success")
        return redirect(url_for("reconciliation.review", batch_id=batch.id))
    rows, inventory = [], []
    if batch.state == "review":
        try:
            rows, inventory = prepare_preview(batch)
        except (ReconciliationError, OSError, ValueError) as exc:
            db.session.rollback()
            flash(f"This review could not be built: {exc}. Refresh the Scryfall card data or map the columns again.", "error")
            return redirect(url_for("reconciliation.mapping", batch_id=batch.id))
    results = json.loads(batch.results_json)
    # The saved results hold card names only. The ledger holds one entry per result, in the same order,
    # so it names each printing.
    entries = ReconciliationEntry.query.filter_by(batch_id=batch.id).order_by(ReconciliationEntry.id).all()
    if len(entries) == len(results):
        for result, entry in zip(results, entries):
            result["card"] = db.session.get(Card, entry.card_id)
    return render_template(
        "reconcile_review.html", batch=batch, rows=rows, inventory=inventory,
        preview_token=batch.preview_token, results=results,
    )


@bp.route("/inventory.csv")
def export_inventory():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Card Scryfall ID", "Name", "Set Code", "Set Name", "Collector Number", "Rarity", "Finish", "Finish Display", "Quantity"])
    for card in Card.query.filter(Card.quantity > 0).order_by(Card.name, Card.id).all():
        cells = [card.scryfall_id, card.name, card.set_code, card.set_name, card.collector_number, card.rarity, card.finish, card.finish_display, card.quantity]
        writer.writerow([f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in cells])
    return Response(output.getvalue(), content_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="cardchart-inventory.csv"'})
