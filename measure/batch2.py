"""Season 10, Episode 4, and the rehearsal for Episodes 5 and 6, on your real AWS account with Terraform 1.17.3.

    python measure/batch2.py            shows what it will make, waits for yes, measures, deletes everything
    python measure/batch2.py --only ep4          only the first half (or: --only rehearsal)
    python measure/batch2.py --clean    delete whatever an interrupted run left behind

Sign in first:   aws login --profile tandala      (another profile: add --profile NAME)
Log: mabega_batch2.txt on your Desktop. Account IDs, bucket names and emails are replaced in it.
"""
import datetime as dt, json, os, pathlib, platform, re, shutil, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "by_hand"))
import lib, batch1
from lib import *

SFX, LANDING = batch1.SFX, ROOT / "data" / "landing"
EP4 = f"mabega-demo4-{SFX}"; BACKUP = f"mabega-demo4-backup-{SFX}"; STATE = batch1.STATE

# ---------------------------------------------------------------- small helpers
def files(b):
    """{file: its fingerprint}, or None when the bucket is gone"""
    c, r = aws("s3api", "list-objects-v2", "--bucket", b, ok=None)
    if c: return None
    return {x["Key"]: x["ETag"] for x in (r.get("Contents") or [])} if isinstance(r, dict) else {}

def versions(b): r = aws("s3api", "list-object-versions", "--bucket", b, ok=None)[1]; return len(r.get("Versions") or []) if isinstance(r, dict) else 0
def versioning(b): r = aws("s3api", "get-bucket-versioning", "--bucket", b, ok=None)[1]; return r.get("Status", "never on") if isinstance(r, dict) else "no bucket"
def sync(a, b): t = time.time(); aws("s3", "sync", str(a), str(b), "--no-progress", "--only-show-errors", timeout=1800); return time.time() - t
def last(o, words): return next((l.strip() for l in o.splitlines() if words in l), f"no '{words}'")
def error(o): return next((l.strip("│ ").strip() for l in o.splitlines() if "Error:" in l), "no error")[:200]


