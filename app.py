import io

import pandas as pd
import plotly.express as px
from flask import Flask, jsonify, render_template, request, send_file

from config import SECRET_KEY, SQLALCHEMY_DATABASE_URI, SQLALCHEMY_TRACK_MODIFICATIONS
from db_utils import get_all_records, query_aggregates
from models import Record, db
from analysis import records_to_dataframe, timeseries_aggregate


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = SQLALCHEMY_DATABASE_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = SQLALCHEMY_TRACK_MODIFICATIONS
app.config["SECRET_KEY"] = SECRET_KEY

db.init_app(app)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/charts")
def charts_page():
    return render_template("charts.html")


@app.route("/api/records")
def api_records():
    records = get_all_records()
    return jsonify([r.to_dict() for r in records])


@app.route("/api/aggregate")
def api_aggregate():
    group_by = request.args.get("group_by", "category")
    agg = query_aggregates(group_by)
    return jsonify(agg)


@app.route("/api/timeseries")
def api_timeseries():
    records = get_all_records()
    df = records_to_dataframe(records)

    freq = request.args.get("freq", "D")
    ts = timeseries_aggregate(df, freq)

    return jsonify(ts.to_dict(orient="records"))


@app.route("/upload", methods=["POST"])
def upload_csv():
    # Accept CSV file, parse with pandas, insert into DB
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "no file uploaded"}), 400

    df = pd.read_csv(f)

    # Expect columns: category, subcategory (optional), value, recorded_at
    if "recorded_at" not in df.columns:
        return jsonify({"error": "missing required column: recorded_at"}), 400
    if "category" not in df.columns:
        return jsonify({"error": "missing required column: category"}), 400
    if "value" not in df.columns:
        return jsonify({"error": "missing required column: value"}), 400

    df["recorded_at"] = pd.to_datetime(df["recorded_at"], errors="coerce")
    df = df.dropna(subset=["recorded_at", "category", "value"])

    inserted = 0
    for _, row in df.iterrows():
        rec = Record(
            category=row["category"],
            subcategory=row["subcategory"] if "subcategory" in df.columns else None,
            value=float(row["value"]),
            recorded_at=row["recorded_at"].to_pydatetime(),
        )
        db.session.add(rec)
        inserted += 1

    db.session.commit()
    return jsonify({"status": "ok", "rows": inserted})


@app.route("/export/excel")
def export_excel():
    # Export aggregated report to excel in-memory and send as download
    records = get_all_records()
    df = records_to_dataframe(records)

    pivot = df.pivot_table(
        index="recorded_at",
        columns="category",
        values="value",
        aggfunc="sum",
        fill_value=0,
    )

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pivot.to_excel(writer, sheet_name="Pivot")

    output.seek(0)
    return send_file(
        output,
        download_name="report.xlsx",
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/api/plotly_timeseries")
def api_plotly_timeseries():
    records = get_all_records()
    df = records_to_dataframe(records)

    freq = request.args.get("freq", "D")
    ts = timeseries_aggregate(df, freq)

    fig = px.line(ts, x="recorded_at", y="value", title="Timeseries")
    return fig.to_json()


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)


