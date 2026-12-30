"""Season 10, Episodes 1 to 3, measured on your real AWS account with Terraform 1.17.3.

    python measure/batch1.py            shows what it will make, waits for yes, measures, deletes everything
    python measure/batch1.py --clean    delete whatever an interrupted run left behind

Sign in first:   aws login --profile tandala      (another profile: add --profile NAME)
Log: mabega_batch1.txt on your Desktop. Account IDs, bucket names and emails are replaced in it.
"""
import datetime as dt, json, os, pathlib, platform, re, secrets, shutil, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "by_hand"))
import lib
from lib import *

SFX = secrets.token_hex(4)
STATE = f"mabega-state-{SFX}"
PASSWORD = "throwaway-not-real-1234"          # made up, protects nothing: it is here to be found in the state
TAG = lambda b, k: next((t["Value"] for t in (aws("s3api", "get-bucket-tagging", "--bucket", b, ok=None)[1] or {}).get("TagSet", []) if t["Key"] == k), None)


# ---------------------------------------------------------------- Episode 1
def ep1():
    b = f"mabega-demo1-{SFX}"; v = ("-var", f"name={b}"); d = copy("ep01_first_plan", "ep1")
    def first():
        _, _, s = init(d); result("Ep1: init, with the download", f"{s:.0f} s")
        _, o, s = tf(d, "plan", *v); result("Ep1: first plan", f"{plan_line(o)} {s:.1f} s")
        _, _, s = tf(d, "apply", "-auto-approve", *v); result("Ep1: first apply", f"{s:.1f} s")
        _, o, _ = tf(d, "apply", "-auto-approve", *v); result("Ep1: the same apply again", o.strip().splitlines()[-1])
    def change():
        _, o, _ = tf(d, "plan", *v, "-var", "owner=kerubo"); result("Ep1: a new tag", plan_line(o))
        _, o, _ = tf(d, "plan", "-var", f"name=mabega-demo1-new-{SFX}"); result("Ep1: a new name", f"{plan_line(o)} forces replacement: {'forces replacement' in o}")
    def stale():
        tf(d, "plan", *v, "-var", "owner=kerubo", "-out=monday.tfplan", show=False)
        tf(d, "apply", "-auto-approve", *v, "-var", "owner=cherono", show=False)
        c, o, _ = tf(d, "apply", "monday.tfplan", ok=(0, 1)); result("Ep1: Monday's plan, after somebody else's change", f"exit {c}, stale: {'stale' in o}, owner is now {TAG(b, 'owner')}")
    def taken():
        shutil.copy(ROOT / "ep01_first_plan/taken.tf.txt", d / "taken.tf")
        _, o, _ = tf(d, "plan", *v, "-var", "owner=cherono"); c, a, _ = tf(d, "apply", "-auto-approve", *v, "-var", "owner=cherono", ok=(0, 1))
        result("Ep1: a name that's taken", f"plan: {plan_line(o)} apply: exit {c}, {next(iter(re.findall(r'BucketAlready[A-Za-z]+', a)), 'no such error')}"); (d / "taken.tf").unlink()
    def gone():
        _, o, s = tf(d, "destroy", "-auto-approve", *v); result("Ep1: destroy", f"{s:.1f} s, {next((l for l in o.splitlines() if 'Destroy complete' in l), '')}")
    for n, f in (("Ep 1: plan, apply, and apply again", first), ("Ep 1: two changes", change), ("Ep 1: a saved plan that is out of date", stale), ("Ep 1: a plan that passes, an apply that fails", taken), ("Ep 1: destroy", gone)): check(n, f)


