import json
from datetime import date
from decimal import Decimal
from math import ceil

import requests
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from .goal_authoring import (
    activate_goal_manifest,
    apply_goal_review,
    build_candidate_manifest,
    build_candidate_preview,
    candidate_cards,
    create_goal_draft,
    delete_goal_draft,
    load_goal_draft,
    parse_filter,
    save_goal_draft,
)

from .goal_definitions import (
    GoalManifestError,
    GoalVersionDefinition,
    cardmarket_wants_mapping,
    goal_definition,
    goal_entry_definition,
    goal_entry_versions,
    parse_goal_manifest,
)
from .importer import REQUIRED_HEADERS, import_cards
from .goal_prices import record_goal_prices, goal_price_drops
from .models import Card, CollectionGoal, GoalCard, GoalCardPrinting, PriceSnapshot, db
from .ownership import canonical_inventory_scryfall_id, inventory_card_for
from .performance import (
    card_lots,
    card_movement,
    card_observation_history,
    observation_history,
    performance_summary,
    record_observation,
)
from .pricing import (
    cheapest_price_for_versions,
    load_eur_to_gbp_rate,
    load_goal_price_index,
    load_scryfall_price_index,
    price_for_printing,
    price_for_version,
    guide_metadata,
)
from .reconciliation_routes import protect_form
from .scryfall_bulk import bulk_cache_available, load_bulk_lookup, load_bulk_metadata

bp = Blueprint("main", __name__)
bp.before_request(protect_form)
GOAL_PAGE_SIZE = 20
GOAL_FILTERS = {"all", "missing", "owned", "drops"}
INVENTORY_PAGE_SIZE = 20
INVENTORY_SORT_OPTIONS = (
    ("name-asc", "Name: A to Z"),
    ("name-desc", "Name: Z to A"),
    ("set-asc", "Set and number"),
    ("price-desc", "Line value: high to low"),
    ("price-asc", "Line value: low to high"),
    ("unit-desc", "Price each: high to low"),
    ("unit-asc", "Price each: low to high"),
    ("quantity-desc", "Quantity: high to low"),
    ("added-desc", "Recently added"),
)
INVENTORY_SORTS = {value for value, _label in INVENTORY_SORT_OPTIONS}
INVENTORY_VIEWS = ("grid", "list")
INVENTORY_FINISHES = ("all", "nonfoil", "foil")
RARITY_ORDER = ("mythic", "rare", "uncommon", "common", "special", "bonus")
INVENTORY_DEFAULTS = {"sort": "name-asc", "view": "grid", "finish": "all"}
PRICE_SOURCE_LABELS = {"cardmarket_uk": "Cardmarket UK", "ebay_uk": "eBay UK", "cardmarket": "Cardmarket", "ebay": "eBay"}


@bp.route("/")
def index():
    return render_template("overview.html", **dashboard_context())


MOVER_FILTERS = ("all", "gainers", "fallers")
MOVER_PREVIEW_SIZE = 10
TOP_HOLDINGS_SIZE = 5
BREAKDOWN_SET_LIMIT = 8


@bp.route("/performance")
def performance():
    selected_movers = request.args.get("movers", "all")
    if selected_movers not in MOVER_FILTERS:
        selected_movers = "all"
    show_all = request.args.get("show") == "all"
    context = dashboard_context()
    movements = context["performance"]["movers"]
    mover_counts = {
        "all": len(movements),
        "gainers": sum(1 for mover in movements if Decimal(mover["change_gbp"]) > 0),
        "fallers": sum(1 for mover in movements if Decimal(mover["change_gbp"]) < 0),
    }
    if selected_movers != "all":
        movements = [
            mover for mover in movements
            if (
                Decimal(mover["change_gbp"]) > 0
                if selected_movers == "gainers"
                else Decimal(mover["change_gbp"]) < 0
            )
        ]
    context["performance"]["movers"] = movements
    mover_rows = movements if show_all else movements[:MOVER_PREVIEW_SIZE]
    scale_mover_bars(mover_rows)
    return render_template(
        "performance.html",
        selected_movers=selected_movers,
        show_all=show_all,
        mover_rows=mover_rows,
        mover_counts=mover_counts,
        mover_preview_size=MOVER_PREVIEW_SIZE,
        **context,
    )


def scale_mover_bars(movers):
    """Square-root bar lengths, scaled to the rows shown, so one outlier keeps small movers visible."""
    largest = max((abs(Decimal(mover["change_gbp"])) for mover in movers), default=Decimal("0"))
    root = largest.sqrt() if largest else Decimal("0")
    for mover in movers:
        amount = Decimal(mover["change_gbp"])
        mover["bar_percent"] = f"{abs(amount).sqrt() * 100 / root:.2f}" if root else "0"
        mover["direction"] = "negative" if amount < 0 else "positive"


def printing_identity(card):
    """"LTR · #246 · Foil": the exact printing and finish of an inventory line."""
    parts = [card.set_code.upper()]
    if card.collector_number:
        parts.append(f"#{card.collector_number}")
    parts.append(card.finish_display or card.finish)
    return " · ".join(parts)


def dashboard_context():
    cards = Card.query.filter(Card.quantity > 0).order_by(Card.name).all()
    price_index = {}
    rate_info = None
    if current_app.config["MARKET_PRICING_ENABLED"] and cards:
        price_index = load_scryfall_price_index(canonical_inventory_scryfall_id(card.scryfall_id) for card in cards)
        if price_index:
            rate_info = load_eur_to_gbp_rate()
    views = [inventory_card_view(card, price_index, rate_info) for card in cards]
    priced = [view for view in views if view["line_gbp"] is not None]
    total = sum((Decimal(view["line_gbp"]) for view in priced), Decimal("0"))
    quantity = sum(card.quantity for card in cards)
    performance = performance_summary(price_index, rate_info)
    performance["movers"] = sort_movers(performance["movers"])
    history = observation_history()
    goals = CollectionGoal.query.order_by(CollectionGoal.name).all()
    return {
        "portfolio": {"gbp": f"{total:.2f}" if priced or not cards else None, "priced_count": len(priced), "inventory_count": len(cards), "quantity": quantity},
        "performance": performance,
        "mover_preview": mover_preview(performance["movers"]),
        "history": history,
        "history_rows": history_rows(history),
        "period": period_change(history),
        "goals": goals,
        "goal_views": goal_views(goals),
        "top_holdings": top_holdings(priced),
        "breakdown": value_breakdown(priced),
        "rate_info": rate_info,
        "guide_metadata": guide_metadata(),
    }


