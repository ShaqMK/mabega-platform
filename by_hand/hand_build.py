"""Season 10, Episode 0: build Mabega Health's platform by hand, against a clock.

    python hand_build.py             start, or carry on where you stopped
    python hand_build.py --redo      forget the times and start again. First run --clean if you had made anything
    python hand_build.py --clean     show what is left on AWS, and delete it after you type yes

Sign in first:   aws login --profile tandala      (another profile: add --profile NAME)
You do the building, in the AWS console. This script only shows Wekesa's notes, runs the clock, checks the result,
loads October's claims and tests them. It never asks for, prints or saves a password or a key.
Log: mabega_hand_build.txt on your Desktop, with account IDs, bucket names and emails replaced.
"""
import datetime as dt, json, os, pathlib, platform, re, secrets, shutil, subprocess, sys, time, urllib.parse, venv

ROOT = pathlib.Path(__file__).resolve().parent
WORK, REGION, WIN = ROOT / ".work", "eu-north-1", os.name == "nt"
PASTE, STATE = WORK / "paste", WORK / "progress.json"
ARGS = sys.argv[1:]
PROFILE = ARGS[ARGS.index("--profile") + 1] if "--profile" in ARGS[:-1] else "tandala"
FAKE = os.environ.get("CHECK_FAKE_AWS")                    # only for testing this script without AWS
hide, log, S = {str(pathlib.Path.home()): "~"}, None, {}
TABLES = {
    "claims": "claim_id string, member_no string, clinic_code string, visit_date date, visit_type string, medicine_code string, quantity int, amount_ksh bigint",
    "payments": "payment_id string, claim_id string, paid_date date, amount_ksh bigint",
    "clinic_month": "clinic_code string, claims bigint, amount_ksh bigint",
    "finance_report": "claims bigint, amount_ksh bigint"}
RIGHT = {"claims": ["61677", "150120855"], "payments": ["48069", "117187620"], "clinic_month": ["20", "150120855"], "finance_report": ["1", "150120855"]}


# ---------------------------------------------------------------- the log and the saved progress
def clean(s):
    for real, shown in sorted(hide.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(real, shown).replace(real.replace("\\", "/"), shown)
    s = re.sub(r"(?<!\d)\d{12}(?!\d)", "123456789012", s)
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "you@example.com", s)
    s = re.sub(r"(AKIA|ASIA|AROA|AIDA)[A-Z0-9]{12,}", r"\1XXXX", s)
    s = re.sub(r"(mabega-dev-(?:landing|warehouse)-)[0-9a-f]{8}", r"\1xxxxxxxx", s)
    return re.sub(r"\b(o|p|ssoins)-[a-z0-9]{8,32}\b", r"\1-example", s)

def say(s="", only_log=False):
    if not only_log: print(s, flush=True)                  # the screen shows real bucket names, because you need them
    with log.open("a", encoding="utf-8") as f: f.write(clean(str(s)) + "\n")

def save(): STATE.write_text(json.dumps(S, indent=1), encoding="utf-8")

def desktop():
    for d in (os.environ.get("OneDrive"), pathlib.Path.home()):
        if d and (pathlib.Path(d) / "Desktop").is_dir(): return pathlib.Path(d) / "Desktop"
    return ROOT

def mmss(s): return f"{int(s) // 60} min {int(s) % 60:02d} s"

def ask(prompt):
    try: a = input(prompt).strip()
    except EOFError: a = "q"
    say(f"{prompt}{a}", only_log=True); return a


# ---------------------------------------------------------------- AWS, reading only (except the load and the clean-up)
def aws(*args, region=REGION, must=True, raw=False, timeout=600):
    cmd = [shutil.which("aws") or "aws", *args, "--region", region] + ([] if raw else ["--output", "json"]) + ([] if FAKE else ["--profile", PROFILE])
    e = {**os.environ, "AWS_PAGER": "", "PYTHONUTF8": "1"}
    if FAKE: e.update(AWS_ENDPOINT_URL=FAKE, AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=e, timeout=timeout)
    if r.returncode:
        if re.search(r"expired|login|credentials|Session", r.stderr) and not re.search(r"NoSuch|NotFound|AccessDenied", r.stderr):
            raise SignIn(clean(r.stderr.strip()[-200:]))
        if must: raise RuntimeError(clean(f"aws {args[0]} {args[1]}: {r.stderr.strip()[-300:]}"))
        return None
    try: return json.loads(r.stdout) if r.stdout.strip() and not raw else (r.stdout if raw else {})
    except ValueError: return r.stdout

