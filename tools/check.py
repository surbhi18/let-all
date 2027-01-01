"""Check the site at its Pages project path or at a custom domain's root."""
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from bs4 import BeautifulSoup

SITE = Path(__file__).resolve().parents[1] / "docs"
DOMAINS = {"www.let-all.com", "let-all.com"}


def check(site=SITE, cutover=False):
    errors = []
    cname = site / "CNAME"
    if cname.is_file() and not cname.is_symlink():
        lines = cname.read_text(encoding="ascii", errors="replace").splitlines()
        if len(lines) != 1 or lines[0] not in DOMAINS:
            errors.append("CNAME must contain only www.let-all.com or let-all.com")
        cutover = True
    prefix = "/" if cutover else "/let-all/"
    origin = "https://example.org" + prefix
    pages = {}
    links = 0
    for path in site.rglob("*"):
        if path.is_symlink():
            errors.append(f"Unexpected symbolic link: {path.relative_to(site)}")
            continue
        if not path.is_file() or path == cname:
            continue
        if path.name != ".nojekyll" and (path.name.startswith(".") or
                path.suffix.lower() not in (".html", ".css", ".js", ".jpg", ".jpeg", ".webp",
                ".avif", ".gif", ".png", ".pdf", ".ico", ".mp4", ".webm", ".woff", ".woff2")):
            errors.append(f"Unexpected file: {path.relative_to(site)}")
        if path.suffix == ".html":
            pages[path.relative_to(site)] = BeautifulSoup(path.read_text(), "html.parser")
    files = {p.relative_to(site) for p in site.rglob("*") if p.is_file()}
    for css in site.rglob("*.css"):
        if not css.is_file():
            continue
        for raw in re.findall(r"url\(([^)]+)\)", css.read_text()):
            raw = raw.strip().strip("'\"")
            if raw.startswith(("data:", "#", "https://")):
                continue
            links += 1
            target = urlsplit(urljoin(origin + css.relative_to(site).as_posix(), raw))
            if not target.path.startswith(prefix) or Path(unquote(target.path[len(prefix):])) not in files:
                errors.append(f"{css.name}: missing {raw}")
    for path, page in pages.items():
        ids = [t['id'] for t in page.select('[id]')]
        if len(ids) != len(set(ids)):
            errors.append(f"{path}: duplicate element ID")
        if not page.select_one('nav#navigation a') or not page.select_one('footer'):
            errors.append(f"{path}: missing shared navigation or footer")
        for element in page.select("[aria-controls], [aria-labelledby], [aria-describedby]"):
            for attr in ("aria-controls", "aria-labelledby", "aria-describedby"):
                for target in element.get(attr, "").split():
                    if target not in ids:
                        errors.append(f"{path}: {attr} points to missing ID {target}")
        for anchor in page.select("a[href]"):
            if not (anchor.get_text(strip=True) or anchor.get("aria-label", "").strip()
                    or anchor.has_attr("aria-labelledby")
                    or any(img.get("alt", "").strip() for img in anchor.select("img"))):
                errors.append(f"{path}: unnamed link {anchor['href']}")
        for tabs in page.select('[role="tablist"]'):
            if len(tabs.select('[role="tab"].active')) != 1:
                errors.append(f"{path}: exactly one tab should be selected")
            for tab in tabs.select('[role="tab"]'):
                target = page.find(id=tab.get("aria-controls"))
                if not target or ('active' in tab['class']) != ('active' in target['class']):
                    errors.append(f"{path}: session tab does not match its panel")
        if not page.title or not page.h1:
            errors.append(f"{path}: missing page title or main heading")
        if cutover and page.find("meta", attrs={"name": "robots", "content": "noindex"}):
            errors.append(f"{path}: preview still has noindex")
        for tag in page.select("[href], [src], [poster]"):
            for key in ("href", "src", "poster"):
                if key not in tag.attrs:
                    continue
                link = tag[key]
                if not link.strip() or link.strip() == "#":
                    errors.append(f"{path}: empty {key} destination")
                    continue
                if link != link.strip():
                    errors.append(f"{path}: stray whitespace in {key} {link!r}")
                url = urlsplit(urljoin(origin + path.as_posix(), link))
                if url.scheme not in {"http", "https", "mailto"}:
                    errors.append(f"{path}: unsupported URL scheme in {link}")
                    continue
                if url.scheme == "mailto" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", url.path):
                    errors.append(f"{path}: invalid email link {link}")
                if url.hostname in DOMAINS and cutover:
                    errors.append(f"{path}: still points to the legacy site: {link}")
                if url.hostname != "example.org" or url.scheme == "mailto":
                    continue
                links += 1
                if not url.path.startswith(prefix):
                    errors.append(f"{path}: link escapes project: {link}")
                    continue
                dest = Path(unquote(url.path[len(prefix):]))
                if (site / dest).is_dir():
                    dest /= "index.html"
                if dest not in files:
                    errors.append(f"{path}: missing {dest}")
                elif url.fragment and dest in pages and not pages[dest].find(id=unquote(url.fragment)):
                    errors.append(f"{path}: missing target {link}")
    print(f"Checked {len(pages)} HTML pages and {links} local references.")
    return errors


if __name__ == "__main__":
    problems = check(cutover="--cutover" in sys.argv)
    if problems:
        raise SystemExit("\n".join(problems))
