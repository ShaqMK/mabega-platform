"""Season 10, Episodes 5 and 6: the real thing. Your GitHub repo deploys to your AWS account, with no stored key.

    python measure/github_run.py            start, or carry on where you stopped
    python measure/github_run.py --clean    delete everything it made on AWS (your GitHub repo stays)

First:   aws login --profile tandala      gh auth login      and an empty, public repo named mabega-platform
Log: mabega_github.txt on your Desktop. Your GitHub name, account IDs, bucket names and emails are replaced in it.
"""
import datetime as dt, json, os, pathlib, platform, re, secrets, shutil, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "by_hand"))
import lib, batch1
from lib import *

SAVE, REPO, S = WORK / "github.json", WORK / "repo", {}
NAME = ARGS[ARGS.index("--repo") + 1] if "--repo" in ARGS[:-1] else "mabega-platform"
FILE = "infra/modules/catalogue/main.tf"
OLD = 'resource "aws_glue_catalog_database" "this" { name = "mabega_${var.env}" }'
NEW = 'resource "aws_glue_catalog_database" "this" {\n  name        = "mabega_${var.env}"\n  description = "Questions about these tables: ask Kerubo"\n}'
WAIT = 0.2 if FAKE else 8

def save(): SAVE.write_text(json.dumps(S, indent=1), encoding="utf-8")
def keep_result(n, v): S.setdefault("results", {})[n] = clean(str(v)); save(); say(f"-> {n}: {v}")