def sort_movers(movers):
    """Largest absolute guide change first; ties by name, then printing."""
    for mover in movers:
        mover["identity"] = printing_identity(mover["card"])
    return sorted(
        movers,
        key=lambda mover: (
            -abs(Decimal(mover["change_gbp"])),
            mover["card"].name.casefold(),
            mover["identity"],
        ),
    )


def mover_preview(movers, size=3):
    gainers = [mover for mover in movers if Decimal(mover["change_gbp"]) > 0]
    fallers = [mover for mover in movers if Decimal(mover["change_gbp"]) < 0]
    return {
        "gainers": sorted(gainers, key=lambda mover: -Decimal(mover["change_gbp"]))[:size],
        "fallers": sorted(fallers, key=lambda mover: Decimal(mover["change_gbp"]))[:size],
    }


def top_holdings(priced_views, size=TOP_HOLDINGS_SIZE):
    """The most valuable priced inventory lines; unpriced lines never rank."""
    ranked = sorted(
        priced_views,
        key=lambda view: (-Decimal(view["line_gbp"]), view["card"].name.casefold()),
    )
    return ranked[:size]


def value_breakdown(priced_views):
    """Priced line value grouped by set, rarity and finish. Shares are of the priced total."""
    total = sum((Decimal(view["line_gbp"]) for view in priced_views), Decimal("0"))

    def group(label_for):
        buckets = {}
        for view in priced_views:
            label = label_for(view["card"])
            bucket = buckets.setdefault(label, {"label": label, "total": Decimal("0"), "line_count": 0})
            bucket["total"] += Decimal(view["line_gbp"])
            bucket["line_count"] += 1
        return sorted(buckets.values(), key=lambda bucket: (-bucket["total"], bucket["label"].casefold()))

    def present(buckets):
        return [
            {
                "label": bucket["label"],
                "gbp": f"{bucket['total']:.2f}",
                "share": f"{bucket['total'] * 100 / total:.1f}" if total else "0.0",
                "line_count": bucket["line_count"],
                **({"group_count": bucket["group_count"]} if "group_count" in bucket else {}),
            }
            for bucket in buckets
        ]

    sets = group(lambda card: card.set_name or card.set_code.upper())
    if len(sets) > BREAKDOWN_SET_LIMIT + 1:
        rest = sets[BREAKDOWN_SET_LIMIT:]
        sets = sets[:BREAKDOWN_SET_LIMIT] + [{
            "label": "Other sets",
            "total": sum((bucket["total"] for bucket in rest), Decimal("0")),
            "line_count": sum(bucket["line_count"] for bucket in rest),
            "group_count": len(rest),
        }]
    return {
        "total_gbp": f"{total:.2f}",
        "line_count": len(priced_views),
        "set": present(sets),
        "rarity": present(group(lambda card: (card.rarity or "Unknown").capitalize())),
        "finish": present(group(lambda card: card.finish_display or card.finish)),
    }


def history_rows(history):
    """Snapshots newest first, each with its recorded change from the previous snapshot."""
    rows = []
    previous = None
    for point in history:
        change = None
        if previous is not None and previous["gbp"] is not None and point["gbp"] is not None:
            change = f"{Decimal(point['gbp']) - Decimal(previous['gbp']):.2f}"
        rows.append({**point, "change_gbp": change})
        previous = point
    return list(reversed(rows))


def period_change(history):
    """Recorded change from the first priced snapshot to the last snapshot (the chart's All range)."""
    if len(history) < 2:
        return None
    last = history[-1]
    first = next((point for point in history[:-1] if point["gbp"] is not None), history[0])
    if first["gbp"] is None or last["gbp"] is None:
        return {"since": first["observed_at"], "change_gbp": None, "percent": None}
    start, end = Decimal(first["gbp"]), Decimal(last["gbp"])
    change = end - start
    return {
        "since": first["observed_at"],
        "change_gbp": f"{change:.2f}",
        "percent": f"{change * 100 / start:.2f}" if start else None,
    }


def goal_views(goals):
    """Per-goal progress, owned and missing guide summaries and price-drop counts.

    Reuses the goal page's own summary and drop services. Goal values are never
    added to the collection value: one inventory line can satisfy several goals.
    """
    price_index = {}
    rate_info = None
    if current_app.config["MARKET_PRICING_ENABLED"] and goals:
        price_index = load_goal_price_index()
        if price_index:
            rate_info = load_eur_to_gbp_rate()
    views = []
    for goal in goals:
        summary = goal_price_summary(goal.cards, price_index, rate_info)
        drops = goal_price_drops(goal, price_index, rate_info)
        owned_count = summary["owned"]["card_count"]
        total_count = owned_count + summary["missing"]["card_count"]
        views.append({
            "goal": goal,
            "owned_count": owned_count,
            "total_count": total_count,
            "remaining": total_count - owned_count,
            "percentage": round(owned_count * 100 / total_count) if total_count else 0,
            "state": goal.state,
            "owned": summary["owned"],
            "missing": summary["missing"],
            "drop_status": drops["status"],
            "drop_count": len(drops["cards"]) if drops["status"] == "ready" else None,
        })
    return views


@bp.route("/guides/refresh", methods=["POST"])
def refresh_guides():
    destination = request.form.get("return_to", "")
    # Control characters are dropped by URL parsing, so "/<tab>/host" would become "//host".
    if (
        not destination.startswith("/") or destination.startswith("//") or "\\" in destination
        or any(ord(character) < 32 or ord(character) == 127 for character in destination)
    ):
        destination = url_for("main.index")
    previous = load_bulk_metadata()
    try:
        load_bulk_lookup(refresh=True)
        current_app.extensions.pop("cardchart_scryfall_prices", None)
        current_app.extensions.pop("cardchart_eur_gbp_rate", None)
        rates = load_eur_to_gbp_rate()
    except (requests.RequestException, KeyError, OSError, ValueError) as exc:
        flash(f"Guide refresh failed: {exc}. The last good guide prices are still in use.", "error")
        return redirect(destination)

    try:
        record_observation(rate_info=rates)
        record_goal_prices(rates)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Guide data refreshed but observation recording failed.")
        flash("Guide prices refreshed, but price history could not be saved. Select Refresh guides again.", "error")
        return redirect(destination)
    if rates is None:
        flash("Guide prices refreshed, but the ECB exchange rate is unavailable, so GBP values cannot be shown.", "warning")
    else:
        outcome = "Guide prices checked: Scryfall has no newer prices." if previous == load_bulk_metadata() else "Guide prices updated from Scryfall."
        # Non-breaking spaces keep the date on one line in the toast.
        rate_date = current_app.jinja_env.filters["shortdate"](rates["rate_date"]).replace(" ", "\u00a0")
        flash(f"{outcome} ECB exchange rate from {rate_date}. Today's collection value is recorded on the chart.", "success")
    return redirect(destination)