# ---------------------------------------------------------------- Episode 2
def ep2():
    b = f"mabega-demo2-{SFX}"; v = ("-var", f"name={b}", "-var", f"db_password={PASSWORD}"); d = copy("ep02_state", "ep2"); st = d / "terraform.tfstate"; bc = f"-backend-config=bucket={STATE}"
    def hidden(s): return s.replace(PASSWORD, "(the password)")
    def inside():
        init(d, show=False); _, o, _ = tf(d, "apply", "-auto-approve", *v); s = json.loads(st.read_text(encoding="utf-8"))
        result("Ep2: what the state holds", f"{len(st.read_text(encoding='utf-8').splitlines())} lines for {len(s['resources'])} things; keys {sorted(s)}")
        result("Ep2: the password", f"on the screen: {PASSWORD in o}, says (sensitive value): {'(sensitive value)' in o}, in the state file as plain text: {PASSWORD in st.read_text(encoding='utf-8')}")
    def lost():
        st.rename(WORK / "lost.tfstate"); (d / "terraform.tfstate.backup").unlink(missing_ok=True)
        _, o, _ = tf(d, "plan", *v); c, a, _ = tf(d, "apply", "-auto-approve", *v, ok=(0, 1))
        result("Ep2: after losing the state", f"plan: {plan_line(o)} apply: exit {c}, {next(iter(re.findall(r'BucketAlready[A-Za-z]+', a)), 'no such error')}, the bucket is still there: {b in [x['Name'] for x in aws('s3api', 'list-buckets')[1]['Buckets']]}")
    def back():
        shutil.copy(ROOT / "ep02_state/import.tf.txt", d / "import.tf"); _, o, _ = tf(d, "plan", *v); tf(d, "apply", "-auto-approve", *v); (d / "import.tf").unlink()
        c, p, _ = tf(d, "plan", "-detailed-exitcode", *v, ok=(0, 2)); result("Ep2: import", f"{plan_line(o)} Afterwards: exit {c}, {plan_line(p)}")
    def share():
        shutil.copy(ROOT / "ep02_state/backend.tf.txt", d / "backend.tf"); _, _, s = init(d, "-migrate-state", "-force-copy", bc)
        c, o, _ = tf(d, "plan", "-detailed-exitcode", *v, ok=(0, 2)); result("Ep2: the state moved to a shared bucket", f"{s:.1f} s. Next plan: exit {c}, {plan_line(o)}")
    def both():
        e, ps = tf_env(), []
        for who in ("cherono", "kerubo"):
            f = open(WORK / f"{who}.log", "w", encoding="utf-8")
            ps.append((who, f, subprocess.Popen([TERRAFORM_(), "apply", "-no-color", "-input=false", "-auto-approve", *v, "-var", f"owner={who}"], cwd=d, env=e, stdout=f, stderr=subprocess.STDOUT)))
        codes = {}
        for who, f, p in ps: codes[who] = p.wait(300); f.close()
        logs = {w: (WORK / f"{w}.log").read_text(encoding="utf-8", errors="replace") for w in codes}
        for w, o in logs.items(): say(f"-- {w}, exit {codes[w]}\n" + "\n".join(l for l in o.splitlines() if re.search(r"Error|lock|Who|Operation|Created|complete!", l)))
        result("Ep2: two people apply at once", f"exits {codes}, refused by the lock: {sum('Error acquiring the state lock' in o for o in logs.values())}, owner is now {TAG(b, 'owner')}")
    def crash():
        who = ("-var", f"owner={TAG(b, 'owner')}x"); f = open(WORK / "crash.log", "w", encoding="utf-8")
        p = subprocess.Popen([TERRAFORM_(), "apply", "-no-color", *v, *who], cwd=d, env=tf_env(), stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT)
        for _ in range(180):
            time.sleep(1)
            if "Enter a value" in (WORK / "crash.log").read_text(encoding="utf-8", errors="replace") or p.poll() is not None: break
        p.kill(); p.wait(); f.close(); time.sleep(1)
        c, o, _ = tf(d, "plan", *v, *who, ok=(0, 1)); i = re.search(r"^\W*ID:\s+(\S+)", o, re.M)
        result("Ep2: a computer that died in the middle", f"next plan: exit {c}, blocked by the old lock: {'state lock' in o}")
        if not i: return
        tf(d, "force-unlock", "-force", i[1]); c, o, _ = tf(d, "plan", "-detailed-exitcode", *v, *who, ok=(0, 2)); result("Ep2: after force-unlock", f"exit {c}, {plan_line(o)}")
    def restore():
        k = "ep02/demo.tfstate"; own = ("-var", f"owner={TAG(b, 'owner')}")
        n = len(aws("s3api", "list-object-versions", "--bucket", STATE, "--prefix", k)[1].get("Versions", [])) if True else 0
        aws("s3api", "delete-object", "--bucket", STATE, "--key", k); _, o, _ = tf(d, "plan", *v, *own)
        t = time.time(); m = next(x for x in aws("s3api", "list-object-versions", "--bucket", STATE, "--prefix", k)[1]["DeleteMarkers"] if x["Key"] == k)
        aws("s3api", "delete-object", "--bucket", STATE, "--key", k, "--version-id", m["VersionId"]); s = time.time() - t
        c, p, _ = tf(d, "plan", "-detailed-exitcode", *v, *own, ok=(0, 2)); result("Ep2: the shared state is deleted, then brought back", f"{n} old versions kept (locks included). Deleted: {plan_line(o)} Brought back in {s:.0f} s: exit {c}, {plan_line(p)}")
    def gone(): tf(d, "destroy", "-auto-approve", *v, show=False); result("Ep2: destroyed", "yes")
    lib.clean, old = (lambda s: hidden(old(s))), lib.clean
    try:
        for n, f in (("Ep 2: what's inside", inside), ("Ep 2: lose it", lost), ("Ep 2: import", back), ("Ep 2: share it", share), ("Ep 2: two at once", both), ("Ep 2: a crash, and the lock it leaves", crash), ("Ep 2: delete it, bring it back", restore), ("Ep 2: destroy", gone)): check(n, f)
    finally: lib.clean = old


