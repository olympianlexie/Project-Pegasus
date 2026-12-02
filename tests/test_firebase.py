import json
import shutil
import subprocess
from pathlib import Path

import pytest

from pegasus import build_map, firebase_site


def test_firebase_page_has_sign_in_and_no_data():
    gate = (firebase_site.HERE / "gate.html").read_text(encoding="utf-8")
    html = build_map.render_html(gate, head_extra='<meta name="pegasus-domain" content="example.com">')
    assert 'id="gate"' in html and 'src="login.js"' in html
    assert 'id="pegasus-data"' not in html and "__DATA" not in html
    assert '<meta name="pegasus-domain" content="example.com">' in html


def test_settings_must_be_filled(tmp_path, monkeypatch):
    f = tmp_path / "firebase_settings.json"
    monkeypatch.setattr(firebase_site, "SETTINGS_FILE", f)
    with pytest.raises(SystemExit):          # first run creates the template
        firebase_site.load_settings()
    assert json.loads(f.read_text())["project_id"] == ""
    with pytest.raises(SystemExit):          # still empty
        firebase_site.load_settings()
    f.write_text(json.dumps({"project_id": "p", "allowed_domain": "@Example.COM"}))
    s = firebase_site.load_settings()
    assert s["allowed_domain"] == "example.com" and s["region"] == "asia-southeast1"


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js not installed")
def test_data_function_access_rules():
    fn = Path(firebase_site.HERE) / "functions"
    r = subprocess.run(["node", "--test", "handler.test.js"], cwd=fn, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_build_dir_avoids_ampersand_paths_on_windows(tmp_path, monkeypatch):
    from pegasus import deploy
    monkeypatch.setattr(firebase_site, "SITE_DIR", Path("/Users/NAME&ID/Downloads/P/output/firebase"))
    monkeypatch.setenv("SystemDrive", str(tmp_path))
    got = deploy.site_dir({}, windows=True)
    assert "&" not in str(got) and got.name == "pegasus-firebase" and got.exists()
    assert deploy.site_dir({}, windows=False) == firebase_site.SITE_DIR          # other systems: unchanged
    assert deploy.site_dir({"build_dir": str(tmp_path / "x")}, windows=True) == tmp_path / "x"


def test_live_check_needs_a_json_401(monkeypatch):
    import urllib.error
    from pegasus import deploy

    def fake(code, ctype):
        def opener(url, timeout):
            raise urllib.error.HTTPError(url, code, "x", {"Content-Type": ctype}, None)
        return opener
    monkeypatch.setattr(deploy.urllib.request, "urlopen", fake(401, "application/json; charset=utf-8"))
    assert deploy.check_live("p", tries=1)[0]
    monkeypatch.setattr(deploy.urllib.request, "urlopen", fake(404, "text/html"))
    assert not deploy.check_live("p", tries=1, wait=0)[0]


def test_function_uses_modular_admin_api():
    # firebase-admin 14 removed admin.auth(); calling it made every sign-in look "expired".
    src = (firebase_site.HERE / "functions" / "index.js").read_text(encoding="utf-8")
    assert "admin.auth(" not in src and "require('firebase-admin/auth')" in src