@bp.route("/inventory")
def inventory():
    cards = Card.query.order_by(Card.name).all()
    search_query = request.args.get("q", "").strip()
    selected_sort = request.args.get("sort", "name-asc")
    if selected_sort not in INVENTORY_SORTS:
        selected_sort = "name-asc"
    price_index = {}
    rate_info = None
    if current_app.config["MARKET_PRICING_ENABLED"] and cards:
        price_index = load_scryfall_price_index(
            canonical_inventory_scryfall_id(card.scryfall_id) for card in cards
        )
        if price_index:
            rate_info = load_eur_to_gbp_rate()
    selected_view = request.args.get("view", "grid")
    if selected_view not in INVENTORY_VIEWS:
        selected_view = "grid"
    all_card_views = [
        inventory_card_view(card, price_index, rate_info) for card in cards
    ]
    # Whole-collection totals keep their scope under every search, filter and page.
    collection = inventory_totals(all_card_views)
    filters = inventory_filters(request.args, cards)
    matching_views = [
        view for view in all_card_views if inventory_view_passes(view, search_query, filters)
    ]
    matching_views = sort_inventory_views(matching_views, selected_sort)
    total_results = len(matching_views)
    total_pages = max(1, ceil(total_results / INVENTORY_PAGE_SIZE))
    page = max(1, request.args.get("page", 1, type=int))
    page = min(page, total_pages)
    page_start = (page - 1) * INVENTORY_PAGE_SIZE
    card_views = matching_views[page_start:page_start + INVENTORY_PAGE_SIZE]
    for view in card_views:
        view["movement"] = card_movement(view["card"], view["price"]["gbp"]) if view["card"].quantity > 0 else None

    query_params = inventory_query_params(search_query, selected_sort, selected_view, filters)

    def collection_url(**changes):
        """The Collection URL with the current parameters, changed as given; defaults are left out."""
        return url_for("main.inventory", **inventory_query_params(
            changes.get("q", search_query),
            changes.get("sort", selected_sort),
            changes.get("view", selected_view),
            {**filters, **{key: value for key, value in changes.items() if key in filters}},
        ))

    return render_template(
        "index.html",
        card_views=card_views,
        inventory_total=collection["gbp"],
        priced_count=collection["priced_count"],
        inventory_count=collection["line_count"],
        inventory_quantity=collection["quantity"],
        matching_total=inventory_totals(matching_views),
        total_results=total_results,
        search_query=search_query,
        selected_sort=selected_sort,
        sort_options=INVENTORY_SORT_OPTIONS,
        selected_view=selected_view,
        filters=filters,
        facets=inventory_facets(all_card_views, cards, search_query, filters),
        active_filters=active_inventory_filters(search_query, filters, cards, collection_url),
        filter_count=sum(1 for key in ("finish", "rarity", "set", "priced") if filters[key] not in ("", "all")),
        clear_url=collection_url(q="", finish="all", rarity="", set="", priced=""),
        collection_url=collection_url,
        query_params=query_params,
        page=page,
        total_pages=total_pages,
        rate_info=rate_info,
        guide_metadata=guide_metadata(),
    )


def inventory_totals(views):
    """Line count, card count and priced guide total of the given inventory views. Unknown is never zero."""
    priced = [view for view in views if view["line_gbp"] is not None]
    total = sum((Decimal(view["line_gbp"]) for view in priced), Decimal("0"))
    return {
        "line_count": len(views),
        "quantity": sum(view["card"].quantity for view in views),
        "priced_count": len(priced),
        "unpriced_count": len(views) - len(priced),
        "gbp": f"{total:.2f}" if priced or not views else None,
    }


def finish_group(card):
    """Plain cards are non-foil; foil, etched and every other treatment group as foil."""
    return "nonfoil" if card.finish.lower() == "nonfoil" else "foil"


def rarity_sort_key(rarity):
    return (RARITY_ORDER.index(rarity) if rarity in RARITY_ORDER else len(RARITY_ORDER), rarity)


def inventory_filters(args, cards):
    """Valid filter parameters only; an unknown value means that filter is off."""
    finish = args.get("finish", "all")
    rarity = args.get("rarity", "").strip().lower()
    set_code = args.get("set", "").strip().lower()
    return {
        "finish": finish if finish in INVENTORY_FINISHES else "all",
        "rarity": rarity if rarity in {card.rarity.lower() for card in cards} else "",
        "set": set_code if set_code in {card.set_code.lower() for card in cards} else "",
        "priced": "no" if args.get("priced") == "no" else "",
    }


def inventory_view_passes(view, search_query, filters, skip=None):
    """Search plus every active filter except the one named in skip (used for facet counts)."""
    card = view["card"]
    if not inventory_view_matches(view, search_query):
        return False
    if skip != "finish" and filters["finish"] != "all" and finish_group(card) != filters["finish"]:
        return False
    if skip != "rarity" and filters["rarity"] and card.rarity.lower() != filters["rarity"]:
        return False
    if skip != "set" and filters["set"] and card.set_code.lower() != filters["set"]:
        return False
    if skip != "priced" and filters["priced"] == "no" and view["line_gbp"] is not None:
        return False
    return True


def finish_group_label(cards):
    """"Foil", or "Foil and etched foil" when other treatments are grouped with foil.

    The extra treatments use the same words as their finish badges (finish_display), so the chip,
    the badge and the list name a finish the same way.
    """
    extras = sorted({
        (card.finish_display or card.finish).lower()
        for card in cards
        if finish_group(card) == "foil" and card.finish.lower() != "foil"
    })
    return "Foil and " + ", ".join(extras) if extras else "Foil"


