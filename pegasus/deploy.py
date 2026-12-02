"""Rebuild and publish the Firebase site in one command:

    python -m pegasus.deploy                 # rebuild from the newest exports in data/, then deploy
    python -m pegasus.deploy --build-only    # build output/firebase/ without deploying
    python -m pegasus.deploy --raw path.xlsx --tableau path.xlsx

Needs the Firebase CLI (npm install -g firebase-tools, then firebase login) and
data/firebase_settings.json (created on first run). See README, "Firebase site".
"""
from __future__ import annotations

import argparse
import shutil
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import build_map, config, export_kmz, firebase_site, pipeline, relocate, report_excel, validate


def _firebase_cmd() -> list[str]:
    """How to start the Firebase CLI. Prefer running its JavaScript entry point with Node directly: on Windows
    the npm launcher (firebase.cmd) breaks when the user folder name contains '&' or similar characters."""
    node, npm = shutil.which("node"), shutil.which("npm")
    if node and npm:
        try:
            root = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, check=True).stdout.strip()
            js = Path(root) / "firebase-tools" / "lib" / "bin" / "firebase.js"
            if js.exists():
                return [node, str(js)]
        except (subprocess.CalledProcessError, OSError):
            pass
    exe = shutil.which("firebase")
    if exe:
        return [exe]
    raise SystemExit("The Firebase CLI was not found. Install it with: npm install -g firebase-tools   "
                     "then sign in (see README, Firebase site).")


# Characters that break Windows .cmd launchers (npm's firebase.cmd, node_modules/.bin/*.cmd) when they appear
# in a folder path, e.g. a user folder named "NAME&ID".
_UNSAFE = set('&^%!()<>|"')


def site_dir(settings: dict, windows: bool | None = None) -> Path:
    """Where to build the Firebase site. On Windows, a path with characters such as '&' makes the Firebase CLI
    fail while analysing the function, so build in a plain folder instead."""
    if str(settings.get("build_dir", "")).strip():
        return Path(settings["build_dir"]).expanduser()
    default = firebase_site.SITE_DIR
    windows = (os.name == "nt") if windows is None else windows
    if not windows or not (_UNSAFE & set(str(default))):
        return default
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    for cand in (Path(drive) / "pegasus-firebase",
                 Path(os.environ.get("PUBLIC", drive + "Users\\Public")) / "pegasus-firebase"):
        if _UNSAFE & set(str(cand)):
            continue
        try:
            cand.mkdir(parents=True, exist_ok=True)
            return cand
        except OSError:
            continue
    raise SystemExit(f"The project folder path ({default}) contains characters such as '&' that break the Firebase "
                     "tools on Windows. Add \"build_dir\": \"C:\\\\some-plain-folder\" to data/firebase_settings.json.")


def check_live(project_id: str, tries: int = 6, wait: int = 15) -> tuple[bool, str]:
    """The deployed data function must refuse an unsigned request with 401 (JSON). Anything else means the
    function isn't deployed or the hosting rewrite isn't live yet."""
    url = f"https://{project_id}.web.app/api/data"
    last = ""
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                last = f"HTTP {r.status} (expected 401)"
        except urllib.error.HTTPError as e:
            if e.code == 401 and "json" in (e.headers.get("Content-Type") or ""):
                return True, "the data function answers and refuses unsigned requests"
            last = f"HTTP {e.code}"
        except OSError as e:
            last = str(e)
        if i < tries - 1:
            time.sleep(wait)
    return False, last


def _run(cmd: list[str], cwd) -> None:
    if cmd[0] == "firebase":
        full = _firebase_cmd() + cmd[1:]
    else:
        exe = shutil.which(cmd[0])
        if not exe:
            hint = {"npm": "Install Node.js 22 or newer (LTS) from https://nodejs.org"}.get(cmd[0], "")
            raise SystemExit(f"'{cmd[0]}' was not found. {hint}")
        full = [exe, *cmd[1:]]
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(full, cwd=cwd, check=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build and deploy the Project Pegasus Firebase site.")
    ap.add_argument("--raw")
    ap.add_argument("--tableau")
    ap.add_argument("--build-only", action="store_true", help="build output/firebase/ but don't deploy")
    ap.add_argument("--skip-outputs", action="store_true", help="don't also rebuild the Excel/KMZ/HTML outputs")
    args = ap.parse_args(argv)

    settings = firebase_site.load_settings()
    ds = pipeline.build(args.raw, args.tableau)
    reloc = relocate.plan(ds)
    text, fails = validate.report(ds, reloc)
    print(text)
    if fails:
        print("\nValidation failed: not deploying. Fix the data or the checks above first.", file=sys.stderr)
        return 1

    out = config.OUTPUT_DIR
    if not args.skip_outputs:
        (out / "validation_report.txt").write_text(text, encoding="utf-8")
        build_map.build(ds, reloc, out / "pegasus_map.html")
        report_excel.write_relocation_workbook(ds, reloc, out / "Pegasus_Relocation_Plan.xlsx")
        report_excel.write_nap_workbook(ds, out / "Pegasus_NAP_Table.xlsx")
        export_kmz.export(ds, reloc, out / "google_earth")

    site = firebase_site.build(ds, reloc, settings, site_dir(settings))
    print(f"\nBuilt the Firebase site in {site}")
    if args.build_only:
        return 0

    fn = site / "functions"
    try:
        # Always run: it is quick when nothing changed, and picks up new library versions in package.json.
        _run(["npm", "install", "--omit=dev", "--no-audit", "--no-fund"], cwd=fn)
        _run(["firebase", "deploy", "--only", "hosting,functions", "--project", settings["project_id"]], cwd=site)
    except subprocess.CalledProcessError as e:
        print(f"\nDeploy stopped: '{' '.join(str(x) for x in e.cmd[:3])} …' failed (exit code {e.returncode}). "
              "The reason is in the Firebase/npm messages above.", file=sys.stderr)
        return 1
    pid = settings["project_id"]
    print("\nChecking the live site…", flush=True)
    ok, detail = check_live(pid)
    if not ok:
        if detail.startswith("HTTP 403"):
            print(f"\nThe site is deployed, but the website can't reach the data function yet ({detail}): its Cloud Run\n"
                  "access check is still on. Switch it off once (README, Firebase site, step 7). In Google Cloud Shell:\n\n"
                  f"  gcloud run services update pegasusdata --region={settings['region']} --project={pid} "
                  "--no-invoker-iam-check\n\nThen run this deploy again.", file=sys.stderr)
        else:
            print(f"\nThe deploy command finished, but https://{pid}.web.app/api/data is not working ({detail}).\n"
                  "Scroll up for an error from Firebase, fix it, and run the deploy again.", file=sys.stderr)
        return 1
    print(f"\nDeployed and checked: {detail}.\n"
          f"Open https://{pid}.web.app and sign in with your @{settings['allowed_domain']} Google account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