def run(*cmd, ok=(0,), stdin=None, cwd=None):
    e = {**os.environ, "GH_PROMPT_DISABLED": "1", "GIT_TERMINAL_PROMPT": "0", "NO_COLOR": "1", "GH_PAGER": "cat", "PYTHONUTF8": "1"}
    r = subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", input=stdin, cwd=cwd, env=e, timeout=600)
    if ok and r.returncode not in ok: raise RuntimeError(f"{' '.join(cmd[:3])}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.returncode, (r.stdout if r.returncode == 0 else r.stdout + r.stderr).strip()

def gh(*a, **k): return run("gh", *a, **k)
def ghj(*a, **k): return json.loads(gh(*a, **k)[1] or "null")
def git(*a, **k): return run("git", *a, cwd=REPO, **k)
def full(): return f"{S['owner']}/{NAME}"


# ---------------------------------------------------------------- waiting for GitHub
def runs(workflow): return ghj("run", "list", "--repo", full(), "--workflow", workflow, "--limit", "30", "--json", "databaseId,status,conclusion,event,headBranch,url")

def new_run(workflow, before, what):
    for _ in range(40):
        x = [r for r in runs(workflow) if r["databaseId"] not in before]
        if x: return x[0]["databaseId"]
        time.sleep(WAIT)
    raise RuntimeError(f"GitHub didn't start {what}")

def ids(workflow): return [r["databaseId"] for r in runs(workflow)]

def finish(rid, approve=False):
    """Waits for a run. Tells you when it needs your approval. Returns its jobs, with seconds."""
    told, t, approved = False, time.time(), None
    while time.time() - t < 3600:
        r = ghj("run", "view", str(rid), "--repo", full(), "--json", "status,conclusion,url,jobs")
        if r["status"] == "completed": break
        if r["status"] == "waiting" and approve and not told:
            told = time.time(); print(f"\n   >>> GitHub is waiting for YOU. Open this page:\n       {r['url']}\n       Read the summary, press Review deployments, tick production, then Approve and deploy.\n       This window carries on by itself.\n")
        if told and not approved and r["status"] != "waiting": approved = time.time()
        time.sleep(WAIT)
    else: raise RuntimeError("the run took more than an hour")
    p = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    jobs = {}
    for j in r["jobs"]:
        try: secs = (p(j["completedAt"]) - p(j["startedAt"])).total_seconds()
        except (ValueError, TypeError, AttributeError): secs = None
        jobs[j["name"]] = {"result": j["conclusion"], "seconds": secs, "bad": [x["name"] for x in j.get("steps") or [] if x.get("conclusion") == "failure"]}
    return {"result": r["conclusion"], "jobs": jobs, "waited": round(approved - told) if approved else None}

def jobs_line(f): return f"{f['result']}: " + ", ".join(f"{n} {j['result']}" + (f" {j['seconds']:.0f} s" if j["seconds"] is not None and j["result"] != "skipped" else "") + (f" (stopped at: {', '.join(j['bad'])})" if j["bad"] else "") for n, j in f["jobs"].items())

def run_log(rid):
    """GitHub needs a moment before a finished run's log can be read"""
    for _ in range(8):
        c, o = gh("run", "view", str(rid), "--repo", full(), "--log", ok=None)
        if c == 0 and len(o) > 200: break
        time.sleep(WAIT)
    return o
def why(rid):
    """Only the lines of the jobs that failed"""
    o = re.sub(r"\x1b\[[0-9;]*m", "", gh("run", "view", str(rid), "--repo", full(), "--log-failed", ok=None)[1])
    keep_ = [re.sub(r"^(\S+)\t.*?\d\dZ ", r"\1: ", l) for l in o.splitlines() if "Post Run" not in l and "actions/checkout" not in l]
    return "\n".join(keep_[-60:])

def bits(log_, pattern): return [re.sub(r"^.*?\d\dZ\s", "", l).strip() for l in log_.splitlines() if re.search(pattern, l)]


# ---------------------------------------------------------------- the steps
def s_repo():
    """Your GitHub repo: is it there, public and empty?"""
    r = ghj("api", f"repos/{full()}"); S["prefix"] = f"repo:{r['owner']['login']}@{r['owner']['id']}/{r['name']}@{r['id']}"; S["made"] = r["created_at"][:10]
    if r["private"]: raise RuntimeError("the repo is private. On GitHub Free, approval before production only works in a public repo")
    if gh("api", f"repos/{full()}/commits?per_page=1", ok=None)[0] == 0 and not S.get("pushed"): raise RuntimeError(f"{NAME} isn't empty. Make a new, empty one, or use another name with  --repo NAME")
    keep_result("Repo", f"public, empty, made {S['made']}")

def folder(name):
    d = WORK / "aws" / name; d.parent.mkdir(exist_ok=True)
    if not d.exists(): shutil.copytree(ROOT / "infra" / name, d, ignore=shutil.ignore_patterns(".terraform*"))
    if FAKE:
        shutil.copy(ROOT / "pretend/pretend_override.tf", d)
        if name == "github": (d / "pretend_override.tf").write_text((d / "pretend_override.tf").read_text().replace("  skip_requesting_account_id  = true\n", ""))
    return d

def roles():
    d = folder("github"); init(d, f"-backend-config=bucket=mabega-state-{S['suffix']}", show=False)
    return tf(d, "apply", "-auto-approve", "-var", f"suffix={S['suffix']}", "-var", f"repo={S['prefix']}", show=False)

def s_aws():
    """AWS: the state bucket, GitHub's sign-in, and the three roles"""
    d = folder("bootstrap"); init(d, show=False); tf(d, "apply", "-auto-approve", "-var", f"suffix={S['suffix']}", show=False)
    _, o, s = roles(); keep_result("Ep6: GitHub's sign-in on AWS, three roles, two boundaries", f"{plan_line(o)} {s:.1f} s")

def s_settings():
    """GitHub: three settings, and a gate before production"""
    acc = aws("sts", "get-caller-identity")[1]["Account"]
    for k, v in (("AWS_ACCOUNT_ID", acc), ("STATE_SUFFIX", S["suffix"]), ("BUDGET_EMAIL", "wekesa@example.com")): gh("secret", "set", k, "--repo", full(), stdin=v)
    body = {"reviewers": [{"type": "User", "id": S["user_id"]}], "prevent_self_review": False, "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}
    gh("api", "-X", "PUT", f"repos/{full()}/environments/production", "--input", "-", stdin=json.dumps(body))
    gh("api", "-X", "POST", f"repos/{full()}/environments/production/deployment-branch-policies", "-f", "name=main", ok=None)
    keep_result("Ep6: what GitHub stores", f"{sorted(x['name'] for x in ghj('secret', 'list', '--repo', full(), '--json', 'name'))}. No AWS key")

def s_push():
    """The code goes to GitHub"""
    if not (REPO / ".git").exists():
        shutil.rmtree(REPO, ignore_errors=True); shutil.copytree(ROOT, REPO, ignore=lambda d, names: [n for n in names if n in (".work", ".git", "__pycache__", "target", "logs", "out", ".venv", ".env") or n.endswith((".tfstate", ".tfplan", ".backup")) or n == ".terraform" or (n == "landing" and pathlib.Path(d).name == "data")])
        lock_ = WORK / "provider.lock.hcl"
        if lock_.exists():
            for x in ("bootstrap", "github", "environments/dev", "environments/prod"): shutil.copy(lock_, REPO / "infra" / x / ".terraform.lock.hcl")
        git("init", "-b", "main"); git("config", "user.name", S["owner"]); git("config", "user.email", f"{S['user_id']}+{S['owner']}@users.noreply.github.com"); git("config", "core.autocrlf", "false")
        git("remote", "add", "origin", f"https://github.com/{full()}.git"); git("config", "credential.https://github.com.helper", ""); git("config", "--add", "credential.https://github.com.helper", "!gh auth git-credential")
    git("add", "-A"); names = git("ls-files")[1].splitlines(); bad = [n for n in names if re.search(r"tfstate|tfplan|\.env$|\.terraform/|landing/", n)]
    text = "\n".join((REPO / n).read_text(encoding="utf-8", errors="replace") for n in names); found = [k for k in hide if len(k) > 5 and k != str(pathlib.Path.home()) and k in text and k not in (S["owner"], "123456789012")] + re.findall(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", text)
    if bad or found or S["suffix"] in text: raise RuntimeError(f"something private is in the files, so nothing was sent: {bad} {len(found)} found")
    print(f"\n{len(names)} files, for everybody to see at github.com/{full()}:\n   " + "\n   ".join(names))
    if not yes("Nothing private was found in them. Send them to your public repo?"): raise SystemExit("Nothing was sent.")
    git("commit", "-m", "Mabega Health's platform as code [skip ci]", ok=(0, 1)); git("push", "-u", "origin", "main"); S["pushed"] = True; keep_result("The code on GitHub", f"{len(names)} files. The commit uses GitHub's private email address")

def ask_who(ref):
    b = ids("who_am_i.yml"); gh("workflow", "run", "who_am_i.yml", "--repo", full(), "--ref", ref); rid = new_run("who_am_i.yml", b, "Who am I"); finish(rid); return bits(run_log(rid), r"\b(sub|aud|iss): |good for|role (plan|deploy)")

def s_who():
    """Who does GitHub say it is, and which roles open?"""
    for i in range(10):
        if gh("workflow", "view", "who_am_i.yml", "--repo", full(), ok=None)[0] == 0: break
        time.sleep(WAIT)
    got = ask_who("main"); sub = next((l.split("sub: ")[1] for l in got if "sub: " in l), "")
    if not sub: raise RuntimeError(f"no token was printed: {got}")
    want = S["prefix"] + ":ref:refs/heads/main"; keep_result("Ep6: the token's name for a job on main", f"{sub}. As expected: {sub == want}")
    if sub != want: S["prefix"] = sub.replace(":ref:refs/heads/main", ""); roles(); time.sleep(0 if FAKE else 15); got = ask_who("main")
    keep_result("Ep6: a job on main", got)
    git("checkout", "-B", "try-something"); git("push", "-u", "origin", "try-something", "--force"); git("checkout", "main"); keep_result("Ep6: the same job on a branch", ask_who("try-something"))
    git("push", "origin", "--delete", "try-something", ok=None)

def s_first():
    """The first deploy: dev by itself, production after your approval"""
    b = ids("deploy.yml"); t = time.time(); gh("workflow", "run", "deploy.yml", "--repo", full(), "--ref", "main"); rid = new_run("deploy.yml", b, "Deploy"); f = finish(rid, approve=True)
    keep_result("Ep5: the first deploy", f"{jobs_line(f)}. It waited {f['waited']} s for you. {time.time() - t:.0f} s in all"); l = run_log(rid); keep_result("Ep5: the first deploy said", bits(l, r"Apply complete|to add, \d+ to change|\bsub: "))
    if f["result"] != "success": say(why(rid)); raise RuntimeError("the first deploy didn't finish")

def s_facts():
    """The 47 facts, on what GitHub built"""
    import hand_build as h; h.S.update(suffix=S["suffix"], account=aws("sts", "get-caller-identity")[1]["Account"]); fs = h.facts(); keep_result("Ep5: dev, built by GitHub, the 47 facts", f"{sum(x[2] for x in fs)} of {len(fs)} right")
    for a, b, _, g in [x for x in fs if not x[2]]: say(f"   WRONG  {a}: {b}.   Found: {str(g)[:160]}")

def s_rules():
    """A rule for main: only through a pull request, and only when the checks pass"""
    body = {"name": "main", "target": "branch", "enforcement": "active", "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}, {"type": "pull_request", "parameters": {"required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False, "require_code_owner_review": False, "require_last_push_approval": False, "required_review_thread_resolution": False}},
                      {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": True, "required_status_checks": [{"context": c} for c in ("checks", "opentofu", "plan")]}}]}
    if not any(r["name"] == "main" for r in ghj("api", f"repos/{full()}/rulesets")): gh("api", "-X", "POST", f"repos/{full()}/rulesets", "--input", "-", stdin=json.dumps(body))
    git("checkout", "main"); (REPO / "note.txt").write_text("straight to main\n"); git("add", "note.txt"); git("commit", "-m", "Straight to main"); c, o = git("push", "origin", "main", ok=None); git("reset", "--hard", "origin/main")
    keep_result("Ep5: a push straight to main", f"{'refused' if c else 'ALLOWED'}: {next((l.strip() for l in o.splitlines() if 'GH013' in l or 'rule' in l.lower()), o[-150:])}")

def edit(old, new):
    p = REPO / FILE; s = p.read_text(encoding="utf-8")
    if old not in s: raise RuntimeError(f"can't find the line to change in {FILE}")
    p.write_text(s.replace(old, new), encoding="utf-8", newline="\n")

def branch(name): git("checkout", "main"); git("pull", "--ff-only"); git("checkout", "-B", name)
def commit(name, msg): b = ids("pull_request.yml"); git("add", "-A"); git("commit", "-m", msg); git("push", "-u", "origin", name, "--force"); return b
def open_pr(name, title, body):
    c, o = gh("pr", "create", "--repo", full(), "--base", "main", "--head", name, "--title", title, "--body", body, ok=None)
    if c and "already exists" not in o: raise RuntimeError(o[-400:])
    return re.findall(r"/pull/(\d+)", o)[-1]                      # on a second try, it is the one that is already open
def comment(pr): return "\n---\n".join(c["body"] for c in ghj("pr", "view", pr, "--repo", full(), "--json", "comments")["comments"])

def s_change():
    """A pull request: first with a mistake, then right"""
    n = "say-who-to-ask"; branch(n); edit(OLD, NEW.replace("description", "descripton")); run(lib.TERRAFORM, "fmt", str(REPO / FILE)); b = commit(n, "Say who to ask about the tables"); S["pr1"] = open_pr(n, "Say who to ask about the tables", "Kerubo answers questions about these tables. This puts her name on the database."); save()
    rid = new_run("pull_request.yml", b, "the checks"); f = finish(rid); keep_result("Ep5: a pull request with a typing mistake", jobs_line(f)); keep_result("Ep5: what it said", bits(run_log(rid), r"Unsupported argument|Did you mean|not expected here|^.*\"description\"\?")[:6])
    git("checkout", "main", "--", FILE); edit(OLD, NEW); run(lib.TERRAFORM, "fmt", str(REPO / FILE)); b = commit(n, "Fix the typing mistake"); rid = new_run("pull_request.yml", b, "the checks"); f = finish(rid)
    keep_result("Ep5: the same pull request, repaired", jobs_line(f)); l = run_log(rid); keep_result("Ep6: the token's name for a pull request", bits(l, r"\bsub: ")); keep_result("Ep5: Checkov", bits(l, r"Passed checks")); keep_result("Ep5: the comment on it", "\n" + comment(S["pr1"]))
    if f["result"] != "success": say(why(rid)); raise RuntimeError("the checks didn't pass, so it can't be merged")

def s_merge():
    """Merge it: dev, then production after your approval"""
    print(f"\n   Look at the pull request first:  https://github.com/{full()}/pull/{S['pr1']}")
    if not yes("Merge it? GitHub then changes dev, and asks you before production."): raise SystemExit("Stopped. Run the same command to carry on.")
    b = ids("deploy.yml"); t = time.time(); again = ghj("pr", "view", S["pr1"], "--repo", full(), "--json", "state")["state"] == "MERGED"
    gh("workflow", "run", "deploy.yml", "--repo", full(), "--ref", "main") if again else gh("pr", "merge", S["pr1"], "--repo", full(), "--squash", "--delete-branch", "--author-email", f"{S['user_id']}+{S['owner']}@users.noreply.github.com"); rid = new_run("deploy.yml", b, "Deploy"); f = finish(rid, approve=True)
    keep_result("Ep5: merged and deployed", f"{jobs_line(f)}. It waited {f['waited']} s for you. {time.time() - t:.0f} s from the merge to the end"); l = run_log(rid); keep_result("Ep5: that deploy said", bits(l, r"Apply complete|to add, \d+ to change")); keep_result("Ep6: the token's name before production", bits(l, r"\bsub: "))
    for e in ("dev", "prod"): d = aws("glue", "get-database", "--name", f"mabega_{e}", ok=None)[1]; keep_result(f"Ep5: {e}'s database now says", d["Database"].get("Description", "nothing") if isinstance(d, dict) else "couldn't read it")

def s_tidy():
    """A tidy-up that would delete a table: read the comment, and say no"""
    n = "tidy-up"; branch(n); p = REPO / FILE; p.write_text("\n".join(l for l in p.read_text(encoding="utf-8").splitlines() if not l.strip().startswith("claims  ")) + "\n", encoding="utf-8", newline="\n")
    run(lib.TERRAFORM, "fmt", str(p)); b = commit(n, "Remove a table nobody uses"); S["pr2"] = open_pr(n, "Remove a table nobody uses", "Tidying up."); save(); rid = new_run("pull_request.yml", b, "the checks"); f = finish(rid)
    keep_result("Ep5: the tidy-up", jobs_line(f)); keep_result("Ep5: the comment on the tidy-up", "\n" + comment(S["pr2"])); print(f"\n   See how it looks:  https://github.com/{full()}/pull/{S['pr2']}"); input_("   Press Enter to close it without merging: ")
    gh("pr", "close", S["pr2"], "--repo", full(), "--delete-branch"); keep_result("Ep5: closed, nothing deleted", "claims is still in the database: " + str(aws("glue", "get-table", "--database-name", "mabega_dev", "--name", "claims", ok=None)[0] == 0))

def s_keys():
    """Is there a long-lived key anywhere?"""
    users = aws("iam", "list-users", ok=None)[1]; users = users.get("Users", []) if isinstance(users, dict) else []; n = sum(len(aws("iam", "list-access-keys", "--user-name", u["UserName"])[1]["AccessKeyMetadata"]) for u in users)
    keep_result("Ep6: long-lived AWS keys in your account", f"{n}, for {len(users)} users"); keep_result("Ep6: secrets in GitHub", sorted(x["name"] for x in ghj("secret", "list", "--repo", full(), "--json", "name")))

def input_(q):
    try: input(q)
    except EOFError: pass

STEPS = [s_repo, s_aws, s_settings, s_push, s_who, s_first, s_facts, s_rules, s_change, s_merge, s_tidy, s_keys]


# ---------------------------------------------------------------- clean up
def signin(): return [x["Arn"] for x in (aws("iam", "list-open-id-connect-providers")[1] or {}).get("OpenIDConnectProviderList", []) if "token.actions.githubusercontent.com" in x["Arn"]]

def clean_up():
    left = batch1.ours(); si = signin() if S.get("suffix") else []
    if not left and not si: say("Nothing of ours is on AWS."); SAVE.unlink(missing_ok=True); return
    print("\nThese are on your AWS account:"); [print(f"   {k:<10} {n}") for k, n in left]; [print("   sign-in    GitHub's") for _ in si]
    if not yes("Delete all of them, with every file in them? This can't be undone. Your GitHub repo stays."): say("Nothing was deleted. Later:  python measure/github_run.py --clean"); return
    for x in si: aws("iam", "delete-open-id-connect-provider", "--open-id-connect-provider-arn", x)
    batch1.clean_aws(); say(f"GitHub's sign-in left: {len(signin())}"); shutil.rmtree(WORK / "aws", ignore_errors=True)
    if not batch1.ours(): SAVE.rename(WORK / "github_finished.json") if not (WORK / "github_finished.json").exists() else SAVE.unlink(missing_ok=True)

def main():
    if "-h" in ARGS or "--help" in ARGS: print(__doc__); return
    WORK.mkdir(exist_ok=True); lib.log = desktop() / "mabega_github.txt"
    if SAVE.exists(): S.update(json.loads(SAVE.read_text(encoding="utf-8")))
    elif "--clean" not in ARGS: lib.log.write_text("", encoding="utf-8")
    say(f"\ngithub_run  {dt.datetime.now():%Y-%m-%d %H:%M}  Python {platform.python_version()}  {platform.system()} {platform.release()}")
    for x, how in (("git", "winget install Git.Git"), ("gh", "winget install GitHub.cli")):
        if not shutil.which(x): say(f"{x} isn't installed. Run  {how}  then open a new window."); return
    if gh("auth", "status", ok=None)[0]: say("You aren't signed in to GitHub. Run  gh auth login"); return
    me = ghj("api", "user"); S.update(owner=me["login"], user_id=me["id"]); hide[me["login"]] = "you"; hide[str(me["id"])] = "111"
    if not signed_in(): return
    if "--clean" in ARGS: clean_up(); return
    if "suffix" not in S:
        if batch1.ours() or signin(): say("Something is still on AWS from an earlier run (or GitHub's sign-in already exists there). Run  python measure/batch2.py --clean  first. If it says nothing is left, tell me."); return
        print(f"\nThis connects your public repo {NAME} to your real AWS account:\n   AWS:     a bucket for the state, GitHub's sign-in, three roles, and the platform twice (19 things each)\n   GitHub:  the code, 3 settings, an approval step before production, a rule for main, 2 pull requests\nYou approve two deployments on github.com. It asks before it sends anything, and before it merges.\nIt takes about 40 minutes, and you can stop with Ctrl+C and carry on later.")
        if not yes("My estimate is less than 5 US cents on AWS, paid by your credits. GitHub is free."): return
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
        except SystemExit as x: say(str(x)); return
        except KeyboardInterrupt: say("\nStopped. Run the same command to carry on."); return
        except Exception as x:
            say(f"DIDN'T WORK: {type(x).__name__}: {str(x)[:900]}")
            if f in (s_facts, s_rules, s_keys): keep_result(f.__doc__, f"DIDN'T WORK: {str(x)[:300]}")
            else: say("\nAttach the log in the chat. What was made is still on AWS: run the same command to try this step again, or --clean to delete it all."); return
        S["done"].append(f.__name__); save()
    note("RESULTS")
    for n, r in S["results"].items(): say(f"{n}\n     {r}")
    print("\nThe measuring is done. Now the clean-up on AWS. Your repo stays on GitHub."); clean_up()
    say(f"\nLog: {lib.log.name} on your Desktop. Attach it in the chat.")

if __name__ == "__main__":
    main()