def inventory_facets(views, cards, search_query, filters):
    """Filter options with line counts under the search and the other active filters."""
    def counted(dimension):
        return [view for view in views if inventory_view_passes(view, search_query, filters, skip=dimension)]

    finish_views = counted("finish")
    finish_labels = {"all": "All", "nonfoil": "Non-foil", "foil": finish_group_label(cards)}
    finish = [
        {
            "value": value,
            "label": finish_labels[value],
            "count": len(finish_views) if value == "all" else sum(1 for view in finish_views if finish_group(view["card"]) == value),
        }
        for value in INVENTORY_FINISHES
    ]
    rarity_views = counted("rarity")
    rarity = [{"value": "", "label": "All", "count": len(rarity_views)}] + [
        {
            "value": value,
            "label": value.capitalize(),
            "count": sum(1 for view in rarity_views if view["card"].rarity.lower() == value),
        }
        for value in sorted({card.rarity.lower() for card in cards}, key=rarity_sort_key)
    ]
    set_views = counted("set")
    set_names = {}
    for card in cards:
        set_names.setdefault(card.set_code.lower(), card.set_name or card.set_code.upper())
    sets = [
        {
            "value": code,
            "label": name,
            "count": sum(1 for view in set_views if view["card"].set_code.lower() == code),
        }
        for code, name in sorted(set_names.items(), key=lambda item: item[1].casefold())
    ]
    priced_views = counted("priced")
    return {
        "finish": finish,
        "rarity": rarity,
        "set": sets,
        "set_total": len(set_views),
        "unpriced": sum(1 for view in priced_views if view["line_gbp"] is None),
    }


def inventory_query_params(search_query, selected_sort, selected_view, filters):
    """Query arguments that differ from the defaults, in a stable order."""
    params = {
        "q": search_query,
        "sort": selected_sort,
        "view": selected_view,
        "finish": filters["finish"],
        "rarity": filters["rarity"],
        "set": filters["set"],
        "priced": filters["priced"],
    }
    return {key: value for key, value in params.items() if value and value != INVENTORY_DEFAULTS.get(key)}


def active_inventory_filters(search_query, filters, cards, collection_url):
    """Removable chips for the active search and filters."""
    active = []
    if search_query:
        active.append({"kind": "Search", "label": f"“{search_query}”", "remove_url": collection_url(q="")})
    if filters["finish"] != "all":
        label = "Non-foil" if filters["finish"] == "nonfoil" else finish_group_label(cards)
        active.append({"kind": "Finish", "label": label, "remove_url": collection_url(finish="all")})
    if filters["rarity"]:
        active.append({"kind": "Rarity", "label": filters["rarity"].capitalize(), "remove_url": collection_url(rarity="")})
    if filters["set"]:
        name = next((card.set_name for card in cards if card.set_code.lower() == filters["set"]), filters["set"].upper())
        active.append({"kind": "Set", "label": name, "remove_url": collection_url(set="")})
    if filters["priced"]:
        active.append({"kind": "Price", "label": "Unpriced only", "remove_url": collection_url(priced="")})
    return active


def inventory_card_view(card, price_index, rate_info):
    price = price_for_printing(
        canonical_inventory_scryfall_id(card.scryfall_id),
        card.finish,
        price_index,
        rate_info,
    )
    line_gbp = (
        Decimal(price["gbp"]) * card.quantity
        if price["gbp"] is not None
        else None
    )
    return {
        "card": card,
        "price": price,
        "line_gbp": f"{line_gbp:.2f}" if line_gbp is not None else None,
        "identity": printing_identity(card),
    }


def inventory_view_matches(view, search_query):
    if not search_query:
        return True
    card = view["card"]
    haystack = " ".join(
        (
            card.name,
            card.set_name,
            card.set_code,
            card.collector_number,
            card.finish,
            card.finish_display,
        )
    ).casefold()
    return search_query.casefold() in haystack


def sort_inventory_views(views, selected_sort):
    name_key = lambda view: (
        view["card"].name.casefold(),
        view["card"].set_code.casefold(),
        view["card"].collector_number.casefold(),
    )
    if selected_sort == "name-desc":
        return sorted(views, key=name_key, reverse=True)
    if selected_sort == "set-asc":
        return sorted(
            views,
            key=lambda view: (
                view["card"].set_name.casefold(),
                view["card"].collector_number.casefold(),
                view["card"].name.casefold(),
            ),
        )
    if selected_sort == "quantity-desc":
        return sorted(
            views,
            key=lambda view: (-view["card"].quantity, *name_key(view)),
        )
    if selected_sort == "added-desc":
        return sorted(
            views,
            key=lambda view: (view["card"].created_at, view["card"].id),
            reverse=True,
        )
    if selected_sort in {"price-asc", "price-desc", "unit-asc", "unit-desc"}:
        # Line value or unit guide price; unpriced lines always follow priced ones.
        amount = (
            (lambda view: view["line_gbp"])
            if selected_sort.startswith("price")
            else (lambda view: view["price"]["gbp"])
        )
        priced = [view for view in views if amount(view) is not None]
        unavailable = [view for view in views if amount(view) is None]
        priced.sort(
            key=lambda view: (Decimal(amount(view)), name_key(view)),
            reverse=selected_sort.endswith("desc"),
        )
        return priced + sorted(unavailable, key=name_key)
    return sorted(views, key=name_key)


@bp.route("/goals")
def goals():
    goals = CollectionGoal.query.order_by(CollectionGoal.name).all()
    return render_template("goals.html", goals=goals, goal_views=goal_views(goals))


@bp.route("/goals/new", methods=["GET", "POST"])
def new_goal():
    form_values = request.form if request.method == "POST" else {}
    form_error = None
    if request.method == "POST":
        try:
            manifest = build_goal_candidate_from_form(request.form)
            parse_goal_manifest(manifest)
            draft_id = create_goal_draft(manifest)
        except (GoalManifestError, ValueError, OSError) as exc:
            # Shown at the fields it concerns and in a summary at the top of the form.
            form_error = {"message": str(exc), "fields": getattr(exc, "fields", None) or new_goal_error_fields(str(exc))}
        else:
            return redirect(url_for("main.review_goal_draft", draft_id=draft_id))

    lookup = load_bulk_lookup(refresh=False) if bulk_cache_available() else None
    return render_template(
        "new_goal.html",
        bulk_available=bulk_cache_available(),
        bulk_metadata=load_bulk_metadata(),
        set_catalog=lookup.set_catalog() if lookup else (),
        form_values=form_values,
        form_error=form_error,
    )


