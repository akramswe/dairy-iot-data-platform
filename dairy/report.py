import html
import sqlite3
from contextlib import closing
from pathlib import Path


def report(database: Path, output: Path, engine: str = "sqlite") -> None:
    if engine == "duckdb":
        import duckdb
        connection = duckdb.connect(str(database), read_only=True)
        prefix = "analytics."
    else:
        connection = sqlite3.connect(database)
        prefix = ""
    with closing(connection) as con:
        cows, readings, flags = con.execute(f"""select count(distinct cow_id),
            coalesce(sum(reading_count), 0), coalesce(sum(review_flag), 0)
            from {prefix}fct_cow_daily""").fetchone()
        days = con.execute(f"""select event_date, sum(reading_count), sum(flagged_cows),
            sum(low_coverage_cows) from {prefix}fct_farm_daily group by event_date order by event_date""").fetchall()
        farms = con.execute(f"""select farm_id, sum(reading_count), sum(flagged_cows),
            sum(low_coverage_cows) from {prefix}fct_farm_daily group by farm_id order by farm_id""").fetchall()
        flagged = con.execute(f"""select event_date, farm_id, cow_id, reading_count,
            max_temperature_c, high_temp_readings from {prefix}fct_cow_daily where review_flag=1
            order by event_date, farm_id, cow_id limit 100""").fetchall()
    esc = lambda val: html.escape(str(val))
    def table(headers, rows):
        return ("<table><thead><tr>" + "".join(f"<th>{esc(v)}</th>" for v in headers) +
                "</tr></thead><tbody>" + ("".join("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in row) + "</tr>" for row in rows)
                or f'<tr><td colspan="{len(headers)}">No rows</td></tr>') + "</tbody></table>")
    peak = max((row[1] for row in days), default=1) or 1
    bars = "".join(f'<div class="barrow"><span>{esc(day)}</span><div class="track"><div class="bar" style="width:{100*n/peak:.2f}%"></div></div><b>{n:,}</b><span>{flag} flags</span></div>' for day,n,flag,coverage in days)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dairy IoT | Batch report</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f5;color:#18332d;font:15px/1.5 system-ui,sans-serif}}main{{max-width:1000px;margin:auto;padding:32px 20px}}h1{{font-size:32px;margin:6px 0}}h2{{font-size:19px;margin:0 0 16px}}.muted{{color:#526a64}}.tag{{font-size:12px;letter-spacing:1.5px;text-transform:uppercase;color:#386b5a;font-weight:700}}.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:22px 0}}.card,section{{background:white;border:1px solid #dce5df;border-radius:12px;padding:20px}}.value{{font-size:32px;font-weight:700}}section{{margin:16px 0;overflow:auto}}.barrow{{display:grid;grid-template-columns:100px 1fr 65px 72px;gap:10px;align-items:center;margin:8px 0;font-size:13px}}.track{{background:#edf1ee;border-radius:4px;height:13px}}.bar{{height:100%;background:#3a856e;border-radius:4px}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:10px;border-bottom:1px solid #e4e9e5;text-align:left;white-space:nowrap}}th{{color:#526a64;background:#f5f8f6;font-weight:600}}footer{{color:#526a64;font-size:13px}}@media(max-width:600px){{.cards{{grid-template-columns:1fr}}.barrow{{grid-template-columns:86px 1fr 46px 55px;gap:5px}}}}
</style></head><body><main><div class="tag">Portfolio project / synthetic data</div><h1>Dairy sensor batch report</h1><p class="muted">Reading coverage and example review flags from the analytics models. All dates are UTC.</p>
<div class="cards"><div class="card"><div class="muted">Observed cows</div><div class="value">{cows:,}</div></div><div class="card"><div class="muted">Validated readings</div><div class="value">{readings:,}</div></div><div class="card"><div class="muted">Flagged cow-days</div><div class="value">{flags:,}</div></div></div>
<section><h2>Readings by day</h2>{bars or 'No readings'}</section><section><h2>Farm summary</h2>{table(['Farm','Readings','Flagged cow-days','Low-coverage cow-days'],farms)}</section>
<section><h2>Flagged cow-days (first 100)</h2>{table(['Date','Farm','Cow','Readings','Max °C','High-temp readings'],flagged)}<p class="muted">Demo rule: at least 18 readings and at least three readings at or above 39.5 °C. These thresholds are illustrative, not veterinary guidance.</p></section><footer>Generated from the local warehouse. Not connected to real farms or smaXtec devices.</footer></main></body></html>''', encoding="utf-8")
