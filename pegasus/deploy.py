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
import subprocess
import sys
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


def _run(cmd: list[str], cwd) -> None:
    if cmd[0] == "firebase":
        full = _firebase_cmd() + cmd[1:]
    else:
        exe = shutil.which(cmd[0])
        if not exe:
            hint = {"npm": "Install Node.js 20 or newer from https://nodejs.org"}.get(cmd[0], "")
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

    site = firebase_site.build(ds, reloc, settings)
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
    print(f"\nDeployed. Open https://{pid}.web.app and sign in with your @{settings['allowed_domain']} Google account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