class SignIn(Exception): pass

def signed_in():
    try: who = aws("sts", "get-caller-identity", must=False)
    except SignIn: who = None
    if not who: print(f"\nNot signed in. Run this, then start again. Your progress is saved:\n\n    aws login --profile {PROFILE}\n"); return False
    S["account"] = who["Account"]; hide[who["Account"]] = "123456789012"; hide[who["UserId"]] = "your-user-id"; hide[who["Arn"].split("/")[-1]] = "you"
    return True

def bucket(kind): return f"mabega-dev-{kind}-{S['suffix']}"


# ---------------------------------------------------------------- Wekesa's notes
def steps():
    """What to make, then where to click. Clicks checked against AWS's documentation on 2026-12-29."""
    L, W, P = bucket("landing"), bucket("warehouse"), PASTE
    both = """     Region: Europe (Stockholm), eu-north-1
     Block all public access: on
     Bucket versioning: on
     Tags: project = mabega, env = dev
     A lifecycle rule for the whole bucket, named old-versions-30-days:
       permanently delete old (noncurrent) versions after 30 days"""
    s3 = """   CLICKS, part 1: the bucket
     1. Type S3 in the search bar at the top and open it. Check the Region at the top right says Stockholm
     2. General purpose buckets > Create bucket
     3. Paste the name. Leave Object Ownership and the public access boxes as they are
     4. Bucket Versioning: Enable
     5. Tags: add project with the value mabega, then env with the value dev
     6. Leave encryption as it is. Create bucket
   CLICKS, part 2: the rule
     7. Open the new bucket > Management tab > Create lifecycle rule
     8. Name it. Choose that it applies to all objects, and tick the box that says you understand
     9. Under the actions, tick only: Permanently delete noncurrent versions of objects
    10. Days after objects become noncurrent: 30. Leave the number of newer versions empty. Create rule"""
    role = lambda r: f"""   CLICKS, part 1: the role
     1. Search for IAM and open it > Roles > Create role
     2. Choose AWS account, then This account. Leave external ID and MFA unticked. Next
     3. Tick no policies. Next
     4. Role name: mabega-dev-{r}. Add the two tags at the bottom. Create role
   CLICKS, part 2: its permissions
     5. Open the role from the list > Permissions tab > Add permissions > Create inline policy
     6. Switch to JSON, delete what is there, and paste the whole of {r}.json
     7. Next. Policy name: {r}. Create policy"""
    return [
        ("Landing bucket", f"Make a bucket in S3 for the files as they arrive.\n     Name: {L}\n{both}\n\n{s3}"),
        ("Warehouse bucket", f"Make a second bucket in S3, for the tables. Everything but the name is the same.\n     Name: {W}\n{both}\n\n{s3}"),
        ("Database", "Make a database in Glue. It holds the list of tables, not the data.\n     Name: mabega_dev      (an underscore, not a dash)\n\n   CLICKS\n     1. Search for AWS Glue and open it. Check the Region\n     2. Databases, under Data Catalog > Add database\n     3. Type the name, leave the rest empty, and create it"),
        ("Athena workgroup", f"Make a workgroup in Athena. It decides where results go and how much a query may read.\n     Name: mabega-dev      Engine: Athena SQL      Authentication: IAM\n     Location of query result: s3://{W}/results/\n     Override client-side settings: on\n     Tags: project = mabega, env = dev\n     Data scanned limit: 100 MB\n\n   CLICKS\n     1. Search for Athena and open it > Workgroups, in the left menu > Create workgroup\n     2. Fill in the name, engine, authentication and result location\n        (if it asks who manages the results, choose yourself, the customer)\n     3. Tick Override client-side settings, and add the two tags. Create workgroup\n     4. Now the limit, which is set afterwards: open mabega-dev > Execution controls tab > Edit controls\n     5. Data scanned limit: 100, unit Megabytes (MB). Save"),
        ("Four tables", f"Make four tables, by running four small files in Athena.\n     The files are in  {P}\n     claims.sql   payments.sql   clinic_month.sql   finance_report.sql\n\n   CLICKS\n     1. Athena > Query editor. At the top right, change Workgroup to mabega-dev (accept its settings if asked)\n     2. Open claims.sql in Notepad, copy all of it, paste it in the editor, and Run\n     3. Wait for Completed. Clear the editor and do the same for the other three"),
        ("Loader role", f"Make a role in IAM that the nightly load uses.\n     Name: mabega-dev-loader      Tags: project = mabega, env = dev\n     May be used by: this AWS account. No external ID, no MFA\n     One inline policy named loader, from  {P / 'loader.json'}\n\n{role('loader')}"),
        ("Analyst role", f"Make a role in IAM that can only read the finished tables.\n     Name: mabega-dev-analyst      Tags: project = mabega, env = dev\n     May be used by: this AWS account. No external ID, no MFA\n     One inline policy named analyst, from  {P / 'analyst.json'}\n\n{role('analyst')}"),
        ("Budget", "Make a budget that emails you before the money is gone.\n     Name: mabega-dev      5 US dollars, monthly, recurring, fixed\n     One alert: when the ACTUAL cost passes 80%, by email to you\n\n   CLICKS\n     1. Search for Billing and Cost Management and open it > Budgets > Create budget\n     2. Customize (advanced) > Cost budget > Next\n     3. Type the name. Period: Monthly. Recurring budget. Fixed. Amount: 5. Next\n     4. Add an alert threshold: 80, % of budgeted amount, Actual. Type your email address. Next\n     5. Next again, then Create budget"),
    ]