# ---------------------------------------------------------------- Episode 3
def ep3():
    I = WORK / "infra"; shutil.rmtree(I, ignore_errors=True); shutil.copytree(ROOT / "infra", I); bc = f"-backend-config=bucket={STATE}"
    v = ("-var", f"suffix={SFX}", "-var", "email=wekesa@example.com"); D, P = I / "environments/dev", I / "environments/prod"; T = I / "environments/trap"; T.mkdir()
    shutil.copy(ROOT / "ep03_dev_and_production/one_state_trap.tf", T / "main.tf")
    if FAKE:
        for x in (D, P, T): shutil.copy(ROOT / "pretend/pretend_override.tf", x)
        m = I / "modules/monitoring/main.tf"; s = m.read_text(); m.write_text(s[:s.index("resource ")])
    def dev():
        init(D, bc, show=False); _, o, _ = tf(D, "plan", *v, show=False); _, _, s = tf(D, "apply", "-auto-approve", *v, show=False); c, p, _ = tf(D, "plan", "-detailed-exitcode", *v, ok=(0, 2))
        result("Ep3: dev", f"{plan_line(o)} Built in {s:.1f} s. Next plan: exit {c}, {plan_line(p)}")
    def facts():
        import hand_build as h; h.S.update(suffix=SFX, account=aws("sts", "get-caller-identity")[1]["Account"]); fs = h.facts(); bad = [x for x in fs if not x[2]]
        for a, b, _, g in bad: say(f"   WRONG  {a}: {b}.   Found: {str(g)[:160]}")
        result("Ep3: dev, the same checker as the build by hand", f"{len(fs) - len(bad)} of {len(fs)} facts right")
    def prod():
        init(P, bc, show=False); _, o, _ = tf(P, "plan", *v, show=False); _, _, s = tf(P, "apply", "-auto-approve", *v, show=False); result("Ep3: production, from the same modules", f"{plan_line(o)} Built in {s:.1f} s")
        f = WORK / "claims.csv"; f.write_text("claim_id\nCL0000001\n")
        for e in ("dev", "prod"): aws("s3api", "put-object", "--bucket", f"mabega-{e}-landing-{SFX}", "--key", "2026-10-01/claims.csv", "--body", str(f))
        ks = sorted({x["Key"] for x in aws("s3api", "list-objects-v2", "--bucket", STATE)[1].get("Contents", [])}); result("Ep3: in the state bucket", ks)
    def trap():
        init(T, bc, show=False); _, o, _ = tf(T, "plan", *v, "-var", "env=prod", show=False)
        say("\n".join(l for l in o.splitlines() if "must be replaced" in l or "will be destroyed" in l or "will be created" in l)[:3000])
        result("Ep3: one state for both, switched to production", f"{plan_line(o)} Dev buckets it would destroy or replace: {len(re.findall(r'aws_s3_bucket[.]this.*(?:must be replaced|will be destroyed)', o))}. Nothing was applied")
    def destroy():
        init(D, bc, show=False); _, o, s = tf(D, "destroy", "-auto-approve", *v, show=False); result("Ep3: destroy dev", f"{next((l for l in o.splitlines() if 'Destroy complete' in l), 'not complete')} {s:.1f} s")
        init(P, bc, show=False); c, p, _ = tf(P, "plan", "-detailed-exitcode", *v, ok=(0, 2)); names = [x["Name"] for x in aws("s3api", "list-buckets")[1]["Buckets"]]
        claims = aws("s3api", "list-objects-v2", "--bucket", f"mabega-prod-landing-{SFX}", ok=None)[1]
        result("Ep3: production afterwards", f"exit {c}, {plan_line(p)} Its claims file is there: {bool(isinstance(claims, dict) and claims.get('Contents'))}. Dev buckets left: {sum(n.startswith('mabega-dev-') for n in names)}")
    for n, f in (("Ep 3: dev from modules", dev), ("Ep 3: check it", facts), ("Ep 3: production", prod), ("Ep 3: the trap, one state for both", trap), ("Ep 3: destroy dev, look at production", destroy)): check(n, f)


