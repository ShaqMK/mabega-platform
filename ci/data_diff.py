"""A plan for data: builds the models of main and of this branch on the same sample, and says what is different.

    python ci/data_diff.py  FOLDER_WITH_MAIN  FOLDER_WITH_THIS_BRANCH
"""
import os, pathlib, re, subprocess, sys, tempfile
import duckdb

old, new = (pathlib.Path(a).resolve() for a in sys.argv[1:3]); sample = new / "dbt/sample"; tables = ["claims", "payments", "clinic_month", "finance_report"]

def build(root, tests):
    out = pathlib.Path(tempfile.mkdtemp()); d = str(root / "dbt")
    e = {**os.environ, "MABEGA_LANDING": sample.as_posix(), "MABEGA_OUT": out.as_posix(), "MABEGA_DB": str(out / "m.duckdb"), "DBT_SEND_ANONYMOUS_USAGE_STATS": "0"}
    r = subprocess.run(["dbt", "--no-use-colors", "build" if tests else "run", "--project-dir", d, "--profiles-dir", d, "--target-path", str(out / "target"), "--log-path", str(out / "logs")], env=e, capture_output=True, text=True)
    done = next((l[l.find("Done."):] for l in r.stdout.splitlines()[::-1] if "Done." in l), "dbt didn't finish")
    return out, r.returncode, done, [re.sub(r"^\S+\s+(\[ERROR\]: )?", "", l) for l in r.stdout.splitlines() if re.search(r"\[ERROR\]|Got \d+ result|Error:", l)]

def look(out, t):
    f = out / f"{t}.parquet"
    if not f.exists(): return None
    cols = [r[0] for r in duckdb.sql(f"describe select * from '{f.as_posix()}'").fetchall()]
    money = "sum(amount_ksh)" if "amount_ksh" in cols else "null"
    return duckdb.sql(f"select count(*), {money} from '{f.as_posix()}'").fetchone() + (cols,)

b, code, done, why = build(new, True); a = build(old, False)[0]
n = lambda v: "-" if v is None else f"{int(v):,}"
lines = ["### The data, on a sample", "", f"Tests: {done}", ""]
if code: lines += ["> [!CAUTION]", "> **A test failed. This never leaves the pull request.**", "", *[f"- {w}" for w in why], ""]
lines += ["| table | rows | KSh |", "|---|---|---|"]; moved = 0
for t in tables:
    x, y = look(a, t), look(b, t)
    if y is None: lines.append(f"| {t} | not built | |"); continue
    x = x or (None, None, [])
    show = lambda i: n(y[i]) if x[i] == y[i] else f"**{n(x[i])} → {n(y[i])}**"
    moved += x[:2] != y[:2]; lines.append(f"| {t} | {show(0)} | {show(1)} |")
    if x[2] and x[2] != y[2]: lines.append(f"| {t}, columns | {', '.join(sorted(set(x[2]) ^ set(y[2]))) or 'a new order'} | |")
if moved and not code: lines += ["", f"> [!WARNING]", f"> **All tests passed, but the numbers moved in {moved} table{'s' if moved > 1 else ''}. Did you mean that?**"]
elif not code: lines += ["", "The numbers didn't move."]
text = "\n".join(lines) + "\n"; print(text); pathlib.Path("out").mkdir(exist_ok=True); pathlib.Path("out/data.md").write_text(text, encoding="utf-8"); sys.exit(bool(code))
