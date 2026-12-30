"""Shared helpers for the measuring scripts: the log, Terraform, the AWS CLI. Never prints or saves a password or a key."""
import hashlib, json, os, pathlib, platform, re, shutil, subprocess, sys, time, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK, TF, REGION, WIN = ROOT / ".work", "1.17.3", "eu-north-1", os.name == "nt"
ARGS = sys.argv[1:]
PROFILE = ARGS[ARGS.index("--profile") + 1] if "--profile" in ARGS[:-1] else "tandala"
TOOL, FAKE = os.environ.get("CHECK_TOOL"), os.environ.get("CHECK_FAKE_AWS")      # only for testing the scripts themselves
hide, results, log, TERRAFORM = {str(pathlib.Path.home()): "~"}, [], None, None
AS = None                                          # short-lived keys of a role we act as, kept in memory

# ---------------------------------------------------------------- the log
def clean(s):
    for real, shown in sorted(hide.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(real, shown).replace(real.replace("\\", "/"), shown)
    s = re.sub(r"(?<!\d)\d{12}(?!\d)", "123456789012", s)
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "you@example.com", s)
    s = re.sub(r"\b(AKIA|ASIA|AROA|AIDA)[A-Z0-9]{12,}", r"\1XXXX", s)
    s = re.sub(r"(mabega-[a-z0-9-]*?-?)[0-9a-f]{8}\b", r"\1xxxxxxxx", s)
    s = re.sub(r"suffix=[0-9a-f]{8}\b", "suffix=xxxxxxxx", s)
    s = re.sub(r"(Who:\s+).*", r"\1you@your-computer", s)
    return re.sub(r"\b(o|p|ssoins)-[a-z0-9]{8,32}\b", r"\1-example", s)

def say(s=""):
    s = clean(str(s)); print(s, flush=True)
    if log:
        with log.open("a", encoding="utf-8") as f: f.write(s + "\n")

def note(s): say(f"\n== {s}")

def result(name, value): results.append((name, clean(str(value)))); say(f"-> {name}: {value}")

def check(name, fn):
    """One failure never stops the rest."""
    note(name)
    try: fn()
    except Exception as x: result(name, f"DIDN'T WORK: {type(x).__name__}: {str(x)[:600]}")

def desktop():
    for d in (os.environ.get("OneDrive"), pathlib.Path.home()):
        if d and (pathlib.Path(d) / "Desktop").is_dir(): return pathlib.Path(d) / "Desktop"
    return ROOT


# ---------------------------------------------------------------- Terraform
def fetch(url, to):
    with urllib.request.urlopen(url, timeout=120) as r, open(to, "wb") as f: shutil.copyfileobj(r, f)

def get_terraform():
    if TOOL: return TOOL
    exe = WORK / ("terraform.exe" if WIN else "terraform")
    if exe.exists(): return str(exe)
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "amd64"
    name = f"terraform_{TF}_{'windows' if WIN else 'darwin' if sys.platform == 'darwin' else 'linux'}_{arch}.zip"
    base = f"https://releases.hashicorp.com/terraform/{TF}/"
    say(f"downloading {name} from releases.hashicorp.com")
    fetch(base + name, WORK / name); fetch(base + f"terraform_{TF}_SHA256SUMS", WORK / "sums.txt")
    want = next(l.split()[0] for l in (WORK / "sums.txt").read_text().splitlines() if l.endswith(name))
    if hashlib.sha256((WORK / name).read_bytes()).hexdigest() != want:
        (WORK / name).unlink(); raise RuntimeError("the download doesn't match its checksum. Nothing was run")
    say("checksum matches")
    with zipfile.ZipFile(WORK / name) as z: z.extract(exe.name, WORK)
    exe.chmod(0o755); return str(exe)


def keep(out):
    return "\n".join(l for l in out.splitlines() if l.strip() and not re.search(r"Refreshing state|Creating\.\.\.|Still |Reading\.\.\.|Read complete|Destroying\.\.\.|Modifying\.\.\.", l))

def tf_env():
    return {**{k: v for k, v in os.environ.items() if not k.startswith("AWS_")}, "TF_IN_AUTOMATION": "1", "CHECKPOINT_DISABLE": "1", "TF_DATA_DIR": str(WORK / "tfdata"), **real_env()}

def tf(where, *args, ok=(0,), show=True, limit=4000):
    """Runs Terraform in a folder. Returns (exit code, output, seconds)."""
    full = (*args[:1], "-no-color", "-input=false", *args[1:]) if args[0] in ("plan", "apply", "init", "destroy") else args
    e = tf_env(); t = time.perf_counter()
    r = subprocess.run([TERRAFORM, *full], cwd=where, env=e, capture_output=True, text=True, encoding="utf-8", errors="replace")
    secs, out = time.perf_counter() - t, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    if show or r.returncode not in ok: say(f"$ terraform {' '.join(args)}\n{keep(out)[-limit:]}\n[exit {r.returncode}, {secs:.1f} s]")
    if r.returncode not in ok: raise RuntimeError(f"terraform {args[0]} gave exit {r.returncode}")
    return r.returncode, out, secs

