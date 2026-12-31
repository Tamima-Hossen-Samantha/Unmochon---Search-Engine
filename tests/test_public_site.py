import importlib.util
import re

from original_paths import PROJECT_ROOT


def test_website_works_without_the_app(tmp_path):
    spec = importlib.util.spec_from_file_location("public_site", PROJECT_ROOT / "scripts" / "public_site.py")
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    site.build(tmp_path)
    site.build(tmp_path)  # again into the same folder
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"""["/](search|results|changes)["?]|app\.js|csrf|access-key|install-app""", html)
    for path in re.findall(r'(?:src|href)="/([^"]+)"', html):
        assert (tmp_path / path).is_file(), path
    assert "সরকারি ওয়েবসাইট নয়" in html and "@import" not in (tmp_path / "static" / "results.css").read_text(encoding="utf-8")
