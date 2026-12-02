"""Firebase site: the map page (no data in it), a sign-in screen, and a function that serves the
network data only to verified Google accounts of the allowed domain.

Everything is written to output/firebase/ (git-ignored): the domain and project ID come from
data/firebase_settings.json, which is also git-ignored, because this repository is public.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import build_map, config

HERE = Path(__file__).resolve().parent / "firebase"
SETTINGS_FILE = config.DATA_DIR / "firebase_settings.json"
SITE_DIR = config.OUTPUT_DIR / "firebase"
SETTINGS_TEMPLATE = {
    "project_id": "",
    "allowed_domain": "",
    "region": "asia-southeast1",
}


def load_settings() -> dict:
    if not SETTINGS_FILE.exists():
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(SETTINGS_TEMPLATE, indent=2) + "\n", encoding="utf-8")
        raise SystemExit(f"Created {SETTINGS_FILE}. Fill in project_id and allowed_domain, then run again.")
    s = {**SETTINGS_TEMPLATE, **json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))}
    missing = [k for k in ("project_id", "allowed_domain") if not str(s.get(k, "")).strip()]
    if missing:
        raise SystemExit(f"{SETTINGS_FILE}: fill in {', '.join(missing)}.")
    s["allowed_domain"] = s["allowed_domain"].strip().lstrip("@").lower()
    return s


def build(ds, reloc: dict, settings: dict, out_dir: Path = SITE_DIR) -> Path:
    public, functions = out_dir / "public", out_dir / "functions"
    public.mkdir(parents=True, exist_ok=True)
    functions.mkdir(parents=True, exist_ok=True)

    # Page: the map without data, plus the sign-in screen.
    head = (f'<meta name="pegasus-domain" content="{settings["allowed_domain"]}">\n'
            f'<meta name="robots" content="noindex, nofollow">\n'
            f'<style>\n{(HERE / "gate.css").read_text(encoding="utf-8")}</style>\n')
    html = build_map.render_html((HERE / "gate.html").read_text(encoding="utf-8"), head_extra=head)
    (public / "index.html").write_text(html, encoding="utf-8")
    shutil.copy(HERE / "login.js", public / "login.js")
    (public / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")

    # Function: code, settings and the data (deployed with the function, never to Hosting).
    for f in ("index.js", "handler.js", "package.json"):
        shutil.copy(HERE / "functions" / f, functions / f)
    (functions / "settings.json").write_text(json.dumps(
        {"allowedDomain": settings["allowed_domain"], "region": settings["region"]}, indent=2), encoding="utf-8")
    (functions / "pegasus_data.json").write_text(build_map.payload_json(ds, reloc), encoding="utf-8")

    security_headers = [
        {"key": "X-Robots-Tag", "value": "noindex, nofollow"},
        {"key": "Cache-Control", "value": "no-cache"},
        {"key": "X-Frame-Options", "value": "DENY"},
        # Map tile servers (OpenStreetMap in particular) refuse requests that don't say which site they come from;
        # this sends only the site's origin to other sites, never page paths.
        {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
        {"key": "X-Content-Type-Options", "value": "nosniff"},
    ]
    (out_dir / "firebase.json").write_text(json.dumps({
        "hosting": {
            "public": "public",
            "ignore": ["firebase.json", "**/.*"],
            "rewrites": [{"source": "/api/data",
                          "function": {"functionId": "pegasusData", "region": settings["region"]}}],
            "headers": [{"source": "**", "headers": security_headers}],
        },
        "functions": [{"source": "functions", "codebase": "default",
                       "ignore": ["node_modules", ".git", "*.local", "*.test.js"]}],
    }, indent=2), encoding="utf-8")
    (out_dir / ".firebaserc").write_text(json.dumps({"projects": {"default": settings["project_id"]}}, indent=2),
                                         encoding="utf-8")
    return out_dir