def init(where, *more, **k):
    """One data folder for every project, so the 800 MB provider is stored once. Each switch needs a new init."""
    extra = ("-backend-config=use_path_style=true", "-backend-config=skip_credentials_validation=true", "-backend-config=skip_requesting_account_id=true") if FAKE and any("bucket=" in m for m in more) else ()
    kept, mine = WORK / "provider.lock.hcl", pathlib.Path(where) / ".terraform.lock.hcl"
    if kept.exists() and not mine.exists(): shutil.copy(kept, mine)            # without this file, every new folder downloads the provider again
    out = tf(where, "init", *(("-reconfigure",) if "-migrate-state" not in more else ()), *more, *extra, **k)
    if mine.exists(): shutil.copy(mine, kept)
    return out

def plan_line(out): return next((l.strip() for l in out.splitlines() if l.startswith("Plan:") or l.startswith("No changes")), "no plan line")

def copy(folder, to, names=("main.tf",), dirs=()):
    d = WORK / to; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    for n in dirs: shutil.copytree(ROOT / folder / n, d / n)
    for n in names: shutil.copy(ROOT / folder / n, d / n.removesuffix(".txt"))
    if FAKE: shutil.copy(ROOT / "pretend/pretend_override.tf", d)
    return d


# ---------------------------------------------------------------- AWS
def aws(*args, ok=(0,), show=False, timeout=300):
    cmd = [shutil.which("aws") or "aws", *args, "--region", REGION, "--output", "json"] + ([] if FAKE or AS else ["--profile", PROFILE])
    e = {**os.environ, "AWS_PAGER": "", "PYTHONUTF8": "1"}
    if AS: e.pop("AWS_PROFILE", None)
    if FAKE: e.update({"AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test"}, AWS_ENDPOINT_URL=FAKE)
    if AS: e.update(AS)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=e, timeout=timeout)
    out = (r.stdout if r.returncode == 0 else r.stdout + r.stderr).strip()
    if show or (ok and r.returncode not in ok): say(f"$ aws {' '.join(args)[:300]}\n{out[:1500]}\n[exit {r.returncode}]")
    if ok and r.returncode not in ok: raise RuntimeError(f"aws {args[0]} {args[1]}: {out[-300:]}")
    try: return r.returncode, json.loads(out)
    except ValueError: return r.returncode, out

def real_env():
    """Short-lived keys from your sign-in, handed to Terraform in memory. Never printed or saved."""
    if AS: return {**AS, "AWS_REGION": REGION, **({"AWS_ENDPOINT_URL": FAKE} if FAKE else {})}
    if FAKE: return {**{"AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test"}, "AWS_ENDPOINT_URL": FAKE, "AWS_REGION": REGION}
    r = subprocess.run([shutil.which("aws") or "aws", "configure", "export-credentials", "--profile", PROFILE, "--format", "process"], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"couldn't get short-lived keys from your sign-in. Run  aws login --profile {PROFILE}  and try again. The AWS CLI said: {r.stderr.strip()[-200:]}")
    k = json.loads(r.stdout)
    return {"AWS_ACCESS_KEY_ID": k["AccessKeyId"], "AWS_SECRET_ACCESS_KEY": k["SecretAccessKey"], "AWS_SESSION_TOKEN": k.get("SessionToken", ""), "AWS_REGION": REGION}

def act_as(role=None):
    """Uses a role for the next calls, or goes back to you. The keys last one hour and stay in memory."""
    global AS
    AS = None
    if not role: return
    acc = aws("sts", "get-caller-identity")[1]["Account"]
    for i in range(12):                                        # a new role takes a few seconds to work everywhere
        c, r = aws("sts", "assume-role", "--role-arn", f"arn:aws:iam::{acc}:role/{role}", "--role-session-name", "rehearsal", "--duration-seconds", "3600", ok=None)
        if not c: k = r["Credentials"]; AS = {"AWS_ACCESS_KEY_ID": k["AccessKeyId"], "AWS_SECRET_ACCESS_KEY": k["SecretAccessKey"], "AWS_SESSION_TOKEN": k["SessionToken"]}; return
        time.sleep(5)
    raise RuntimeError(f"couldn't use the role {role}: {str(r)[-300:]}")

def signed_in():
    if not shutil.which("aws"): raise RuntimeError("the AWS CLI isn't installed")
    c, who = aws("sts", "get-caller-identity", ok=None)
    if c: say(f"Not signed in. Run this, then start again:\n\n    aws login --profile {PROFILE}\n"); return False
    hide[who["Account"]] = "123456789012"; hide[who["UserId"]] = "your-user-id"; hide[who["Arn"].split("/")[-1]] = "you"
    say(f"signed in, Region {REGION}"); return True

def empty(bucket):
    while True:
        r = aws("s3api", "list-object-versions", "--bucket", bucket, "--max-items", "500")[1] or {}
        xs = [{"Key": x["Key"], "VersionId": x["VersionId"]} for x in (r.get("Versions") or []) + (r.get("DeleteMarkers") or [])]
        if not xs: return
        f = WORK / "del.json"; f.write_text(json.dumps({"Objects": xs, "Quiet": True}))
        aws("s3api", "delete-objects", "--bucket", bucket, "--delete", "file://" + f.as_posix()); f.unlink()

def yes(question):
    try: a = input(f"\n{question}\nType yes to go on, anything else to stop: ")
    except EOFError: a = ""
    say(f"you answered: {'yes' if a.strip().lower() == 'yes' else 'no'}"); return a.strip().lower() == "yes"

