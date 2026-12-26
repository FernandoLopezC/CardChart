import os
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, render_template, request
from sqlalchemy import inspect

from .models import db
from .routes import bp

MINUS_SIGN = "−"
UNAVAILABLE = "Unavailable"


def _decimal_or_none(value):
    """Read a presentation amount; anything unreadable stays unavailable, never zero."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        number = value
    else:
        text = str(value).strip().replace(",", "").replace(MINUS_SIGN, "-")
        if not text:
            return None
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError):
            return None
    return number if number.is_finite() else None


def money_filter(value, symbol="£", unavailable=UNAVAILABLE):
    """"1234.5" -> "£1,234.50"; negatives use a true minus sign: "−£2.10"."""
    number = _decimal_or_none(value)
    if number is None:
        return unavailable
    number = number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = MINUS_SIGN if number < 0 else ""
    return f"{sign}{symbol}{abs(number):,.2f}"


def signed_money_filter(value, symbol="£", unavailable=UNAVAILABLE):
    """"9.35" -> "+£9.35", "-2.1" -> "−£2.10", zero -> "£0.00"."""
    number = _decimal_or_none(value)
    if number is None:
        return unavailable
    number = number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "+" if number > 0 else MINUS_SIGN if number < 0 else ""
    return f"{sign}{symbol}{abs(number):,.2f}"


def signed_percent_filter(value, places=1, unavailable=UNAVAILABLE):
    """"24.19" -> "+24.2%", "-3.5" -> "−3.5%", zero -> "0.0%"."""
    number = _decimal_or_none(value)
    if number is None:
        return unavailable
    number = number.quantize(Decimal(1).scaleb(-int(places)), rounding=ROUND_HALF_UP)
    sign = "+" if number > 0 else MINUS_SIGN if number < 0 else ""
    return f"{sign}{abs(number):,.{int(places)}f}%"


def _datetime_or_none(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def shortdate_filter(value, unavailable=UNAVAILABLE):
    """ISO string, date or datetime -> "8 Nov 2026". Unparseable text is returned as given."""
    moment = _datetime_or_none(value)
    if moment is None:
        return value if isinstance(value, str) and value.strip() else unavailable
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return f"{moment.day} {moment:%b %Y}"


def shortdatetime_filter(value, unavailable=UNAVAILABLE):
    """-> "8 Nov 2026, 07:30 UTC". Stored naive timestamps are UTC throughout the app."""
    moment = _datetime_or_none(value)
    if moment is None:
        return value if isinstance(value, str) and value.strip() else unavailable
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return f"{moment.day} {moment:%b %Y, %H:%M} UTC"


def trend_filter(value):
    """Direction of a signed amount for styling: "up", "down", "flat" or None when unavailable."""
    number = _decimal_or_none(value)
    if number is None:
        return None
    return "up" if number > 0 else "down" if number < 0 else "flat"


def register_template_filters(app):
    app.add_template_filter(money_filter, "money")
    app.add_template_filter(signed_money_filter, "signed_money")
    app.add_template_filter(signed_percent_filter, "signed_percent")
    app.add_template_filter(shortdate_filter, "shortdate")
    app.add_template_filter(shortdatetime_filter, "shortdatetime")
    app.add_template_filter(trend_filter, "trend")


def create_app(config=None):
    app = Flask(__name__)
    instance_path = Path(app.instance_path)
    instance_path.mkdir(parents=True, exist_ok=True)

    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{instance_path / 'cardchart.sqlite'}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MARKET_PRICING_ENABLED"] = True

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or uuid.uuid4().hex
    if config:
        app.config.update(config)

    db.init_app(app)
    register_template_filters(app)
    app.register_blueprint(bp)

    from .reconciliation_routes import bp as reconciliation_bp

    app.register_blueprint(reconciliation_bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    def error_page(error):
        """Show a refused or unknown request inside the site layout, with a way back."""
        expired = error.code == 400
        # Only a same-site path is offered as the way back.
        try:
            back = urlsplit(request.referrer or "")
        except ValueError:
            back = urlsplit("")
        plain = back.path.startswith("/") and not back.path.startswith("//") and "\\" not in back.path
        back_url = back.path + ("?" + back.query if back.query else "") if expired and back.netloc == request.host and plain else None
        return render_template(
            "error.html", title="This form expired" if expired and "expired" in (error.description or "") else "Request not accepted" if expired else "Page not found",
            message=(error.description or "").removeprefix("This form expired. ") if expired else "This address does not match a CardChart page.", back_url=back_url,
        ), error.code

    from .goal_cli import register_goal_commands

    register_goal_commands(app)

    with app.app_context():
        ensure_database()

    @app.cli.command("init-db")
    def init_db_command():
        ensure_database()
        print("Database is ready.")

    return app


def ensure_database():
    """Create absent tables non-destructively and synchronize curated goals."""
    existing_tables = set(inspect(db.engine).get_table_names())
    missing_tables = set(db.metadata.tables) - existing_tables
    if missing_tables:
        db.create_all()

    from .goal_definitions import synchronize_goals

    synchronize_goals()
    return missing_tables