# Form control names for each "Complete these fields" label, in the wording that message uses.
NEW_GOAL_REQUIRED_LABELS = {
    "slug": "slug", "title": "title", "description": "description",
    "set code": "set_code", "language": "language",
}


def new_goal_error_fields(message):
    """Names of the new-goal form controls an error message concerns (presentation only)."""
    if message.startswith("Complete these fields:"):
        listed = message.split(":", 1)[1].strip().rstrip(".").split(", ")
        return [NEW_GOAL_REQUIRED_LABELS[label] for label in listed if label in NEW_GOAL_REQUIRED_LABELS]
    if "slug" in message and "already exists" in message:
        return ["slug"]
    if message.startswith("Collector From"):
        return ["collector_from"]
    if message.startswith("Collector To"):
        return ["collector_to"]
    if message.startswith("The first collector number"):
        return ["collector_from", "collector_to"]
    if message.startswith(("Invalid filter", "Invalid Scryfall field name")):
        return ["metadata_filters"]
    return []


@bp.route("/goals/new/preview")
def preview_goal_cards():
    set_code = request.args.get("set_code", "").strip()
    language = request.args.get("language", "en").strip()
    if not set_code or not language:
        return jsonify({"error": "Choose a set and language first."}), 400
    # "fields" names the form controls an error concerns, so the page can show it at those fields.
    error_fields = []
    try:
        error_fields = ["collector_from"]
        collector_from = optional_form_integer(request.args, "collector_from")
        error_fields = ["collector_to"]
        collector_to = optional_form_integer(request.args, "collector_to")
        error_fields = ["collector_from", "collector_to"]
        if (
            collector_from is not None
            and collector_to is not None
            and collector_from > collector_to
        ):
            raise GoalManifestError(
                "The first collector number must not be higher than the last."
            )
        error_fields = ["metadata_filters"]
        filter_lines = request.args.get("metadata_filters", "").splitlines()
        filters = tuple(
            parse_filter(line.strip()) for line in filter_lines if line.strip()
        )
        error_fields = []
        lookup = load_bulk_lookup(refresh=False)
        if lookup is None:
            raise GoalManifestError(
                "No local Scryfall bulk data exists. Refresh it first."
            )
        cards = candidate_cards(
            lookup,
            set_code=set_code,
            language=language,
            collector_from=collector_from,
            collector_to=collector_to,
            filters=filters,
        )
        if not cards:
            raise GoalManifestError("No Scryfall cards matched those filters.")
    except (GoalManifestError, ValueError) as exc:
        return jsonify({"error": str(exc), "fields": error_fields}), 400
    return jsonify(build_candidate_preview(cards, set_code))


@bp.route("/goals/new/refresh-bulk", methods=["POST"])
def refresh_goal_bulk():
    try:
        lookup = load_bulk_lookup(refresh=True)
    except (requests.RequestException, KeyError, OSError, ValueError) as exc:
        flash(f"Scryfall card data could not be downloaded: {exc}", "error")
    else:
        flash(f"Scryfall card data is ready: {len(lookup.cards):,} cards.", "success")
    return redirect(url_for("main.new_goal"))


@bp.route("/goals/new/<draft_id>/review", methods=["GET", "POST"])
def review_goal_draft(draft_id):
    draft = goal_draft_or_404(draft_id)
    if request.method == "POST":
        reviewed = apply_goal_review(draft, request.form)
        try:
            parse_goal_manifest(reviewed)
            save_goal_draft(draft_id, reviewed)
            lookup = load_bulk_lookup(refresh=False)
            if lookup is None:
                raise GoalManifestError(
                    "The Scryfall bulk cache is missing. Refresh it before activation."
                )
            definition = activate_goal_manifest(reviewed, lookup)
        except (GoalManifestError, OSError) as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.review_goal_draft", draft_id=draft_id))

        delete_goal_draft(draft_id)
        goal = CollectionGoal.query.filter_by(slug=definition.slug).one()
        owned_message = (
            f" Found {goal.owned_count} already owned in your collection."
            if goal.owned_count
            else ""
        )
        flash(
            f"Created {definition.title} with {len(definition.entries)} cards."
            f"{owned_message}",
            "success",
        )
        return redirect(url_for("main.goal_detail", slug=definition.slug))

    return render_template("review_goal.html", draft=draft, draft_id=draft_id)


@bp.route("/goals/new/<draft_id>/discard", methods=["POST"])
def discard_goal_draft(draft_id):
    goal_draft_or_404(draft_id)
    delete_goal_draft(draft_id)
    flash("Goal draft discarded.", "success")
    return redirect(url_for("main.goals"))


def build_goal_candidate_from_form(form):
    required = {
        "slug": form.get("slug", "").strip(),
        "title": form.get("title", "").strip(),
        "description": form.get("description", "").strip(),
        "set_code": form.get("set_code", "").strip(),
        "language": form.get("language", "").strip(),
    }
    missing = [label.replace("_", " ") for label, value in required.items() if not value]
    if missing:
        raise GoalManifestError(f"Complete these fields: {', '.join(missing)}.")
    if goal_definition(required["slug"]) is not None:
        raise GoalManifestError(f"Goal slug {required['slug']!r} already exists.")
    if CollectionGoal.query.filter_by(slug=required["slug"]).first() is not None:
        raise GoalManifestError(f"Goal slug {required['slug']!r} already exists.")

    collector_from = optional_form_integer(form, "collector_from")
    collector_to = optional_form_integer(form, "collector_to")
    if (
        collector_from is not None
        and collector_to is not None
        and collector_from > collector_to
    ):
        raise GoalManifestError("The first collector number must not be higher than the last.")

    expansion = form.get("cardmarket_expansion", "").strip() or None
    market_version = form.get("cardmarket_version", "").strip() or None
    if (expansion is None) != (market_version is None):
        raise GoalManifestError(
            "Provide both Cardmarket expansion and version, or leave both blank.",
            fields=["cardmarket_expansion", "cardmarket_version"],
        )

    filter_lines = form.get("metadata_filters", "").splitlines()
    try:
        filters = tuple(parse_filter(line.strip()) for line in filter_lines if line.strip())
    except ValueError as exc:
        raise GoalManifestError(str(exc)) from exc

    lookup = load_bulk_lookup(refresh=False)
    if lookup is None:
        raise GoalManifestError(
            "No local Scryfall bulk data exists. Refresh it before finding cards."
        )
    cards = candidate_cards(
        lookup,
        set_code=required["set_code"],
        language=required["language"],
        collector_from=collector_from,
        collector_to=collector_to,
        filters=filters,
    )
    if not cards:
        raise GoalManifestError("No Scryfall cards matched those filters.")
    manifest = build_candidate_manifest(
        **required,
        cards=cards,
        cardmarket_expansion=expansion,
        cardmarket_version=market_version,
    )
    selected_json = form.get("selected_entry_keys")
    if selected_json is not None:
        try:
            selected_keys = json.loads(selected_json)
        except (TypeError, ValueError) as exc:
            raise GoalManifestError("The selected-card preview is invalid.") from exc
        if not isinstance(selected_keys, list) or not all(
            isinstance(key, str) for key in selected_keys
        ):
            raise GoalManifestError("The selected-card preview is invalid.")
        selected_keys = set(selected_keys)
        manifest["entries"] = [
            entry for entry in manifest["entries"] if entry["key"] in selected_keys
        ]
        if not manifest["entries"]:
            raise GoalManifestError("Select at least one card for the goal.")
        manifest["image_url"] = manifest["entries"][0].get("image_url")
    return manifest