# ---------------------------------------------------------------- Episode 4
def ep4():
    d = copy("ep04_dont_delete", "ep4", ("main.tf", "claims.tf"), ("bucket", "bucket_protected")); v = ("-var", f"name={EP4}"); easy = (*v, "-var", "can_be_emptied=true")
    block = d / "claims.tf"; day = "2026-10-31"
    def put(name): shutil.copy(ROOT / "ep04_dont_delete" / name, block)
    def build(*vv): init(d, show=False); tf(d, "apply", "-auto-approve", *vv, show=False)

    def fill():
        build(*v); s = sync(LANDING, f"s3://{EP4}"); f = files(EP4)
        aws("s3api", "create-bucket", "--bucket", BACKUP, "--create-bucket-configuration", f"LocationConstraint={REGION}")
        b = sync(f"s3://{EP4}", f"s3://{BACKUP}"); result("Ep4: October's files uploaded, then copied to a second bucket", f"{len(f)} files, up in {s:.0f} s, copied in {b:.0f} s, the same: {f == files(BACKUP)}")
    def undelete():
        n = len(files(EP4)); aws("s3", "rm", f"s3://{EP4}/{day}/", "--recursive", "--only-show-errors", timeout=900); less = len(files(EP4)); t = time.time()
        for m in aws("s3api", "list-object-versions", "--bucket", EP4, "--prefix", day)[1].get("DeleteMarkers") or []: aws("s3api", "delete-object", "--bucket", EP4, "--key", m["Key"], "--version-id", m["VersionId"])
        result("Ep4: one day's files deleted, then brought back from old versions", f"{n} files, then {less}, then {len(files(EP4))}. Took {time.time() - t:.0f} s, the same as the copy: {files(EP4) == files(BACKUP)}")
    def shut():
        block.unlink(); _, p, _ = tf(d, "plan", *v); c, a, _ = tf(d, "apply", "-auto-approve", *v, ok=(0, 1)); f = files(EP4)
        result("Ep4: the module removed, the bucket may not be emptied", f"{plan_line(p)} apply: exit {c}, {next(iter(re.findall('BucketNotEmpty', a)), error(a))}. Files left: {len(f or {})}, versioning now: {versioning(EP4)}")
        put("claims.tf"); init(d, show=False); _, o, _ = tf(d, "apply", "-auto-approve", *v); result("Ep4: the module put back", f"{last(o, 'complete!')} versioning now: {versioning(EP4)}")
    def protect():
        put("claims_protected.tf.txt"); init(d, show=False); tf(d, "apply", "-auto-approve", *v, show=False); c, o, _ = tf(d, "destroy", "-auto-approve", *v, ok=(0, 1)); result("Ep4: prevent_destroy, the block still in the code", f"destroy: exit {c}, {error(o)}")
        _, o, _ = tf(d, "plan", "-var", f"name=mabega-demo4-new-{SFX}", ok=(0, 1)); result("Ep4: prevent_destroy, and somebody renames the bucket", error(o))
        block.unlink(); c, o, _ = tf(d, "plan", *v, ok=(0, 1)); result("Ep4: prevent_destroy, the whole block removed from the code", f"plan: exit {c}, {plan_line(o)}")
    def guard():
        if FAKE: result("Ep4: a lock on the bucket itself", "skipped: the pretend AWS doesn't enforce it"); return
        put("claims.tf"); init(d, show=False); tf(d, "apply", "-auto-approve", *easy, show=False); n, k = len(files(EP4)), versions(EP4)
        g = WORK / "guard.json"; g.write_text((ROOT / "ep04_dont_delete/guard.json").read_text().replace("BUCKET", EP4)); aws("s3api", "put-bucket-policy", "--bucket", EP4, "--policy", "file://" + g.as_posix()); time.sleep(10)
        c0, o0 = aws("s3api", "delete-bucket", "--bucket", EP4, ok=None); block.unlink(); _, p, _ = tf(d, "plan", *easy); c, a, s = tf(d, "apply", "-auto-approve", *easy, ok=(0, 1), limit=2500)
        result("Ep4: a lock on the bucket itself, and it may be emptied", f"{plan_line(p)} apply: exit {c} after {s:.0f} s, AccessDenied: {'AccessDenied' in a}, 'explicit deny': {'explicit deny' in a}. Files before {n}, after {len(files(EP4) or {})}. Versions before {k}, after {versions(EP4)}. Versioning: {versioning(EP4)}. The AWS CLI, as you: exit {c0}, AccessDenied: {'AccessDenied' in str(o0)}")
        aws("s3api", "delete-bucket-policy", "--bucket", EP4); time.sleep(10); put("claims.tf"); init(d, show=False); tf(d, "apply", "-auto-approve", *easy, show=False)
    def forget():
        put("removed.tf.txt"); init(d, show=False); _, p, _ = tf(d, "plan", *easy); _, o, _ = tf(d, "apply", "-auto-approve", *easy); left = tf(d, "state", "list", show=False)[1].strip()
        result("Ep4: a removed block", f"{plan_line(p)} {last(o, 'complete!')} In the state: {left or 'nothing'}. Files still there: {len(files(EP4) or {})}")
    def disaster():
        (d / "claims.tf").unlink(missing_ok=True); put("claims.tf"); (d / "import.tf").write_text(f'import {{\n  to = module.claims.aws_s3_bucket.this\n  id = "{EP4}"\n}}\nimport {{\n  to = module.claims.aws_s3_bucket_versioning.this\n  id = "{EP4}"\n}}\n')
        init(d, show=False); tf(d, "apply", "-auto-approve", *easy, show=False); (d / "import.tf").unlink()
        f = WORK / "late.csv"; f.write_text("claim_id\nCL9999999\n"); aws("s3api", "put-object", "--bucket", EP4, "--key", f"{day}/claims_late.csv", "--body", str(f))
        n, k = len(files(EP4)), versions(EP4); block.unlink(); _, p, _ = tf(d, "plan", *easy); c, a, s = tf(d, "apply", "-auto-approve", *easy, ok=(0, 1)); gone = files(EP4) is None
        result("Ep4: the module removed, the bucket may be emptied", f"{plan_line(p)} apply: exit {c}, {last(a, 'complete!')} {s:.0f} s. Before: {n} files, {k} versions. The bucket is gone: {gone}, versions left: {versions(EP4)}")
        put("claims.tf"); init(d, show=False); t = time.time(); tf(d, "apply", "-auto-approve", *easy, show=False); s1 = time.time() - t; empty_ = len(files(EP4) or {})
        s2 = sync(f"s3://{BACKUP}", f"s3://{EP4}"); f = files(EP4); result("Ep4: built again from code, then filled from the copy", f"code: {s1:.0f} s and {empty_} files. Copy: {s2:.0f} s and {len(f)} files, the same as the copy: {f == files(BACKUP)}. Lost for good, because it came after the copy: {n - len(f)} file")
    def gone(): tf(d, "destroy", "-auto-approve", *easy, show=False); result("Ep4: destroyed", "yes")
    for n, f in (("October in a bucket, and a copy", fill), ("A deleted day comes back", undelete), ("The module is removed, delete isn't allowed", shut), ("prevent_destroy", protect), ("A lock on the bucket", guard), ("The removed block", forget), ("The module is removed, delete is allowed", disaster), ("destroy", gone)): check(f"Ep 4: {n}", f)