# ---------------------------------------------------------------- clean up: only names this repo uses
def ours():
    A = aws("sts", "get-caller-identity")[1]["Account"]; E = ("dev", "prod")
    f = [("bucket", x["Name"]) for x in aws("s3api", "list-buckets")[1].get("Buckets", []) if re.fullmatch(r"mabega-(demo1|demo2|demo4|demo4-new|demo4-backup|state|dev-landing|dev-warehouse|prod-landing|prod-warehouse|by-hand)-[0-9a-f]{8}", x["Name"])]
    f += [("workgroup", x["Name"]) for x in aws("athena", "list-work-groups")[1].get("WorkGroups", []) if x["Name"] in [f"mabega-{e}" for e in E]]
    f += [("database", x["Name"]) for x in aws("glue", "get-databases")[1].get("DatabaseList", []) if x["Name"] in [f"mabega_{e}" for e in E]]
    f += [("role", x["RoleName"]) for x in aws("iam", "list-roles")[1].get("Roles", []) if x["RoleName"] in [f"mabega-{e}-{r}" for e in E for r in ("loader", "analyst")] + [f"mabega-ci-{r}" for r in ("plan", "deploy-dev", "deploy-prod", "load-dev", "load-prod")]]
    f += [("policy", x["PolicyName"]) for x in aws("iam", "list-policies", "--scope", "Local")[1].get("Policies", []) if x["PolicyName"] in [f"mabega-{e}-boundary" for e in E]]
    b = aws("budgets", "describe-budgets", "--account-id", A, "--region", "us-east-1", ok=None)[1]
    return f + [("budget", x["BudgetName"]) for x in ((b.get("Budgets") or []) if isinstance(b, dict) else []) if x["BudgetName"] in [f"mabega-{e}" for e in E]]