def optional_form_integer(form, key):
    raw_value = form.get(key, "").strip()
    if not raw_value:
        return None
    try:
        return int(raw_value)
    except ValueError as exc:
        raise GoalManifestError(
            f"{key.replace('_', ' ').title()} must be a whole number."
        ) from exc


def goal_draft_or_404(draft_id):
    try:
        draft = load_goal_draft(draft_id)
    except GoalManifestError:
        abort(404)
    if draft is None:
        abort(404)
    return draft


@bp.route("/goals/<slug>")
def goal_detail(slug):
    goal = CollectionGoal.query.filter_by(slug=slug).first_or_404()
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in GOAL_FILTERS:
        selected_filter = "all"
    selected_view = request.args.get("view", "cards")
    if selected_view not in {"cards", "binder"}:
        selected_view = "cards"
    page_size = 9 if selected_view == "binder" else GOAL_PAGE_SIZE
    price_index = {}
    rate_info = None
    if current_app.config["MARKET_PRICING_ENABLED"]:
        price_index = load_goal_price_index()
        if price_index:
            rate_info = load_eur_to_gbp_rate()
    price_summary = goal_price_summary(goal.cards, price_index, rate_info)
    drops = goal_price_drops(goal, price_index, rate_info)
    cards = goal.cards
    if selected_view == "cards" and selected_filter == "owned":
        cards = [card for card in cards if card.is_owned]
    elif selected_view == "cards" and selected_filter == "missing":
        cards = [card for card in cards if not card.is_owned]
    elif selected_view == "cards" and selected_filter == "drops":
        cards = [card for card in cards if card.id in drops["cards"]]

    total_cards = len(cards)
    total_pages = max(1, ceil(total_cards / page_size))
    page = max(1, request.args.get("page", 1, type=int))
    focus_id = request.args.get("focus", type=int)
    if focus_id is not None:
        position = next((i for i, card in enumerate(cards) if card.id == focus_id), None)
        if position is not None:
            page = position // page_size + 1
    page = min(page, total_pages)
    page_start = (page - 1) * page_size
    page_cards = cards[page_start:page_start + page_size]
    card_views = [goal_card_view(card, price_index, rate_info) for card in page_cards]
    for view in card_views:
        view["matches_filter"] = (
            view["card"].id in drops["cards"] if selected_filter == "drops"
            else selected_filter == "all" or view["card"].is_owned == (selected_filter == "owned")
        )
        view["price_drops"] = drops["cards"].get(view["card"].id, [])
    return render_template(
        "goal_detail.html",
        goal=goal,
        card_views=card_views,
        selected_filter=selected_filter,
        selected_view=selected_view,
        page=page,
        total_pages=total_pages,
        total_cards=total_cards,
        rate_info=rate_info,
        price_summary=price_summary,
        price_drops=drops,
        guide_metadata=guide_metadata(),
    )


@bp.route("/goals/<slug>/exports/cardmarket-wants.txt")
def export_cardmarket_wants(slug):
    goal = CollectionGoal.query.filter_by(slug=slug).first_or_404()
    definition = goal_definition(slug)
    if definition is None:
        return Response("Cardmarket export is not configured for this goal.\n", 404)

    missing_cards = [card for card in goal.cards if not card.is_owned]
    lines = []
    for card in missing_cards:
        entry = goal_entry_definition(slug, card.stable_key)
        mapping = cardmarket_wants_mapping(definition, entry) if entry else None
        if mapping is None:
            return Response(
                "Cardmarket export is not configured for this goal.\n", 404
            )
        market_version, expansion = mapping
        lines.append(f"1x {card.name} ({market_version}) ({expansion})")
    body = "\r\n".join(lines)
    if body:
        body += "\r\n"
    return Response(
        body,
        content_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{goal.slug}-cardmarket-wants.txt"'
            )
        },
    )


def goal_card_view(card, price_index, rate_info):
    versions = versions_for_goal_card(card)
    selected_version = versions[0]
    active_printing = next(
        iter(card.owned_printings),
        None,
    )
    if active_printing:
        selected_version = next(
            (
                version
                for version in versions
                if version.scryfall_id == active_printing.scryfall_id.lower()
                and version.finish == active_printing.finish.lower()
                and version.language == active_printing.language.lower()
            ),
            selected_version,
        )
    version_prices = {
        version.key: price_for_version(version, price_index, rate_info)
        for version in versions
    }

    def is_selected(printing):
        return (
            printing.scryfall_id.lower() == selected_version.scryfall_id
            and printing.finish.lower() == selected_version.finish
            and printing.language.lower() == selected_version.language
        )

    # A quick save writes even when nothing was changed: Owned sets every other recorded version
    # to zero and Missing deletes every record. The inspector warns from the start in that case.
    if card.is_owned:
        save_changes_records = any(printing.quantity and not is_selected(printing) for printing in card.printings)
    else:
        save_changes_records = bool(card.printings)
    return {
        "card": card,
        "versions": versions,
        "selected_version": selected_version,
        "save_changes_records": save_changes_records,
        "version_prices": version_prices,
        "selected_price": version_prices[selected_version.key],
    }


