"""Sends finished, tested tables to the warehouse, then asks Athena if it sees the same numbers.   publish.py ENV FOLDER"""
import json, os, pathlib, subprocess, sys, time
import duckdb

env, out, bucket = sys.argv[1], pathlib.Path(sys.argv[2]), f"mabega-{sys.argv[1]}-warehouse-{os.environ['SUFFIX']}"
tables = ["claims", "payments", "clinic_month", "finance_report"]

def aws(*a):
    r = subprocess.run(["aws", *a], capture_output=True, text=True)
    if r.returncode: sys.exit(f"aws {a[0]} {a[1]}: {r.stderr.strip()[-400:]}")
    return json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}

def ask(t):
    """(rows, KSh) as Athena sees them, or the reason why it can't"""
    q = aws("athena", "start-query-execution", "--work-group", f"mabega-{env}", "--query-string", f"select count(*), sum(amount_ksh) from mabega_{env}.{t}", "--output", "json")["QueryExecutionId"]
    for _ in range(90):
        s = aws("athena", "get-query-execution", "--query-execution-id", q, "--output", "json")["QueryExecution"]["Status"]
        if s["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
        time.sleep(1)
    if s["State"] != "SUCCEEDED": return None, s.get("StateChangeReason", s["State"])[:120]
    d = aws("athena", "get-query-results", "--query-execution-id", q, "--output", "json")["ResultSet"]["Rows"][1]["Data"]
    return tuple(int(x["VarCharValue"]) if "VarCharValue" in x else 0 for x in d)

n = lambda v: f"{v:,}" if isinstance(v, int) else str(v)
lines, wrong = [f"### Data in {'production' if env == 'prod' else 'dev'}", "", "| table | rows | KSh |", "|---|---|---|"], 0
before = {t: ask(t) for t in tables}
for t in tables: aws("s3", "cp", str(out / f"{t}.parquet"), f"s3://{bucket}/{t}/{t}.parquet", "--only-show-errors")
for t in tables:
    want = tuple(int(x) for x in duckdb.sql(f"select count(*), sum(amount_ksh) from '{(out / t).as_posix()}.parquet'").fetchone()); got = ask(t); wrong += got != want
    lines.append(f"| {t} | " + " | ".join(n(b) if a == b else f"**{n(a)} → {n(b)}**" for a, b in zip(before[t], got)) + (" |" if got == want else f" | WRONG, should be {want}"))
text = "\n".join(lines) + f"\n\nAthena agrees with dbt on {len(tables) - wrong} of {len(tables)} tables.\n"; print(text)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(text)
sys.exit(bool(wrong))
