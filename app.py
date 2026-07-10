"""
Minimal visual test harness for the recurrence engine.

Run: .venv/bin/python app.py
Then open http://127.0.0.1:5000
"""

from datetime import date

from flask import Flask, jsonify, render_template, request

from recurrence import (
    AfterCount,
    Daily,
    EndDate,
    Monthly,
    Never,
    OneOff,
    Rule,
    Weekly,
    get_occurrences,
)

app = Flask(__name__)


def _parse_date(s: str) -> date:
    y, m, d = (int(x) for x in s.split("-"))
    return date(y, m, d)


def _build_rule(payload: dict) -> Rule:
    start_date = _parse_date(payload["start_date"])

    pattern_type = payload["pattern_type"]
    if pattern_type == "one_off":
        pattern = OneOff()
    elif pattern_type == "daily":
        pattern = Daily(int(payload["interval_days"]))
    elif pattern_type == "weekly":
        weekdays = [int(w) for w in payload["weekdays"]]
        pattern = Weekly(weekdays, int(payload["interval_weeks"]))
    elif pattern_type == "monthly":
        pattern = Monthly(int(payload["day_of_month"]))
    else:
        raise ValueError(f"Unknown pattern_type: {pattern_type!r}")

    end_type = payload["end_type"]
    if end_type == "never":
        end = Never()
    elif end_type == "end_date":
        end = EndDate(_parse_date(payload["end_date"]))
    elif end_type == "after_count":
        end = AfterCount(int(payload["after_count"]))
    else:
        raise ValueError(f"Unknown end_type: {end_type!r}")

    return Rule(start_date, pattern, end)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/occurrences", methods=["POST"])
def api_occurrences():
    payload = request.get_json(force=True)
    try:
        rule = _build_rule(payload)
        window_start = _parse_date(payload["window_start"])
        window_end = _parse_date(payload["window_end"])
        occurrences = get_occurrences(rule, window_start, window_end)
        return jsonify({"ok": True, "occurrences": [d.isoformat() for d in occurrences]})
    except Exception as exc:  # noqa: BLE001 — surfacing any engine error to the UI is the point
        return jsonify({"ok": False, "error": str(exc)}), 400


if __name__ == "__main__":
    app.run(debug=True)