def goal_price_summary(cards, price_index, rate_info):
    buckets = {
        "owned": {"card_count": 0, "priced_count": 0, "total": Decimal("0")},
        "missing": {"card_count": 0, "priced_count": 0, "total": Decimal("0")},
    }
    for card in cards:
        is_owned = card.is_owned
        bucket = buckets["owned" if is_owned else "missing"]
        bucket["card_count"] += 1
        price = (
            owned_card_price(card, price_index, rate_info)
            if is_owned
            else cheapest_missing_card_price(card, price_index, rate_info)
        )
        if price is None:
            continue
        bucket["priced_count"] += 1
        bucket["total"] += price

    for bucket in buckets.values():
        bucket["gbp"] = (
            f"{bucket['total']:.2f}"
            if bucket["priced_count"] or not bucket["card_count"]
            else None
        )
        del bucket["total"]
    return buckets


def owned_card_price(card, price_index, rate_info):
    versions = {
        (version.scryfall_id, version.finish, version.language): version
        for version in versions_for_goal_card(card)
    }
    total = Decimal("0")
    active_printings = card.owned_printings
    if not active_printings:
        return None

    for printing in active_printings:
        version = versions.get(
            (printing.scryfall_id.lower(), printing.finish.lower(), printing.language.lower())
        )
        if version is None:
            return None
        price = price_for_version(version, price_index, rate_info)
        if price["gbp"] is None:
            return None
        total += Decimal(price["gbp"]) * printing.quantity
    return total


def cheapest_missing_card_price(card, price_index, rate_info):
    cheapest = cheapest_price_for_versions(
        versions_for_goal_card(card), price_index, rate_info
    )
    return Decimal(cheapest["gbp"]) if cheapest else None


def versions_for_goal_card(card):
    versions = goal_entry_versions(card.goal.slug, card.stable_key)
    if not versions:
        accepted_ids = tuple(
            value for value in card.accepted_scryfall_ids.split(",") if value
        )
        versions = (
            GoalVersionDefinition(
                "nonfoil",
                "Non-foil",
                accepted_ids[0] if accepted_ids else "",
                card.expected_collector_number or "",
                "nonfoil",
                "en",
            ),
        )
    return versions


@bp.route("/goals/<slug>/cards/<int:goal_card_id>/edit")
def edit_goal_card(slug, goal_card_id):
    goal_card = goal_card_for_slug(slug, goal_card_id)
    inventory = Card.query.order_by(Card.name).all()
    printing = next(
        (printing for printing in goal_card.printings if printing.quantity > 0),
        goal_card.printings[0] if goal_card.printings else None,
    )
    if request.args.get("printing_id"):
        printing = GoalCardPrinting.query.filter_by(
            id=request.args.get("printing_id", type=int), goal_card_id=goal_card.id
        ).first_or_404()
    versions = versions_for_goal_card(goal_card)
    selected_version = next((version.key for version in versions if printing and
        (version.scryfall_id, version.finish, version.language) ==
        (printing.scryfall_id.lower(), printing.finish.lower(), printing.language.lower())), None)
    return render_template(
        "edit_goal_card.html", goal=goal_card.goal, goal_card=goal_card,
        printing=printing, inventory=inventory, versions=versions, selected_version=selected_version
    )


@bp.route("/goals/<slug>/cards/<int:goal_card_id>", methods=["POST"])
def update_goal_card(slug, goal_card_id):
    goal_card = goal_card_for_slug(slug, goal_card_id)
    if request.form.get("status") == "missing":
        for printing in goal_card.printings:
            db.session.delete(printing)
    elif request.form.get("status") == "owned":
        try:
            version = next((v for v in versions_for_goal_card(goal_card) if v.key == request.form.get("version")), None)
            if version is None or not version.scryfall_id:
                raise ValueError("Choose an accepted version for this goal.")
            printing = None
            if request.form.get("printing_id"):
                printing = GoalCardPrinting.query.filter_by(id=int(request.form["printing_id"]), goal_card_id=goal_card.id).first()
                if printing is None:
                    raise ValueError("That owned version was not found. Reopen the editor.")
            if any(p is not printing and (p.scryfall_id.lower(), p.finish.lower(), p.language.lower()) ==
                   (version.scryfall_id, version.finish, version.language) for p in goal_card.printings):
                raise ValueError("This version is already recorded as owned. Edit that entry instead.")
            selected_card = None
            if request.form.get("card_id"):
                selected_card = db.session.get(Card, int(request.form["card_id"]))
                if selected_card is None or (
                    canonical_inventory_scryfall_id(selected_card.scryfall_id), selected_card.finish.lower(),
                    selected_card.set_code.lower(), selected_card.collector_number
                ) != (version.scryfall_id, version.finish, version.set_code or goal_card.expected_set_code, version.collector_number):
                    raise ValueError("The imported card must match the selected printing and finish.")
            # A sold-out line supplies no quantity: the owner says the card is owned, so the typed quantity counts.
            quantity = selected_card.quantity if selected_card and selected_card.quantity > 0 else int(request.form.get("quantity", ""))
            if quantity < 1:
                raise ValueError("Quantity must be at least one.")
            acquired_at = request.form.get("acquired_at")
            acquired_at = date.fromisoformat(acquired_at) if acquired_at else None
        except ValueError as exc:
            flash(f"Ownership was not changed. {exc}", "error")
            return redirect(url_for("main.edit_goal_card", slug=slug, goal_card_id=goal_card_id, printing_id=request.form.get("printing_id") or None))
        printing = printing or GoalCardPrinting(goal_card=goal_card)
        printing.card = selected_card
        printing.scryfall_id = version.scryfall_id
        printing.set_code = version.set_code or goal_card.expected_set_code
        printing.collector_number = version.collector_number
        printing.language = version.language
        printing.finish = version.finish
        printing.quantity = quantity
        printing.acquired_at = acquired_at
        printing.notes = request.form.get("notes", "").strip() or None
        db.session.add(printing)
    else:
        flash("Choose whether the card is owned or missing.", "error")
        return redirect(url_for("main.edit_goal_card", slug=slug, goal_card_id=goal_card_id))
    db.session.commit()
    flash(ownership_saved_message(goal_card, version if request.form.get("status") == "owned" else None), "success")
    return redirect(url_for("main.goal_detail", slug=slug))


