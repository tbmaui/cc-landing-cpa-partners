"""Verify root asset URLs, page-private font faces and real host font isolation.

Run with --repo PATH for each of the five HTML deliveries. Only ignored build/
folders are written. Both deeply nested production URLs and project-path previews
are served locally; no production site or form is contacted.
"""
import argparse
import functools
import json
import re
import shutil
import subprocess
import sys
import threading
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import tinycss2
from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

WIDTHS = (390, 768, 1024, 1440, 1920)
BRAND_FONTS = {"Montserrat", "Old Standard TT"}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class AssetLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"img", "script"} and "src" in attrs:
            self.links.append(attrs["src"])
            if tag == "script":
                self.scripts.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.links.append(attrs["href"])


def assert_file_url(url, merged):
    if url.startswith(("data:", "#")):
        return
    assert url.startswith("/page-imports/"), f"Non-root import URL: {url}"
    assert (merged / url.lstrip("/")).is_file(), f"Missing import: {url}"


async_fonts = """async aliases => {
    await Promise.all([
        document.fonts.load('400 16px "' + aliases.Montserrat + '"'),
        document.fonts.load('400 32px "' + aliases['Old Standard TT'] + '"'),
        document.fonts.load('700 32px "' + aliases['Old Standard TT'] + '"'),
        document.fonts.load('italic 400 32px "' + aliases['Old Standard TT'] + '"')
    ]);
    await document.fonts.ready;
}"""

