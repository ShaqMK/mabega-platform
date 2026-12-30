"""Season 10, Episodes 7, 8 and 9: data pipelines, drift and going back, and the timed rebuild. Real GitHub, real AWS.

    python measure/final_run.py             start, or carry on where you stopped
    python measure/final_run.py --clean     delete everything it made on AWS (your GitHub repo stays)

First:   aws login --profile tandala      gh auth login      and the public mabega-platform repo from Episodes 5 and 6
Log: mabega_final.txt on your Desktop. Your GitHub name, account IDs, bucket names and emails are replaced in it.
"""
import datetime as dt, json, os, pathlib, platform, re, secrets, shutil, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "by_hand"))
import lib, batch1, github_run as g
from lib import *
from github_run import gh, ghj, git, run, ids, new_run, finish, jobs_line, run_log, bits, keep_result, open_pr, full, save, S

g.SAVE, g.REPO = WORK / "final.json", WORK / "repo_final"; REPO = g.REPO; LANDING = ROOT / "data" / "landing"
MODEL, REPORT, CATALOGUE = "dbt/models/claims.sql", "dbt/models/clinic_month.sql", "infra/modules/catalogue/main.tf"
COLOUR = re.compile(r"\x1b\[[0-9;]*m")
b = lambda e, k: f"mabega-{e}-{k}-{S['suffix']}"