# ---------------------------------------------------------------- the rehearsal: what GitHub's roles can do, before GitHub has them
def rehearse():
    who = aws("sts", "get-caller-identity")[1]
    root = who["Arn"].endswith(":root") or bool(os.environ.get("CHECK_ROOT")); no_budget = []
    if root: result("Ep6: the roles", "NOT TESTED: you are signed in as the root user, and AWS doesn't let root use a role. Everything below was done as you")
    A = who["Account"]; I = WORK / "infra"; shutil.rmtree(I, ignore_errors=True); shutil.copytree(ROOT / "infra", I); bc = f"-backend-config=bucket={STATE}"
    G, D, P, T = I / "github", I / "environments/dev", I / "environments/prod", I / "environments/trap"; T.mkdir(); shutil.copy(ROOT / "ep03_dev_and_production/one_state_trap.tf", T / "main.tf")
    if FAKE:
        for x in (D, P, T): shutil.copy(ROOT / "pretend/platform/pretend_override.tf", x); shutil.copy(ROOT / "pretend/platform/pretend_buckets.tf", x)
        shutil.copy(ROOT / "pretend/pretend_override.tf", G); (G / "pretend_override.tf").write_text((G / "pretend_override.tf").read_text().replace("  skip_requesting_account_id  = true\n", ""))
    more = ("-var", "with_budget=false") if FAKE else (); base = ("-var", f"suffix={SFX}", "-var", "email=wekesa@example.com", *more)
    v = {e: (*base, "-var", f"boundary=arn:aws:iam::{A}:policy/mabega-{e}-boundary") for e in ("dev", "prod")}; missing = {}

    def roles(first=True):
        act_as(); init(G, bc, show=False); x = ("-var", f"extra={json.dumps(missing)}")
        _, o, s = tf(G, "apply", "-auto-approve", "-var", f"suffix={SFX}", "-var", "repo=repo:wekesa@1/mabega-platform@2", "-var", "rehearsal=true", *x, show=False)
        if first: result("Ep6: GitHub's three roles and two boundaries", f"{plan_line(o)} {s:.1f} s")
    def run(role, where, *args):
        """Runs Terraform as a role. When an action is missing, notes it, adds it, and tries again."""
        for _ in range(10):
            act_as(None if root else f"mabega-ci-{role}"); init(where, bc, show=False); c, o, s = tf(where, *args, *no_budget, ok=(0, 1), show=False)
            need = sorted(set(re.findall(r"not authorized to perform: ([a-zA-Z0-9]+:[A-Za-z]+)", o)))
            if c == 0: act_as(); return o, s
            say(f"{role} was refused: {need}\n{keep(o)[-2500:]}")
            new = [n for n in need if n not in missing.get(role, [])]
            if not new and need and all(n.startswith("budgets:") for n in need) and not no_budget:
                no_budget.extend(["-var", "with_budget=false"]); v.update({e: (*v[e], *no_budget) for e in v}); result("Ep6: the budget", "a role can't touch budgets in this account, so it was left out"); continue
            if not new: act_as(); raise RuntimeError(f"{role}: {error(o)}")
            missing[role] = missing.get(role, []) + new; roles(False); time.sleep(15)
        act_as(); raise RuntimeError("too many missing permissions")
    def refused(role, tries):
        act_as(f"mabega-ci-{role}"); n = 0
        for what, cmd in tries:
            c, o = aws(*cmd, ok=None); no = c != 0 and bool(re.search("AccessDenied|not authorized|Forbidden|403", str(o))); n += no; say(f"   {role}: {what}: {'refused' if no else 'ALLOWED' if c == 0 else 'another error: ' + str(o)[-200:]}")
        act_as(); result(f"Ep6: {role} tries what it shouldn't", f"{n} of {len(tries)} refused")
    def dev():
        o, s = run("deploy-dev", D, "apply", "-auto-approve", *v["dev"]); o2, s2 = run("deploy-dev", D, "plan", *v["dev"])
        result("Ep6: dev, built by its own role", f"{last(o, 'complete!')} {s:.1f} s. Next plan: {plan_line(o2)}")
        import hand_build as h; h.S.update(suffix=SFX, account=A); fs = h.facts(); result("Ep6: dev, the 47 facts", f"{sum(x[2] for x in fs)} of {len(fs)} right")
        [say(f"   WRONG  {a}: {b}.   Found: {str(g)[:160]}") for a, b, k, g in fs if not k]
    def prod():
        o, s = run("deploy-prod", P, "apply", "-auto-approve", *v["prod"]); result("Ep6: production, built by its own role", f"{last(o, 'complete!')} {s:.1f} s")
        f = WORK / "claims.csv"; f.write_text("claim_id\nCL0000001\n"); aws("s3api", "put-object", "--bucket", f"mabega-prod-landing-{SFX}", "--key", "2026-10-01/claims.csv", "--body", str(f))
    def plan(): 
        for e, w in (("dev", D), ("prod", P)): o, s = run("plan", w, "plan", "-lock=false", *v[e]); result(f"Ep6: a plan of {e}, by the role that can only read", f"{plan_line(o)} {s:.1f} s")
    def limits():
        if FAKE or root: result("Ep6: what the roles are refused", "skipped: " + ("you are root" if root else "the pretend AWS allows everything")); return
        f = WORK / "claims.csv"; pl, st = f"mabega-prod-landing-{SFX}", str(WORK / "x.out"); trust = json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:AssumeRole", "Principal": {"AWS": f"arn:aws:iam::{A}:root"}}]})
        put = lambda b: ("s3api", "put-object", "--bucket", b, "--key", "x.csv", "--body", str(f)); read = ("s3api", "get-object", "--bucket", pl, "--key", "2026-10-01/claims.csv", st)
        role = ("iam", "create-role", "--assume-role-policy-document", trust, "--role-name")
        refused("plan", [("write a file in dev", put(f"mabega-dev-landing-{SFX}")), ("read a claims file in production", read), ("change a versioning setting", ("s3api", "put-bucket-versioning", "--bucket", f"mabega-dev-landing-{SFX}", "--versioning-configuration", "Status=Suspended")), ("make a role", (*role, "mabega-dev-x"))])
        refused("deploy-dev", [("read production's state", ("s3api", "get-object", "--bucket", STATE, "--key", "prod/platform.tfstate", st)), ("delete production's bucket", ("s3api", "delete-bucket", "--bucket", pl)), ("read a claims file in production", read), ("delete production's tables", ("glue", "delete-database", "--name", "mabega_prod")), ("make a role without the boundary", (*role, "mabega-dev-x")), ("make a user", ("iam", "create-user", "--user-name", "mabega-dev-x")), ("change its own permissions", ("iam", "delete-role-policy", "--role-name", "mabega-ci-deploy-dev", "--policy-name", "read"))])
        refused("deploy-prod", [("delete production's bucket", ("s3api", "delete-bucket", "--bucket", pl)), ("delete an old version of a file", ("s3api", "delete-object", "--bucket", pl, "--key", "2026-10-01/claims.csv", "--version-id", "null")), ("read a claims file", read), ("change dev", ("s3api", "put-bucket-versioning", "--bucket", f"mabega-dev-landing-{SFX}", "--versioning-configuration", "Status=Suspended"))])
        aws("iam", "delete-role", "--role-name", "mabega-dev-x", ok=None); aws("iam", "delete-user", "--user-name", "mabega-dev-x", ok=None)      # only there if a refusal didn't work
    def tables():
        w = f"mabega-dev-warehouse-{SFX}"; f = WORK / "claims.csv"; f.write_text("claim_id\nCL0000001\n"); aws("s3api", "put-object", "--bucket", w, "--key", "claims/part.parquet", "--body", str(f)); m = I / "modules/catalogue/main.tf"; s = m.read_text(encoding="utf-8")
        m.write_text("\n".join(l for l in s.splitlines() if not l.strip().startswith("claims  ")) + "\n", encoding="utf-8"); init(D, bc, show=False); _, p, _ = tf(D, "plan", *v["dev"], show=False); tf(D, "apply", "-auto-approve", *v["dev"], show=False); there = "claims/part.parquet" in (files(w) or {})
        m.write_text(s, encoding="utf-8"); _, o, t = tf(D, "apply", "-auto-approve", *v["dev"], show=False); result("Ep4: the claims table removed from the code, then put back", f"{plan_line(p)} The file in the bucket: {'still there' if there else 'gone'}. Back: {last(o, 'complete!')} {t:.0f} s")
    def trap():
        init(T, bc, show=False); _, o, _ = tf(T, "plan", *base, "-var", "env=prod", show=False); result("Ep3: one state for both, switched to production", f"{plan_line(o)} Dev buckets it would destroy or replace: {len(re.findall(r'aws_s3_bucket[.]this.*(?:must be replaced|will be destroyed)', o))}. Nothing was applied")
    def down():
        o, s = run("deploy-dev", D, "destroy", "-auto-approve", *v["dev"]); result("Ep6: dev, destroyed by its own role", f"{last(o, 'complete!')} {s:.1f} s"); act_as(); init(P, bc, show=False)
        _, o, _ = tf(P, "plan", *v["prod"], show=False); result("Ep6: production afterwards", plan_line(o))
    try:
        for n, f in (("the roles", roles), ("dev builds itself", dev), ("production builds itself", prod), ("a plan that can only read", plan), ("what they are refused", limits), ("a table is only a description", tables), ("the trap from Episode 3, again", trap), ("dev destroys itself", down)):
            check(f"Rehearsal: {n}", f); act_as()
        result("Ep6: permissions that were missing", missing or "none")
    finally: act_as()