def make_pastes():
    PASTE.mkdir(parents=True, exist_ok=True)
    for f in [*(ROOT / "sql").glob("*.sql"), *(ROOT / "policies").glob("*.json")]:
        (PASTE / f.name).write_text(filled(f), encoding="utf-8")

def filled(f):
    return f.read_text(encoding="utf-8").replace("LANDING", bucket("landing")).replace("WAREHOUSE", bucket("warehouse")).replace("ACCOUNT", S["account"])


# ---------------------------------------------------------------- the checker: up to 47 small facts, read from AWS
def facts():
    """[(step, what should be true, is it, what was found)]"""
    out = []
    def f(step, what, want, got): out.append((step, what, want == got, got))
    def tags(ts): return {t["Key"]: t["Value"] for t in ts or [] if t["Key"] in ("project", "env")}
    WANT = {"project": "mabega", "env": "dev"}
    here = [b["Name"] for b in aws("s3api", "list-buckets").get("Buckets", [])]
    for step, kind in (("Landing bucket", "landing"), ("Warehouse bucket", "warehouse")):
        b = bucket(kind); f(step, "the bucket exists, with the right name", True, b in here)
        if b not in here: continue
        f(step, "it is in Stockholm", REGION, aws("s3api", "get-bucket-location", "--bucket", b).get("LocationConstraint"))
        f(step, "versioning is on", "Enabled", (aws("s3api", "get-bucket-versioning", "--bucket", b) or {}).get("Status"))
        p = (aws("s3api", "get-public-access-block", "--bucket", b, must=False) or {}).get("PublicAccessBlockConfiguration", {})
        f(step, "public access is blocked, all four switches", 4, sum(v is True for v in p.values()))
        f(step, "tags", WANT, tags((aws("s3api", "get-bucket-tagging", "--bucket", b, must=False) or {}).get("TagSet")))
        rules = (aws("s3api", "get-bucket-lifecycle-configuration", "--bucket", b, must=False) or {}).get("Rules", [])
        ok = [r for r in rules if r.get("Status") == "Enabled" and r.get("NoncurrentVersionExpiration", {}).get("NoncurrentDays") == 30 and not (r.get("Filter") or {}).get("Prefix") and not r.get("Prefix")]
        f(step, "old versions go after 30 days", True, bool(ok))
        f(step, "the rule's name", True, any(r.get("ID") == "old-versions-30-days" for r in rules))
    db = aws("glue", "get-database", "--name", "mabega_dev", must=False); f("Database", "the database exists", True, bool(db))
    wg = (aws("athena", "get-work-group", "--work-group", "mabega-dev", must=False) or {}).get("WorkGroup"); f("Athena workgroup", "the workgroup exists", True, bool(wg))
    if wg:
        c = wg.get("Configuration", {})
        f("Athena workgroup", "results go to the warehouse bucket", f"s3://{bucket('warehouse')}/results", (c.get("ResultConfiguration", {}).get("OutputLocation") or "").rstrip("/"))
        f("Athena workgroup", "its settings can't be overridden", True, c.get("EnforceWorkGroupConfiguration"))
        lim = c.get("BytesScannedCutoffPerQuery"); f("Athena workgroup", "a query stops at 100 MB", True, lim in (100_000_000, 104_857_600))
        f("Athena workgroup", "tags", WANT, tags((aws("athena", "list-tags-for-resource", "--resource-arn", f"arn:aws:athena:{REGION}:{S['account']}:workgroup/mabega-dev", must=False) or {}).get("Tags")))
    for t, cols in TABLES.items():
        x = ((aws("glue", "get-table", "--database-name", "mabega_dev", "--name", t, must=False) if db else None) or {}).get("Table"); f("Four tables", f"{t} exists", True, bool(x))
        if not x: continue
        sd = x["StorageDescriptor"]
        f("Four tables", f"{t}: columns and types", cols, ", ".join(f"{c['Name']} {c['Type']}" for c in sd["Columns"]))
        f("Four tables", f"{t}: its folder", f"s3://{bucket('warehouse')}/{t}", sd["Location"].rstrip("/"))
    for r in ("loader", "analyst"):
        step, name = f"{r.capitalize()} role", f"mabega-dev-{r}"
        x = (aws("iam", "get-role", "--role-name", name, must=False) or {}).get("Role"); f(step, "the role exists", True, bool(x))
        if not x: continue
        doc = x["AssumeRolePolicyDocument"]; doc = json.loads(urllib.parse.unquote(doc)) if isinstance(doc, str) else doc
        st = doc["Statement"]; st = st if isinstance(st, list) else [st]
        f(step, "only this account may use it", [("Allow", "sts:AssumeRole", f"arn:aws:iam::{S['account']}:root", True)],
          [(s["Effect"], s["Action"], s["Principal"].get("AWS"), not s.get("Condition")) for s in st])
        f(step, "tags", WANT, tags(x.get("Tags")))
        names = aws("iam", "list-role-policies", "--role-name", name)["PolicyNames"]; f(step, f"one inline policy, named {r}", [r], names)
        if r in names:
            got = aws("iam", "get-role-policy", "--role-name", name, "--policy-name", r)["PolicyDocument"]; got = json.loads(urllib.parse.unquote(got)) if isinstance(got, str) else got
            f(step, "the policy says exactly what the notes say", True, norm(got) == norm(json.loads(filled(ROOT / "policies" / f"{r}.json"))))
        f(step, "no other policy attached", [], [p["PolicyName"] for p in aws("iam", "list-attached-role-policies", "--role-name", name)["AttachedPolicies"]])
    bu = (aws("budgets", "describe-budget", "--account-id", S["account"], "--budget-name", "mabega-dev", region="us-east-1", must=False) or {}).get("Budget"); f("Budget", "the budget exists", True, bool(bu))
    if bu:
        lim = bu.get("BudgetLimit", {}); f("Budget", "5 US dollars a month", (5.0, "USD", "MONTHLY"), (float(lim.get("Amount", 0)), lim.get("Unit"), bu.get("TimeUnit")))
        ns = (aws("budgets", "describe-notifications-for-budget", "--account-id", S["account"], "--budget-name", "mabega-dev", region="us-east-1", must=False) or {}).get("Notifications", [])
        f("Budget", "one alert, at 80% of the actual cost", [("ACTUAL", 80.0)], [(n["NotificationType"], float(n["Threshold"])) for n in ns])
    return out

