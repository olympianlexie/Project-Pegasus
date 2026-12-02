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

from . import build_map, config, export_kmz, firebase_site, pipeline, relocate, report_excel, validate


def _run(cmd: list[str], cwd) -> None:
    exe = shutil.which(cmd[0])
    if not exe:
        hint = {"firebase": "Install it with: npm install -g firebase-tools   then run: firebase login",
                "npm": "Install Node.js 20 or newer from https://nodejs.org"}.get(cmd[0], "")
        raise SystemExit(f"'{cmd[0]}' was not found. {hint}")
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run([exe, *cmd[1:]], cwd=cwd, check=True)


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
    if not (fn / "node_modules" / "firebase-functions").exists():
        _run(["npm", "install", "--omit=dev", "--no-audit", "--no-fund"], cwd=fn)
    _run(["firebase", "deploy", "--only", "hosting,functions", "--project", settings["project_id"]], cwd=site)
    pid = settings["project_id"]
    print(f"\nDeployed. Open https://{pid}.web.app and sign in with your @{settings['allowed_domain']} Google account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