def ask(e, sql):
    """Asks Athena, as you. Returns (worked, answer or reason)"""
    if FAKE: return True, ["1", "150120855"]
    q = aws("athena", "start-query-execution", "--work-group", f"mabega-{e}", "--query-string", sql.replace("DB", f"mabega_{e}"))[1]["QueryExecutionId"]
    for _ in range(90):
        x = aws("athena", "get-query-execution", "--query-execution-id", q)[1]["QueryExecution"]["Status"]
        if x["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
        time.sleep(1)
    if x["State"] != "SUCCEEDED": return False, x.get("StateChangeReason", x["State"])[:300]
    return True, [c.get("VarCharValue") for c in aws("athena", "get-query-results", "--query-execution-id", q)[1]["ResultSet"]["Rows"][1]["Data"]]

def report(e): return ask(e, "select claims, amount_ksh from DB.finance_report")
def total(e): return ask(e, "select sum(amount_ksh) from DB.finance_report")

def rewrite(path, old, new):
    p = REPO / path; s = p.read_text(encoding="utf-8")
    if old not in s: raise RuntimeError(f"can't find the text to change in {path}")
    p.write_text(s.replace(old, new), encoding="utf-8", newline="\n")

def fresh(name): git("checkout", "-f", "main"); git("pull", "--ff-only"); git("checkout", "-B", name)

def propose(name, title, body, must=True):
    """Pushes the branch, opens its pull request, and waits for the checks. Returns (number, result, log)"""
    before = ids("pull_request.yml"); git("add", "-A"); git("commit", "-m", title); git("push", "-u", "origin", name, "--force"); n = open_pr(name, title, body)
    rid = new_run("pull_request.yml", before, "the checks"); f = finish(rid); l = COLOUR.sub("", run_log(rid))
    if must and f["result"] != "success": say(jobs_line(f)); say(g.why(rid)); raise RuntimeError("the checks didn't pass")
    return n, f, l

def merge(n, title, workflow=None):
    """Merges with GitHub's private email address. Waits for the deploy that follows, if there is one"""
    before = ids(workflow) if workflow else []; t = time.time()
    state = ghj("pr", "view", n, "--repo", full(), "--json", "state")["state"]
    if state == "MERGED" and workflow: gh("workflow", "run", workflow, "--repo", full(), "--ref", "main")
    elif state != "MERGED": gh("pr", "merge", n, "--repo", full(), "--squash", "--delete-branch", "--subject", f"{title} (#{n})" + ("" if workflow else " [skip ci]"), "--author-email", f"{S['user_id']}+{S['owner']}@users.noreply.github.com")
    if not workflow: return None, None
    rid = new_run(workflow, before, workflow); f = finish(rid, approve=True); l = COLOUR.sub("", run_log(rid)); f["all"] = time.time() - t
    if f["result"] != "success": say(jobs_line(f)); say(g.why(rid)); raise RuntimeError(f"{workflow} didn't finish")
    return f, l

def start(workflow, *inputs, approve=True):
    before = ids(workflow); t = time.time(); gh("workflow", "run", workflow, "--repo", full(), "--ref", "main", *inputs); rid = new_run(workflow, before, workflow); f = finish(rid, approve=approve); l = COLOUR.sub("", run_log(rid)); f["all"] = time.time() - t
    if f["result"] != "success": say(jobs_line(f)); say(g.why(rid)); raise RuntimeError(f"{workflow} didn't finish")
    return f, l

def topic(n, name): return "\n" + "\n".join(c["body"] for c in ghj("pr", "view", n, "--repo", full(), "--json", "comments")["comments"] if f"mabega:{name}" in c["body"]).replace(f"<!-- mabega:{name} -->", "").strip()
def numbers(l): return bits(l, r"\| (claims|payments|clinic_month|finance_report) \||Athena agrees|Done\. PASS")
def once(key, fn):
    """A pull request is only made once, also after a stop"""
    if key not in S: S[key] = fn(); save()
    return S[key]
def timing(f): return f"{jobs_line(f)}. It waited {f['waited']} s for you. {f['all']:.0f} s in all"


# ---------------------------------------------------------------- getting ready
def s_ready():
    """Your repo, AWS's side of the door, and the settings"""
    r = ghj("api", f"repos/{full()}"); S["prefix"] = f"repo:{r['owner']['login']}@{r['owner']['id']}/{r['name']}@{r['id']}"; save(); g.s_aws()
    acc = aws("sts", "get-caller-identity")[1]["Account"]
    for k, v in (("AWS_ACCOUNT_ID", acc), ("STATE_SUFFIX", S["suffix"]), ("BUDGET_EMAIL", "wekesa@example.com")): gh("secret", "set", k, "--repo", full(), stdin=v)
    if not (REPO / ".git").exists():
        run("git", "clone", f"https://github.com/{full()}.git", str(REPO))
        git("config", "user.name", S["owner"]); git("config", "user.email", f"{S['user_id']}+{S['owner']}@users.noreply.github.com"); git("config", "core.autocrlf", "false")
        git("config", "credential.https://github.com.helper", ""); git("config", "--add", "credential.https://github.com.helper", "!gh auth git-credential")

def s_bring():
    """The new files go to your repo, in a pull request"""
    def make():
        fresh("pipelines-for-data")
        for p in ROOT.rglob("*"):
            rel = p.relative_to(ROOT); parts = set(rel.parts)
            if p.is_dir() or parts & {".work", ".git", "__pycache__", "target", "logs", "out", ".venv", ".terraform", "landing"} or p.name == ".env" or p.suffix in (".tfstate", ".tfplan", ".pyc"): continue
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy(p, REPO / rel)
        git("add", "-A"); names = git("ls-files")[1].splitlines(); text = "\n".join((REPO / n).read_text(encoding="utf-8", errors="replace") for n in names)
        found = [k for k in hide if len(k) > 5 and k != str(pathlib.Path.home()) and k in text and k not in (S["owner"], "123456789012")] + re.findall(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", text)
        if found or S["suffix"] in text or any(re.search(r"tfstate|tfplan|\.env$|landing/", n) for n in names): raise RuntimeError("something private is in the files, so nothing was sent")
        n, f, l = propose("pipelines-for-data", "Pipelines for data", "Checks for models, contracts, DAGs and the image. A data deploy, and a daily look for drift."); keep_result("Ep7: the pull request that brings the pipelines", jobs_line(f)); return n
    n = once("pr_bring", make); merge(n, "Pipelines for data"); keep_result("Ep7: the pipelines are on main", "merged")
    rules = next((r for r in ghj("api", f"repos/{full()}/rulesets") if r["name"] == "main"), None)
    if rules:
        body = {"name": "main", "target": "branch", "enforcement": "active", "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}, "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
                {"type": "pull_request", "parameters": {"required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False, "require_code_owner_review": False, "require_last_push_approval": False, "required_review_thread_resolution": False}},
                {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": True, "required_status_checks": [{"context": c} for c in ("checks", "opentofu", "plan", "data", "contract", "dag", "image")]}}]}
        gh("api", "-X", "PUT", f"repos/{full()}/rulesets/{rules['id']}", "--input", "-", stdin=json.dumps(body))

def s_deploy():
    """Dev and production are built again (approval 1 of 7)"""
    if FAKE: aws("s3api", "create-bucket", "--bucket", b("prod", "landing"), "--create-bucket-configuration", f"LocationConstraint={REGION}", ok=None)
    f, l = start("deploy.yml"); keep_result("Ep7: the platform, from nothing", timing(f)); keep_result("Ep7: that deploy said", bits(l, r"Apply complete"))

def upload(e):
    t = time.time()
    if not FAKE: aws("s3", "sync", str(LANDING), f"s3://{b(e, 'landing')}", "--no-progress", "--only-show-errors", timeout=1800)
    return time.time() - t

def s_landing():
    """October arrives: 713 files, in dev and in production"""
    keep_result("October's files", f"dev {upload('dev'):.0f} s, production {upload('prod'):.0f} s")


# ---------------------------------------------------------------- Episode 7
def s_four():
    """One pull request with four mistakes, and then without them"""
    n = "four-small-changes"; T = "Four small changes"; B = "Late claims, a clearer contract, one more retry, and a label on the image."
    def broken():
        fresh(n); p = REPO / MODEL; p.write_text(p.read_text(encoding="utf-8").rstrip("\n") + "\nunion all\n" + p.read_text(encoding="utf-8").rstrip("\n") + " where visit_date = '2026-10-31'\n", encoding="utf-8", newline="\n")
        rewrite("contracts/claims.yaml", "name: amount_ksh", "name: amount"); rewrite("dags/claims_nightly.py", "    fetch() >> build_and_test() >> publish()", "    a = fetch()\n    a >> build_and_test() >> publish() >> a"); rewrite("Dockerfile", "COPY dbt/requirements.txt .", "COPY dbt/requirement.txt .")
        num, f, l = propose(n, T, B, must=False); keep_result("Ep7: four mistakes in one pull request", jobs_line(f)); keep_result("Ep7: what each check said", bits(l, r"in test unique|Got \d+ result|Removed │ schema.claims.properties.amount_ksh |CycleException: Cycle|requirement\.txt.*not found|failed to calculate checksum")[:14]); keep_result("Ep7: the data comment, with the mistake", topic(num, "data")); return num
    num = once("pr_four", broken)
    def fixed():
        git("checkout", "-f", n); git("checkout", "origin/main", "--", MODEL, "contracts/claims.yaml", "dags/claims_nightly.py", "Dockerfile")
        rewrite("dbt/models/schema.yml", "      - {name: payment_id, data_tests: [not_null, unique]}", "      - {name: payment_id, data_tests: [not_null, unique]}\n      - {name: amount_ksh, data_tests: [not_null]}")
        rewrite("contracts/claims.yaml", "name: Daily claims from clinics", "name: Daily claims from clinics\ndescription: {purpose: What each clinic sends every day}"); rewrite("dags/claims_nightly.py", '"retries": 2', '"retries": 3'); rewrite("Dockerfile", "WORKDIR /app", 'LABEL org.opencontainers.image.description="The nightly job"\nWORKDIR /app')
        _, f, l = propose(n, "Repair all four", B); keep_result("Ep7: the same pull request, repaired", jobs_line(f)); keep_result("Ep7: what the repaired checks said", bits(l, r"tasks, loads fine|No changes\.|Done\. PASS")); keep_result("Ep7: the data comment, repaired", topic(num, "data")); return True
    once("four_fixed", fixed); f, l = merge(num, T, "data.yml"); keep_result("Ep7: merged, built once, sent to dev and production (approval 2 of 7)", timing(f)); keep_result("Ep7: the first load said", numbers(l))
    keep_result("Ep7: Kilonzo's report in production", report("prod"))

def s_dental():
    """A change that passes every test, and moves the total"""
    def make():
        fresh("report-without-dental"); rewrite(REPORT, "from {{ ref('claims') }} group", "from {{ ref('claims') }} where visit_type <> 'dental' group")
        n, f, l = propose("report-without-dental", "A tidier clinic table", "Small clean-up."); keep_result("Ep7: every test passes, but the total moves", jobs_line(f)); keep_result("Ep7: the comment that shows it", topic(n, "data")); return n
    once("pr_dental", make)


# ---------------------------------------------------------------- Episode 8
def s_wrong():
    """Somebody merges it without reading, and it reaches production (approval 3 of 7)"""
    print("\n   This one is wrong on purpose. Approve it anyway: the next step repairs it.")
    f, l = merge(S["pr_dental"], "A tidier clinic table", "data.yml"); keep_result("Ep8: the wrong report reaches production", timing(f)); keep_result("Ep8: that load said", numbers(l)); keep_result("Ep8: Kilonzo's report now", report("prod"))

def s_data_back():
    """Going back with data: first the old file, then the code (approval 4 of 7)"""
    if "old_file" not in S and not FAKE:
        t = time.time(); w = b("prod", "warehouse")
        for k in ("clinic_month", "finance_report"):
            vs = [x for x in aws("s3api", "list-object-versions", "--bucket", w, "--prefix", f"{k}/{k}.parquet")[1]["Versions"] if not x["IsLatest"]]
            aws("s3api", "copy-object", "--bucket", w, "--key", f"{k}/{k}.parquet", "--copy-source", f"{w}/{k}/{k}.parquet?versionId={vs[0]['VersionId']}")
        s = time.time() - t; keep_result("Ep8: yesterday's file brought back, by hand", f"{s:.0f} s. The report says {report('prod')}"); S["old_file"] = True; save()
    def make():
        fresh("undo-the-clinic-table"); c = git("log", "--format=%H", "--grep", "A tidier clinic table", "-1")[1]; git("revert", "--no-edit", c)
        n, f, l = propose_commit("undo-the-clinic-table", "Undo: A tidier clinic table"); keep_result("Ep8: the pull request that goes back", jobs_line(f)); keep_result("Ep8: its data comment", topic(n, "data")); return n
    n = once("pr_undo_data", make); f, l = merge(n, "Undo - A tidier clinic table", "data.yml"); keep_result("Ep8: the code goes back, and the data is built again", timing(f)); keep_result("Ep8: that load said, too", numbers(l)); keep_result("Ep8: Kilonzo's report, repaired", report("prod"))

def propose_commit(name, title):
    """Like propose, but the commit is already there (a revert)"""
    before = ids("pull_request.yml"); git("push", "-u", "origin", name, "--force"); n = open_pr(name, title, "Going back to the version before."); rid = new_run("pull_request.yml", before, "the checks"); f = finish(rid); l = COLOUR.sub("", run_log(rid))
    if f["result"] != "success": say(jobs_line(f)); say(g.why(rid)); raise RuntimeError("the checks didn't pass")
    return n, f, l

def s_type():
    """A table change that every check allows, and that breaks the report (approval 5 of 7)"""
    print("\n   This one is wrong on purpose, too. Approve it: the next step goes back.")
    def make():
        fresh("amounts-as-text"); rewrite(CATALOGUE, 'finance_report = [["claims", "bigint"], ["amount_ksh", "bigint"]]', 'finance_report = [["claims", "bigint"], ["amount_ksh", "string"]]')
        n, f, l = propose("amounts-as-text", "Amounts as text in the report", "So that we can add KSh in front."); keep_result("Ep8: a table change", jobs_line(f)); keep_result("Ep8: its plan", topic(n, "plan")); return n
    n = once("pr_type", make); f, l = merge(n, "Amounts as text in the report", "deploy.yml"); keep_result("Ep8: it reaches production", timing(f)); keep_result("Ep8: the report in dev", total("dev")); keep_result("Ep8: the report in production", total("prod")); S["broke"] = time.time(); save()

def s_type_back():
    """Going back with infrastructure (approval 6 of 7)"""
    def make():
        S["t_back"] = time.time(); fresh("undo-amounts-as-text"); c = git("log", "--format=%H", "--grep", "Amounts as text in the report", "-1")[1]; git("revert", "--no-edit", c)
        n, f, l = propose_commit("undo-amounts-as-text", "Undo: Amounts as text in the report"); keep_result("Ep8: the pull request that undoes it", jobs_line(f)); return n
    n = once("pr_undo_type", make); f, l = merge(n, "Undo - Amounts as text in the report", "deploy.yml"); r = total("prod"); keep_result("Ep8: undone in production", timing(f)); keep_result("Ep8: the report works again", f"{r}. {time.time() - S['t_back']:.0f} s from starting the undo to the right answer, with {f['waited']} s of waiting for you")

def s_drift():
    """Friday evening: Cherono changes production by hand (approval 7 of 7)"""
    if "drifted" not in S:
        f, l = start("drift.yml", approve=False); keep_result("Ep8: a look for drift, before", bits(l, r"^.*(No drift|Drift found|Drift, still)")[-1:])
        aws("s3api", "put-bucket-versioning", "--bucket", b("prod", "landing"), "--versioning-configuration", "Status=Suspended"); aws("s3api", "create-bucket", "--bucket", f"mabega-by-hand-{S['suffix']}", "--create-bucket-configuration", f"LocationConstraint={REGION}"); S["drifted"] = True; save()
    f, l = start("drift.yml", approve=False); keep_result("Ep8: the daily look", timing(f)); i = ghj("issue", "list", "--repo", full(), "--state", "open", "--json", "number,title,body"); keep_result("Ep8: the issue it opened", [x["title"] for x in i]); body = i[0]["body"] if i else ""; keep_result("Ep8: what the issue says", "\n" + body); keep_result("Ep8: does it mention the bucket made by hand?", "by-hand" in body)
    f, l = start("deploy.yml"); keep_result("Ep8: one deploy puts it back", timing(f)); keep_result("Ep8: that deploy said", bits(l, r"to add, \d+ to change|Apply complete")); r = aws("s3api", "get-bucket-versioning", "--bucket", b("prod", "landing"))[1]; keep_result("Ep8: old versions in production", r.get("Status") if isinstance(r, dict) else r)
    f, l = start("drift.yml", approve=False); keep_result("Ep8: the next look", bits(l, r"^.*(No drift|Drift found|Drift, still)")[-1:]); keep_result("Ep8: open issues afterwards", len(ghj("issue", "list", "--repo", full(), "--state", "open", "--json", "number")))


# ---------------------------------------------------------------- Episode 9
def s_gone():
    """Dev is destroyed, with everything in it"""
    I = WORK / "final_infra"; shutil.rmtree(I, ignore_errors=True); shutil.copytree(ROOT / "infra", I, ignore=shutil.ignore_patterns(".terraform", ".terraform.lock.hcl")); D = I / "environments/dev"; acc = aws("sts", "get-caller-identity")[1]["Account"]
    if FAKE: keep_result("Ep9: dev destroyed", "skipped"); return
    init(D, f"-backend-config=bucket=mabega-state-{S['suffix']}", show=False); _, o, s = tf(D, "destroy", "-auto-approve", "-var", f"suffix={S['suffix']}", "-var", "email=wekesa@example.com", "-var", f"boundary=arn:aws:iam::{acc}:policy/mabega-dev-boundary", show=False)
    keep_result("Ep9: dev destroyed", f"{next((l.strip() for l in o.splitlines() if 'Destroy complete' in l), 'not complete')} {s:.1f} s"); keep_result("Ep9: production's report meanwhile", report("prod"))

def s_again():
    """The clock: dev, from nothing, with October loaded and tested. No approvals, no hands"""
    t = time.time(); f1, l1 = start("deploy.yml", "-f", "only_dev=true", approve=False); a = time.time() - t; u = upload("dev"); f2, l2 = start("data.yml", "-f", "only_dev=true", approve=False); all_ = time.time() - t
    keep_result("Ep9: dev, built again by GitHub", f"{jobs_line(f1)}. {a:.0f} s"); keep_result("Ep9: October's files again", f"{u:.0f} s"); keep_result("Ep9: October built, tested and published", f"{jobs_line(f2)}. {f2['all']:.0f} s"); keep_result("Ep9: that load said", numbers(l2))
    keep_result("Ep9: EVERYTHING, on the clock", f"{int(all_) // 60} min {int(all_) % 60:02d} s. By hand: 47 min 34 s to build and repair, and 1 min 10 s to load and test")

def s_check():
    """The same 47 facts"""
    import hand_build as h; h.S.update(suffix=S["suffix"], account=aws("sts", "get-caller-identity")[1]["Account"]); fs = h.facts(); keep_result("Ep9: the 47 facts", f"{sum(x[2] for x in fs)} of {len(fs)} right"); [say(f"   WRONG  {a}: {c}.   Found: {str(v)[:160]}") for a, c, ok, v in fs if not ok]
    keep_result("Ep9: Kilonzo's report in the new dev", report("dev"))

def s_bill():
    """What did the season cost so far? (AWS shows this a day late)"""
    end = dt.date.today() + dt.timedelta(days=1); r = aws("ce", "get-cost-and-usage", "--time-period", f"Start=2026-12-28,End={end}", "--granularity", "DAILY", "--metrics", "UnblendedCost", "--filter", json.dumps({"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}), "--region", "us-east-1", ok=None)[1]
    keep_result("The bill, per day, before credits", [(x["TimePeriod"]["Start"], round(float(x["Total"]["UnblendedCost"]["Amount"]), 4)) for x in r["ResultsByTime"]] if isinstance(r, dict) and "ResultsByTime" in r else f"couldn't read it: {str(r)[:150]}")

STEPS = [s_ready, s_bring, s_deploy, s_landing, s_four, s_dental, s_wrong, s_data_back, s_type, s_type_back, s_drift, s_gone, s_again, s_check, s_bill]


def main():
    if "-h" in ARGS or "--help" in ARGS: print(__doc__); return
    WORK.mkdir(exist_ok=True); lib.log = desktop() / "mabega_final.txt"
    if g.SAVE.exists(): S.update(json.loads(g.SAVE.read_text(encoding="utf-8")))
    elif "--clean" not in ARGS: lib.log.write_text("", encoding="utf-8")
    say(f"\nfinal_run  {dt.datetime.now():%Y-%m-%d %H:%M}  Python {platform.python_version()}  {platform.system()} {platform.release()}")
    for x, how in (("git", "winget install Git.Git"), ("gh", "winget install GitHub.cli")):
        if not shutil.which(x): say(f"{x} isn't installed. Run  {how}  then open a new window."); return
    if gh("auth", "status", ok=None)[0]: say("You aren't signed in to GitHub. Run  gh auth login"); return
    me = ghj("api", "user"); S.update(owner=me["login"], user_id=me["id"]); hide[me["login"]] = "you"; hide[me["login"].lower()] = "you"; hide[str(me["id"])] = "111"
    if not signed_in(): return
    if "--clean" in ARGS: g.clean_up(); return
    if "suffix" not in S:
        if gh("api", f"repos/{full()}", ok=None)[0]: say(f"There is no repo called {g.NAME} on your account. It needs the one from Episodes 5 and 6."); return
        if batch1.ours() or g.signin(): say("Something from Mabega is still on AWS. Run  python measure/final_run.py --clean  first."); return
        if len(list(LANDING.rglob("*.csv"))) != 713: say("October's files aren't all in data/landing. Unzip the whole zip again."); return
        print(f"\nThis uses your public repo {g.NAME} and your real AWS account:\n   GitHub:  6 pull requests. The script opens AND MERGES them itself. Two are wrong on purpose, and are undone\n   AWS:     the platform twice, October's made-up claims in both, one bucket made by hand\n   You:     approve 7 deployments on github.com. Production never changes without you\nThe workflows, and an image (a box with dbt and our models in it), stay in your GitHub.\nIt takes about an hour and a half. You can stop with Ctrl+C and carry on later.")
        if not yes("My estimate is less than 10 US cents on AWS, paid by your credits. GitHub is free. May it open and merge those 6 pull requests?"): return
        S["suffix"] = secrets.token_hex(4); S["done"] = []; save()
    hide[S["suffix"]] = "xxxxxxxx"
    try: lib.TERRAFORM = get_terraform()
    except Exception as x: say(f"Couldn't get Terraform: {x}"); return
    for f in STEPS:
        if f.__name__ in S["done"]: continue
        rid = (S.get("prefix") or "").split("@")[-1]
        if rid.isdigit(): hide[rid] = "222"
        note(f.__doc__)
        try: f()
        except KeyboardInterrupt: say("\nStopped. Run the same command to carry on."); return
        except Exception as x:
            say(f"DIDN'T WORK: {type(x).__name__}: {str(x)[:900]}")
            if f in (s_check, s_bill): keep_result(f.__doc__, f"DIDN'T WORK: {str(x)[:300]}")
            else: say("\nAttach the log in the chat. Run the same command to try this step again, or --clean to delete everything on AWS."); return
        S["done"].append(f.__name__); save()
    note("RESULTS")
    for n, r in S["results"].items(): say(f"{n}\n     {r}")
    print("\nThe measuring is done. Now the clean-up on AWS. Your repo stays on GitHub."); g.clean_up()
    say(f"\nLog: {lib.log.name} on your Desktop. Attach it in the chat.")

if __name__ == "__main__":
    main()
