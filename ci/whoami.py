"""What GitHub's token says about this job. Prints the claims, never the token.   --try-the-roles: which AWS roles open?"""
import base64, json, os, subprocess, sys, urllib.request

url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=sts.amazonaws.com"
ask = urllib.request.Request(url, headers={"Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
token = json.load(urllib.request.urlopen(ask, timeout=30))["value"]
print("::add-mask::" + token)
part = token.split(".")[1]
claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
for k in ("iss", "aud", "sub"): print(f"{k}: {claims.get(k)}")
print(f"good for: {(claims['exp'] - claims['iat']) // 60} minutes")

if "--try-the-roles" in sys.argv:
    for role in ("plan", "deploy-dev", "deploy-prod"):
        r = subprocess.run(["aws", "sts", "assume-role-with-web-identity", "--region", "eu-north-1", "--role-session-name", "who-am-i", "--duration-seconds", "900", "--web-identity-token", token,
                            "--role-arn", f"arn:aws:iam::{os.environ['ACCOUNT']}:role/mabega-ci-{role}", "--query", "Credentials.Expiration", "--output", "text"], capture_output=True, text=True)
        why = "" if r.returncode == 0 else ": " + ("AccessDenied" if "AccessDenied" in r.stderr else r.stderr.strip()[-200:].replace(token, "(token)"))
        print(f"role {role}: {'opened, until ' + r.stdout.strip() if r.returncode == 0 else 'refused' + why}")
