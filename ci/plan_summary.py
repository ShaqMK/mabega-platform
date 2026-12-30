"""Turns a plan (terraform show -json) into a short summary: what changes, never the values. Also makes a fingerprint of it."""
import hashlib, json, os, pathlib, sys

env, plan = sys.argv[1], json.load(sys.stdin)
WORDS = {("create",): "add", ("update",): "change", ("delete",): "destroy", ("delete", "create"): "replace", ("create", "delete"): "replace", ("forget",): "forget"}
rows = [(WORDS.get(tuple(r["change"]["actions"]), "/".join(r["change"]["actions"])), r["address"], r["change"]) for r in plan.get("resource_changes", []) if r["change"]["actions"] not in (["no-op"], ["read"])]
count = lambda *w: sum(a in w for a, _, _ in rows)
add, change, destroy = count("add", "replace"), count("change"), count("destroy", "replace")

lines = [f"### {'Production' if env == 'prod' else 'Dev'}: {add} to add, {change} to change, {destroy} to destroy", ""]
if destroy: lines += ["> [!CAUTION]", f"> **This deletes {destroy} thing{'s' if destroy > 1 else ''}. Does it hold data?**", ""]
for kind in ("destroy", "replace", "change", "add", "forget"):
    lines += [f"- **{kind}** `{a}`" for k, a, _ in rows if k == kind]
if not rows: lines.append("No changes.")
text = "\n".join(lines) + "\n\n"

print(text); out = pathlib.Path("out"); out.mkdir(exist_ok=True)
finger = hashlib.sha256(json.dumps(sorted([k, a, c] for k, a, c in rows), sort_keys=True).encode()).hexdigest()[:12]
(out / f"{env}.fingerprint").write_text(finger); (out / f"{env}.changes").write_text(str(len(rows)))
with (out / "summary.md").open("a", encoding="utf-8") as f: f.write(text)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(text)
if os.environ.get("GITHUB_OUTPUT"):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(f"changes={len(rows)}\nfingerprint={finger}\n")