def main():
    if "-h" in ARGS or "--help" in ARGS: print(__doc__); return
    lib.log = desktop() / ("mabega_clean.txt" if "--clean" in ARGS else "mabega_batch2.txt"); lib.log.write_text("", encoding="utf-8")
    say(f"batch2  {dt.datetime.now():%Y-%m-%d %H:%M}  Python {platform.python_version()}  {platform.system()} {platform.release()}"); WORK.mkdir(exist_ok=True)
    if not signed_in(): return
    left = batch1.ours()
    if left:
        print("\nThese are on your AWS account, from an earlier run:"); [print(f"   {k:<10} {n}") for k, n in left]
        if "--clean" in ARGS and yes("Delete all of them, with every file in them? This can't be undone."): batch1.clean_aws()
        elif "--clean" not in ARGS: say("Something from Mabega is still on AWS. Run  python measure/batch2.py --clean  first.")
        return
    if "--clean" in ARGS: say("Nothing of ours is on AWS."); return
    if len(list(LANDING.rglob("*.csv"))) != 713: say("October's files aren't all in data/landing. Unzip the whole zip again."); return
    free = shutil.disk_usage(ROOT).free / 1e9; say(f"free disk: {free:.0f} GB (needs 3)")
    if free < 3: say("Not enough disk space."); return
    print("\nThis makes these things in your real AWS account, and deletes all of them at the end:\n   Episode 4: 2 buckets, with 713 small files of made-up claims (6 MB)\n   Rehearsal: a bucket for the state, the three roles GitHub will use, 2 permission limits,\n              and the platform twice, as dev and as production (19 things each)\nSome steps try to do what they aren't allowed to. They should be refused.\nNothing goes to GitHub yet. The budgets send their emails to wekesa@example.com, an address that goes nowhere.")
    if not yes("My estimate is less than 5 US cents, paid by your credits."): return
    try: lib.TERRAFORM = get_terraform()
    except Exception as x: say(f"Couldn't get Terraform: {x}"); return
    say(subprocess.run([lib.TERRAFORM, "version"], capture_output=True, text=True).stdout.splitlines()[0]); t = time.time()
    only = ARGS[ARGS.index("--only") + 1] if "--only" in ARGS[:-1] else ""
    try:
        if only != "rehearsal": ep4()
        if only == "ep4": return
        def boot():
            d = WORK / "bootstrap"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(ROOT / "infra/bootstrap", d)
            if FAKE: shutil.copy(ROOT / "pretend/pretend_override.tf", d)
            init(d, show=False); _, o, s = tf(d, "apply", "-auto-approve", "-var", f"suffix={SFX}", show=False); result("Bootstrap: the state bucket", f"{plan_line(o)} {s:.1f} s")
        check("The bucket for shared state", boot); check("The rehearsal", rehearse)
    except KeyboardInterrupt: say("\nstopped. Cleaning up first")
    finally:
        act_as(); check("Clean-up", batch1.clean_aws); note("RESULTS")
        for n, r in results: say(f"{n:<66} {r}")
        say(f"\n{(time.time() - t) / 60:.0f} minutes. Log: {lib.log.name} on your Desktop. Attach it in the chat.")

if __name__ == "__main__":
    main()