@bp.route("/goals/<slug>/cards/<int:goal_card_id>/quick-update", methods=["POST"])
def quick_update_goal_card(slug, goal_card_id):
    goal_card = goal_card_for_slug(slug, goal_card_id)
    selected_filter = request.form.get("filter", "all")
    if selected_filter not in GOAL_FILTERS:
        selected_filter = "all"
    page = max(1, request.form.get("page", 1, type=int))
    selected_view = "binder" if request.form.get("view") == "binder" else "cards"

    if request.form.get("status") == "missing":
        for printing in goal_card.printings:
            db.session.delete(printing)
    elif request.form.get("status") == "owned":
        versions = {version.key: version for version in versions_for_goal_card(goal_card)}
        version = versions.get(request.form.get("version"))
        if version is None:
            flash("Choose a valid card version.", "error")
            return redirect(
                url_for(
                    "main.goal_detail",
                    slug=slug,
                    filter=selected_filter,
                    page=page,
                    view=selected_view,
                )
            )

        printing = next(
            (
                printing
                for printing in goal_card.printings
                if printing.scryfall_id.lower() == version.scryfall_id
                and printing.finish.lower() == version.finish
                and printing.language.lower() == version.language
            ),
            None,
        )
        for existing_printing in goal_card.printings:
            if existing_printing is not printing:
                existing_printing.quantity = 0
        if printing is None:
            printing = GoalCardPrinting(goal_card=goal_card)
        printing.scryfall_id = version.scryfall_id
        printing.set_code = version.set_code or goal_card.expected_set_code
        printing.collector_number = version.collector_number
        printing.finish = version.finish
        printing.language = version.language
        if not printing.quantity:
            # A newly owned version follows its inventory line, so later sales and snapshots reach the
            # goal. A sold-out line keeps the link with one copy: the owner says it is owned.
            printing.card = inventory_card_for(version.scryfall_id, version.finish, in_stock_only=False)
            printing.quantity = printing.card.quantity if printing.card and printing.card.quantity > 0 else 1
        db.session.add(printing)
    else:
        flash("Choose whether the card is owned or missing.", "error")
        return redirect(
            url_for(
                "main.goal_detail",
                slug=slug,
                filter=selected_filter,
                page=page,
                view=selected_view,
            )
        )

    db.session.commit()
    flash(ownership_saved_message(goal_card, version if request.form.get("status") == "owned" else None), "success")
    return redirect(
        url_for(
            "main.goal_detail",
            slug=slug,
            filter=selected_filter,
            page=page,
            view=selected_view,
            _anchor=f"card-{goal_card_id}",
        )
    )


def ownership_saved_message(goal_card, version=None):
    """Confirmation that names the card and the saved status, e.g. "Elven Chorus saved as Owned (Foil)."."""
    if version is None:
        return f"{goal_card.name} marked Missing."
    return f"{goal_card.name} saved as Owned ({version.label})."


def goal_card_for_slug(slug, goal_card_id):
    return (
        GoalCard.query.join(CollectionGoal)
        .filter(CollectionGoal.slug == slug, GoalCard.id == goal_card_id)
        .first_or_404()
    )


MISSING_HEADERS_PREFIX = "Missing CSV headers: "


@bp.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        file = request.files.get("csv_file")
        if not file:
            # Shown once as a summary and once at the file field; no toast.
            return render_template("upload.html", upload_error="Choose a CSV file to upload.", upload_missing=True, required_headers=REQUIRED_HEADERS)

        try:
            result = import_cards(file)
            looked_up = f" {result.fallbacks} had no Scryfall ID and were looked up by set and collector number." if result.fallbacks else ""
            flash(
                f"Imported {result.imported} cards. {result.enriched} matched Scryfall card data.{looked_up} "
                f"{result.goal_matches} goal {'entry' if result.goal_matches == 1 else 'entries'} updated.",
                "success",
            )
            for warning in result.warnings[:5]:
                flash(warning, "warning")
            if len(result.warnings) > 5:
                flash(f"{len(result.warnings) - 5} more import warnings are not shown.", "warning")
            return redirect(url_for("main.inventory"))
        except Exception as exc:
            db.session.rollback()
            # Shown at the file field on the page itself, not as a toast. Missing columns are marked in
            # the page's list of required columns instead of being repeated in the message.
            message = str(exc)
            missing_headers = []
            if message.startswith(MISSING_HEADERS_PREFIX):
                missing_headers = [h for h in message[len(MISSING_HEADERS_PREFIX):].split(", ") if h in REQUIRED_HEADERS]
            return render_template("upload.html", upload_error=message, missing_headers=missing_headers, required_headers=REQUIRED_HEADERS)

    return render_template("upload.html", upload_error=None, required_headers=REQUIRED_HEADERS)


@bp.route("/cards/<int:card_id>")
def card_detail(card_id):
    card = Card.query.get_or_404(card_id)
    prices = PriceSnapshot.query.filter_by(card_id=card.id).order_by(PriceSnapshot.checked_at.desc()).all()
    price_index = {}
    rate_info = None
    if current_app.config["MARKET_PRICING_ENABLED"]:
        price_index = load_scryfall_price_index([canonical_inventory_scryfall_id(card.scryfall_id)])
        if price_index:
            rate_info = load_eur_to_gbp_rate()
    view = inventory_card_view(card, price_index, rate_info)
    card_history = card_observation_history(card)
    return render_template(
        "card_detail.html",
        card=card,
        prices=prices,
        source_labels={price.source: price_source_label(price.source) for price in prices},
        view=view,
        movement=card_movement(card, view["price"]["gbp"]) if card.quantity > 0 else None,
        card_history=card_history,
        card_history_rows=history_rows(card_history),
        lots=card_lots(card, view["price"]["gbp"]),
        goal_links=card_goal_links(card),
        rate_info=rate_info,
        guide_metadata=guide_metadata(),
    )


def price_source_label(source):
    """Readable name for an archived price source token, such as "ebay_uk" -> "eBay UK"."""
    key = (source or "").strip().lower()
    if key in PRICE_SOURCE_LABELS:
        return PRICE_SOURCE_LABELS[key]
    words = [word for word in key.replace("-", "_").split("_") if word]
    return " ".join(word.upper() if len(word) <= 2 else word.capitalize() for word in words) or "Unknown source"


def card_goal_links(card):
    """Goal entries whose ownership records link this inventory card, one per entry, by goal then position."""
    links = {}
    for printing in card.goal_printings:
        entry = printing.goal_card
        if entry is None or entry.id in links:
            continue
        links[entry.id] = {"goal": entry.goal, "entry": entry, "quantity": printing.quantity, "owned": entry.is_owned}
    return sorted(links.values(), key=lambda link: (link["goal"].name.casefold(), link["entry"].position))