def norm(doc):
    l = lambda v: sorted(v) if isinstance(v, list) else [v]
    return sorted(json.dumps([s["Effect"], l(s["Action"]), l(s["Resource"]), s.get("Condition")]) for s in doc["Statement"])


# ---------------------------------------------------------------- the clock
def timed(key, title, text):
    """Shows one step and counts the seconds until you press Enter. Pauses don't count."""
    spent = S["seconds"].get(key, 0)
    say(f"\n{'=' * 78}\n{title}\n\n{text}\n")
    print("   Enter = finished     f = I had to fix or redo something     p = pause     q = stop for today")
    t = time.time()
    while True:
        typed = ask("   > "); a = typed.lower()
        S["seconds"][key] = spent + time.time() - t; save()
        if a == "": say(f"   {title}: {mmss(S['seconds'][key])}"); return
        if a == "q": print("\nSaved. Run the same command to carry on."); raise SystemExit
        if a == "p":
            ask("   paused. Press Enter to go on: "); spent, t = S["seconds"][key], time.time(); continue
        if a.startswith("f"):
            why = typed[1:].strip() or ask("   what was wrong, in a few words? (no passwords, no account numbers) ")
            S["fixes"].append([key, why]); save(); print("   noted. The clock is still running")
        else: print("   Enter, f, p or q")