host_metrics = """() => {
    const values = [...document.querySelectorAll('.host-probe')].map(el => {
        const css = getComputedStyle(el), box = el.getBoundingClientRect();
        return {font:css.fontFamily, weight:css.fontWeight, style:css.fontStyle,
            width:box.width, height:box.height, margin:css.margin, color:css.color};
    });
    const registrations = [...document.fonts].map(face => face.family.replaceAll('"','').replaceAll("'",''));
    return {values, montserrat:registrations.filter(name=>name==='Montserrat').length,
        oldStandard:registrations.filter(name=>name==='Old Standard TT').length};
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, action="append", required=True)
    parser.add_argument("--chromium", type=Path)
    args = parser.parse_args()
    repos = [p.resolve() for p in args.repo]
    output = repos[0] / "build/delivery-check"
    output.mkdir(parents=True, exist_ok=True)
    merged = (output / "merged").resolve()
    assert merged.parent == output.resolve()
    if merged.exists():
        shutil.rmtree(merged)
    merged.mkdir()
    pages, owners, private_names = [], {}, set()
    for repo in repos:
        metadata = json.loads((repo / "page.json").read_text(encoding="utf-8"))
        slug = metadata["repository"].split("/")[-1]
        aliases = metadata["html_version"]["font_aliases"]
        assert metadata["html_version"]["asset_base"] == "/page-imports"
        assert set(aliases) == BRAND_FONTS
        assert not (set(aliases.values()) & private_names), "Font aliases overlap between pages"
        private_names.update(aliases.values())
        assert not (repo / "html/assets").exists(), "Old generic assets folder remains"
        for asset in (repo / "html/page-imports").rglob("*"):
            if not asset.is_file():
                continue
            relative = asset.relative_to(repo / "html").as_posix()
            assert relative not in owners, f"Asset filename collision: {relative}"
            owners[relative] = slug
            target = merged / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(asset, target)
            if asset.suffix == ".woff2":
                with TTFont(asset) as font:
                    family_id = 16 if any(n.nameID == 16 for n in font["name"].names) else 1
                    families = {n.toUnicode() for n in font["name"].names if n.nameID == family_id}
                    if "fvar" in font and families == {"Montserrat Thin"}:
                        families = {"Montserrat"}
                    assert families <= BRAND_FONTS, (asset, families)
        document = (repo / "html/index.html").read_text(encoding="utf-8")
        nested = merged / "nested/locations" / slug / "index.html"
        nested.parent.mkdir(parents=True, exist_ok=True)
        nested.write_text(document, encoding="utf-8")
        links = AssetLinks()
        links.feed(document)
        assert links.links
        for url in links.links:
            assert_file_url(url, merged)
        css_url = next(url for url in links.links if url.endswith(".css"))
        css = (merged / css_url.lstrip("/")).read_text(encoding="utf-8")
        for url in re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css):
            assert_file_url(url, merged)
        faces = []
        for rule in tinycss2.parse_stylesheet(css, skip_whitespace=True):
            if rule.type == "at-rule" and rule.lower_at_keyword == "font-face":
                for item in tinycss2.parse_declaration_list(rule.content):
                    if item.type == "declaration" and item.lower_name == "font-family":
                        faces.append(tinycss2.serialize(item.value).strip().strip('"\''))
        assert set(faces) == set(aliases.values()) and len(faces) == 4, (slug, faces)
        preview = repo / "build/preview-site"
        subprocess.run([sys.executable, str(repo / "tools/prepare-preview.py"), "--base-path", "/" + slug, "--dest", str(preview)], check=True, capture_output=True)
        shutil.copytree(preview, merged / slug)
        pages.append((repo, slug, aliases, css_url, links.scripts))
    # Deliberately different host files make an accidental registration under the
    # common family names change glyph widths, even when computed font names match.
    shutil.copy2(repos[0] / "wordpress/assets/fonts/oldstandard-400.woff2", merged / "host-montserrat.woff2")
    shutil.copy2(repos[0] / "wordpress/assets/fonts/montserrat-var.woff2", merged / "host-old-standard.woff2")
    (merged / "host.html").write_text('''<!doctype html><html><head><style>
@font-face{font-family:Montserrat;font-weight:400;src:url('/host-montserrat.woff2')}
@font-face{font-family:'Old Standard TT';font-weight:400;src:url('/host-old-standard.woff2')}
.host-probe{display:inline-block;white-space:nowrap;margin:19px;color:rgb(23,37,49)}
#host-menu{font:400 26px Montserrat}#host-footer{font:400 23px 'Old Standard TT'}
</style></head><body><header><span class="host-probe" id="host-menu">Complete Controller — HOST MENU 0123456789</span></header>
<footer><span class="host-probe" id="host-footer">Host footer — preserved typography</span></footer></body></html>''', encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(merged)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    results = []
    try:
        with sync_playwright() as p:
            launch = {"headless": True}
            if args.chromium:
                launch["executable_path"] = str(args.chromium)
            browser = p.chromium.launch(**launch)
            for repo, slug, aliases, css_url, scripts in pages:
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("requestfailed", lambda request: errors.append("Failed: " + request.url))
                page.on("response", lambda response: errors.append(f"HTTP {response.status}: {response.url}") if response.status >= 400 else None)
                for width in WIDTHS:
                    page.set_viewport_size({"width": width, "height": 1000})
                    page.goto(f"{base}/nested/locations/{slug}/index.html?utm_source=regression", wait_until="networkidle")
                    page.evaluate(async_fonts, aliases)
                    findings = page.evaluate('''() => {
                        const root=document.querySelector('main');
                        const text=[...root.querySelectorAll('*')].filter(el=>[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&el.getClientRects().length);
                        return {fonts:[...new Set(text.map(el=>getComputedStyle(el).fontFamily.split(',')[0].trim().replaceAll('"','')))],
                            overflow:document.documentElement.scrollWidth>innerWidth+1,
                            brokenImages:[...document.images].filter(img=>!img.complete||!img.naturalWidth).map(img=>img.src),
                            heading:getComputedStyle(root.querySelector('h1')).fontFamily};
                    }''')
                    assert set(findings["fonts"]) <= set(aliases.values()), (slug, width, findings)
                    assert aliases["Old Standard TT"] in findings["heading"]
                    assert not findings["overflow"] and not findings["brokenImages"], (slug, width, findings)
                    assert not errors, errors
                    if width in (390, 1440):
                        page.screenshot(path=str(output / f"{slug}-{width}.png"), full_page=True)
                    results.append({"page": slug, "width": width, **findings})
                page.goto(base + "/host.html", wait_until="networkidle")
                page.evaluate("async()=>{await document.fonts.load('400 26px Montserrat');await document.fonts.load('400 23px \"Old Standard TT\"');await document.fonts.ready;}")
                before = page.evaluate(host_metrics)
                assert before["montserrat"] == before["oldStandard"] == 1
                page.add_style_tag(url=base + css_url)
                fragment = (repo / "html/content.html").read_text(encoding="utf-8")
                page.locator("footer").evaluate("(el, html)=>el.insertAdjacentHTML('beforebegin',html)", fragment)
                for script in scripts:
                    page.add_script_tag(url=base + script)
                page.evaluate(async_fonts, aliases)
                after = page.evaluate(host_metrics)
                assert before == after, (slug, "Host font faces or glyph measurements changed", before, after)
                assert not errors, errors
                page.goto(f"{base}/{slug}/index.html", wait_until="networkidle")
                page.evaluate(async_fonts, aliases)
                assert page.locator("h1").count() == 1
                assert page.evaluate("[...document.images].every(img=>img.complete&&img.naturalWidth>0)")
                assert not errors, errors
                page.close()
                print(f"PASS {slug}: nested URLs at five widths, four loaded font faces, host font registrations/metrics unchanged, project-path preview", flush=True)
            browser.close()
    finally:
        server.shutdown()
    (output / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"PASS {len(owners)} collision-free assets; {len(results)} responsive checks; {len(pages)} host font and preview checks")


if __name__ == "__main__":
    main()