def delete(kind, n):
    say(f"deleting {kind} {n}")
    if kind == "bucket": aws("s3api", "delete-bucket-policy", "--bucket", n, ok=None); empty(n); aws("s3api", "delete-bucket", "--bucket", n)
    if kind == "workgroup": aws("athena", "delete-work-group", "--work-group", n, "--recursive-delete-option")
    if kind == "database": aws("glue", "delete-database", "--name", n)
    if kind == "role":
        for p in aws("iam", "list-role-policies", "--role-name", n)[1]["PolicyNames"]: aws("iam", "delete-role-policy", "--role-name", n, "--policy-name", p)
        for p in aws("iam", "list-attached-role-policies", "--role-name", n)[1]["AttachedPolicies"]: aws("iam", "detach-role-policy", "--role-name", n, "--policy-arn", p["PolicyArn"])
        aws("iam", "delete-role", "--role-name", n)
    if kind == "policy": aws("iam", "delete-policy", "--policy-arn", f"arn:aws:iam::{aws('sts', 'get-caller-identity')[1]['Account']}:policy/{n}")
    if kind == "budget": aws("budgets", "delete-budget", "--account-id", aws("sts", "get-caller-identity")[1]["Account"], "--budget-name", n, "--region", "us-east-1")

def clean_aws():
    for k, n in ours():
        try: delete(k, n)
        except Exception as x: say(f"couldn't delete {k}: {str(x)[:300]}")
    left = ours(); result("left on AWS", "nothing" if not left else f"{[k for k, _ in left]}. Run the same command with --clean")

def TERRAFORM_(): return lib.TERRAFORM

def main():
    if "-h" in ARGS or "--help" in ARGS: print(__doc__); return
    lib.log = desktop() / ("mabega_clean.txt" if "--clean" in ARGS else "mabega_batch1.txt"); lib.log.write_text("", encoding="utf-8")
    say(f"batch1  {dt.datetime.now():%Y-%m-%d %H:%M}  Python {platform.python_version()}  {platform.system()} {platform.release()}"); WORK.mkdir(exist_ok=True)
    if not signed_in(): return
    left = ours()
    if left:
        print("\nThese are on your AWS account, from an earlier run or from the build by hand:"); [print(f"   {k:<10} {n}") for k, n in left]
        if "--clean" in ARGS and yes("Delete all of them, with every file in them? This can't be undone."): clean_aws()
        elif "--clean" not in ARGS: say("Something from Mabega is still on AWS. Run  python measure/batch1.py --clean  first.")
        return
    if "--clean" in ARGS: say("Nothing of ours is on AWS."); return
    free = shutil.disk_usage(ROOT).free / 1e9; say(f"free disk: {free:.0f} GB (needs 3)")
    if free < 3: say("Not enough disk space."); return
    print("\nThis makes these things in your real AWS account, and deletes all of them at the end:\n   Episode 1: one bucket\n   Episode 2: one bucket, and one for the shared state\n   Episode 3: the platform twice, as dev and as production:\n              4 buckets, 2 databases, 8 tables, 2 Athena workgroups, 4 roles, 2 budgets\nOne step tries to make a bucket with a name that is already taken, to show the error. It should fail.\nThe budgets send their emails to wekesa@example.com, an address that goes nowhere.")
    if not yes("My estimate is less than 2 US cents, paid by your credits."): return
    try: lib.TERRAFORM = get_terraform()
    except Exception as x: say(f"Couldn't get Terraform: {x}"); return
    say(subprocess.run([lib.TERRAFORM, "version"], capture_output=True, text=True).stdout.splitlines()[0]); t = time.time()
    try:
        ep1()
        def boot():
            d = WORK / "bootstrap"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(ROOT / "infra/bootstrap", d)
            if FAKE: shutil.copy(ROOT / "pretend/pretend_override.tf", d)
            init(d, show=False); _, o, s = tf(d, "apply", "-auto-approve", "-var", f"suffix={SFX}", show=False); result("Bootstrap: the state bucket", f"{plan_line(o)} {s:.1f} s")
        check("The bucket for shared state", boot); ep2(); ep3()
    except KeyboardInterrupt: say("\nstopped. Cleaning up first")
    finally: check("Clean-up", clean_aws)
    note("RESULTS")
    for n, r in results: say(f"{n:<52} {r}")
    say(f"\n{(time.time() - t) / 60:.0f} minutes. Log: {lib.log.name} on your Desktop. Attach it in the chat.")

if __name__ == "__main__":
    main()