def read_facts():
    while True:
        try: return facts()
        except SignIn: ask(f"\nYour sign-in has ended. In another window run:  aws login --profile {PROFILE}\nThen press Enter: ")

def check_and_repair():
    n = S.setdefault("checks", 0)
    while True:
        print("\nchecking your work against the notes ..."); fs = read_facts(); bad = [x for x in fs if not x[2]]
        S["checks"] = n = n + 1
        if n == 1: S["first_check"] = {"facts": len(fs), "wrong": [[a, b, clean(str(d))[:200]] for a, b, c, d in bad]}
        S["left_wrong"] = len(bad); save()
        say(f"\nCheck {n}: {len(fs) - len(bad)} of {len(fs)} facts are right")
        for a, b, _, d in bad: say(f"   WRONG  {a}: {b}.   Found: {str(d)[:160]}")
        if not bad: return True
        if n > 1 and ask("\nEnter = repair these     s = leave them and carry on: ").lower() == "s": return False
        timed("repair", f"Repair ({len(bad)} to go)", "Put these right in the console, then press Enter to check again.\nIf one can't be put right, write why with f, press Enter, and choose s after the next check.")


# ---------------------------------------------------------------- load October, test it, ask Athena
def python():
    if os.environ.get("CHECK_PYTHON"): return pathlib.Path(os.environ["CHECK_PYTHON"])
    d = WORK / "venv"; py = d / ("Scripts/python.exe" if WIN else "bin/python")
    if not (d / "ok").exists():
        print("installing dbt and DuckDB in this folder (not counted in the time)"); venv.create(d, with_pip=True)
        r = subprocess.run([str(py), "-m", "pip", "-q", "install", "-r", str(ROOT / "requirements.txt")], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr[-500:])
        (d / "ok").write_text("")
    return py

def load():
    py = python(); out = WORK / "out"; shutil.rmtree(out, ignore_errors=True); out.mkdir()
    t0 = time.time(); times = {}
    def lap(k, t): times[k] = round(time.time() - t, 1); say(f"   {k}: {times[k]} s")
    t = time.time(); aws("s3", "sync", str(ROOT / "data" / "landing"), f"s3://{bucket('landing')}/", "--no-progress", raw=True, timeout=1800); lap("files to the landing bucket", t)
    e = {**os.environ, "MABEGA_DB": (WORK / "m.duckdb").as_posix(), "MABEGA_OUT": out.as_posix(), "MABEGA_LANDING": (ROOT / "data" / "landing").as_posix(), "DBT_SEND_ANONYMOUS_USAGE_STATS": "0", "PYTHONUTF8": "1"}
    (WORK / "m.duckdb").unlink(missing_ok=True); t = time.time()
    r = subprocess.run([str(py), "-c", "from dbt.cli.main import cli; cli()", "--no-use-colors", "build", "--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt"), "--target-path", str(WORK / "target"), "--log-path", str(WORK / "logs")], capture_output=True, text=True, encoding="utf-8", errors="replace", env=e)
    done = next((l for l in r.stdout.splitlines()[::-1] if "Done." in l), "no result line"); say("   " + done[done.find("Done."):]); lap("dbt: 4 tables, 11 tests", t)
    if r.returncode: say(r.stdout[-2500:]); raise RuntimeError("dbt stopped, so nothing was sent to the warehouse")
    t = time.time()
    for k in TABLES: aws("s3", "cp", str(out / f"{k}.parquet"), f"s3://{bucket('warehouse')}/{k}/{k}.parquet", "--no-progress", raw=True)
    lap("tables to the warehouse bucket", t); t = time.time(); right = 0
    for k, want in RIGHT.items():
        q = aws("athena", "start-query-execution", "--work-group", "mabega-dev", "--query-string", f"select count(*), sum(amount_ksh) from mabega_dev.{k}")["QueryExecutionId"]
        for _ in range(90):
            x = aws("athena", "get-query-execution", "--query-execution-id", q)["QueryExecution"]["Status"]
            if x["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
            time.sleep(1)
        rows = aws("athena", "get-query-results", "--query-execution-id", q)["ResultSet"]["Rows"] if x["State"] == "SUCCEEDED" else []
        got = [c.get("VarCharValue") for c in rows[1]["Data"]] if len(rows) > 1 else x.get("StateChangeReason", x["State"])
        right += got == want; say(f"   Athena, {k}: {got} {'RIGHT' if got == want else 'WRONG, should be ' + str(want)}")
    lap("Athena: 4 questions", t); S["load"] = {**times, "all": round(time.time() - t0, 1), "athena_right": right, "dbt": done[done.find("Done."):]}; save()


# ---------------------------------------------------------------- clean up
def ours():
    found = [("bucket", b["Name"]) for b in aws("s3api", "list-buckets").get("Buckets", []) if b["Name"].startswith("mabega-dev-")]
    if any(w["Name"] == "mabega-dev" for w in aws("athena", "list-work-groups").get("WorkGroups", [])): found.append(("workgroup", "mabega-dev"))
    if any(d["Name"] == "mabega_dev" for d in aws("glue", "get-databases").get("DatabaseList", [])): found.append(("database", "mabega_dev"))
    found += [("role", r["RoleName"]) for r in aws("iam", "list-roles").get("Roles", []) if r["RoleName"].startswith("mabega-dev-")]
    if any(b["BudgetName"] == "mabega-dev" for b in (aws("budgets", "describe-budgets", "--account-id", S["account"], region="us-east-1") or {}).get("Budgets") or []): found.append(("budget", "mabega-dev"))
    return found

def delete(kind, n):
    say(f"deleting {kind} {n}")
    if kind == "bucket":
        while True:
            r = aws("s3api", "list-object-versions", "--bucket", n, "--max-items", "500") or {}
            xs = [{"Key": x["Key"], "VersionId": x["VersionId"]} for x in (r.get("Versions") or []) + (r.get("DeleteMarkers") or [])]
            if not xs: break
            f = WORK / "del.json"; f.write_text(json.dumps({"Objects": xs, "Quiet": True})); aws("s3api", "delete-objects", "--bucket", n, "--delete", "file://" + f.as_posix()); f.unlink()
        aws("s3api", "delete-bucket", "--bucket", n)
    if kind == "workgroup": aws("athena", "delete-work-group", "--work-group", n, "--recursive-delete-option")
    if kind == "database": aws("glue", "delete-database", "--name", n)
    if kind == "role":
        for p in aws("iam", "list-role-policies", "--role-name", n)["PolicyNames"]: aws("iam", "delete-role-policy", "--role-name", n, "--policy-name", p)
        for p in aws("iam", "list-attached-role-policies", "--role-name", n)["AttachedPolicies"]: aws("iam", "detach-role-policy", "--role-name", n, "--policy-arn", p["PolicyArn"])
        aws("iam", "delete-role", "--role-name", n)
    if kind == "budget": aws("budgets", "delete-budget", "--account-id", S["account"], "--budget-name", n, region="us-east-1")

def clean_up():
    left = ours()
    if not left: say("Nothing named mabega-dev is on AWS."); return True
    print("\nThese are on your AWS account:"); [print(f"   {k:<10} {n}") for k, n in left]
    if ask("\nDelete all of them, with every file in the buckets? This can't be undone. Type yes: ").lower() != "yes": say("Nothing was deleted. Later:  python hand_build.py --clean"); return False
    t = time.time()
    for k, n in left:
        try: delete(k, n)
        except Exception as x: say(f"   couldn't delete {k}: {clean(str(x))[:300]}")
    left = ours(); say(f"left on AWS: {'nothing' if not left else [k for k, _ in left]}   ({mmss(time.time() - t)})"); return not left


# ---------------------------------------------------------------- start
def report():
    sec = S["seconds"]; say(f"used the AWS console before: {dict(zip('123', ('hardly ever', 'some', 'often'))).get(S.get('console'), 'not asked')}. Every step showed where to click"); build = sum(v for k, v in sec.items() if k != "repair"); rep = sec.get("repair", 0); say("\n== RESULTS")
    for i, (name, _) in enumerate(steps()): say(f"{i + 1}  {name:<22} {mmss(sec.get(str(i), 0))}")
    say(f"   {'building':<22} {mmss(build)}\n   {'repairing':<22} {mmss(rep)}\n   {'by hand, together':<22} {mmss(build + rep)}")
    fc = S.get("first_check", {}); say(f"the first check: {len(fc.get('wrong', []))} of {fc.get('facts')} facts were wrong"); [say(f"   {a}: {b}.   Found: {d}") for a, b, d in fc.get("wrong", [])]
    say(f"fixes you wrote down on the way: {len(S['fixes'])}"); [say(f"   step {int(k) + 1 if k.isdigit() else k}: {w}") for k, w in S["fixes"]]
    say(f"checks needed: {S.get('checks')}, still wrong at the end: {S.get('left_wrong')}")
    if "load" in S: say(f"load and test October: {S['load']}")

def main():
    global log
    if "-h" in ARGS or "--help" in ARGS: print(__doc__); return
    WORK.mkdir(exist_ok=True); log = desktop() / "mabega_hand_build.txt"
    if STATE.exists(): S.update(json.loads(STATE.read_text(encoding="utf-8")))
    with log.open("a", encoding="utf-8") as f: f.write(f"\n---- {dt.datetime.now():%Y-%m-%d %H:%M}  Python {platform.python_version()}  {platform.system()} {platform.release()}\n")
    if not signed_in(): return
    if "--clean" in ARGS: clean_up(); return
    if "--redo" in ARGS:
        if ours(): print("Something is still on AWS. Run  python hand_build.py --clean  first."); return
        S.clear(); STATE.unlink(missing_ok=True); signed_in()
    if "suffix" not in S:
        if ours(): print("Something named mabega-dev is already on AWS. Run  python hand_build.py --clean  first."); return
        S.update(suffix=secrets.token_hex(4), seconds={}, fixes=[], next=0); save()
        print("\nYou will build Mabega Health's platform by hand, from Wekesa's notes, in the AWS console.\nEach step says what to make, then where to click. AWS moves buttons now and then: if a label differs, use your judgement.\nWork at your normal speed, and don't practise first. Mistakes are the point: the checker counts them at the end.\nSign in to the console and choose Europe (Stockholm) before you start.")
        while S.get("console") not in ("1", "2", "3"): S["console"] = ask("\nHow much have you used the AWS console?   1 = hardly ever   2 = some   3 = often\n   > ")[:1]
        save(); python(); ask("\nThe clock starts when you press Enter: ")
    make_pastes(); st = steps()
    while S["next"] < len(st):
        i = S["next"]; timed(str(i), f"Step {i + 1} of {len(st)}: {st[i][0]}", st[i][1]); S["next"] = i + 1; save()
    if "load" not in S and S.get("left_wrong") != 0: check_and_repair()
    if "load" not in S:
        say("\nloading October and testing it")
        try: load()
        except SignIn: print(f"\nYour sign-in has ended. Run  aws login --profile {PROFILE}  and then the same command again. Nothing is lost."); return
        except Exception as x: say(f"   DIDN'T WORK: {clean(str(x))[:600]}")
    report()
    print(f"\nLog: {log.name} on your Desktop. Attach it in the chat.")
    clean_up()

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\nStopped. Run the same command to carry on. The step you were in starts its clock again from the last saved time.")
    except SignIn: print(f"\nYour sign-in has ended. Run  aws login --profile {PROFILE}  and then the same command again. Your progress is saved.")
