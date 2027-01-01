"""Render a static preview or the full archive. No server is needed to view docs/."""
import argparse
import hashlib
import json
import re
import subprocess
import unicodedata
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs"
POSTS = ROOT / "posts"
TEMPLATES = ROOT / "templates"
BLOG = "https://www.let-all.com/blog/"
env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                  undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)


SURNAME_OVERRIDES = {"Luís Espírito Santo": "Espírito Santo"}


def surname_key(name):
    """Sort without changing the spelling or accents of the displayed name."""
    surname = SURNAME_OVERRIDES.get(name, name.rsplit(" ", 1)[-1])
    return "".join(c for c in unicodedata.normalize("NFD", (surname + " " + name).casefold())
                   if not unicodedata.combining(c))


env.filters["by_surname"] = lambda names: sorted(names, key=surname_key)


def schedule_date(start, day):
    """Session numbers and calendar days differ for workshops running past midnight."""
    return date.fromisoformat(start) + timedelta(days=day - 1)


env.filters["schedule_date"] = schedule_date


def intro_paragraphs(post, base, profiles):
    """Resolve links from the original introduction or the guest authors' profiles."""
    article = BeautifulSoup(post["body"] or "", "html.parser")
    paragraphs = article.find_all("p", recursive=False)
    links = profiles if post["external"] else {}
    for number in post["intro"]:
        if not 1 <= number <= len(paragraphs):
            raise ValueError(f"Missing paragraph {number} in {post['path']}")
        paragraph = paragraphs[number - 1]
        for link in paragraph.select("a[href]"):
            target = urljoin("/" + post["href"], link["href"])
            if target.startswith("/"):
                link["href"] = base + target.lstrip("/")
            links[escape(link.get_text(strip=True))] = link["href"]
        if not post["preview"]:
            yield paragraph.decode_contents().strip()

    if post["preview"]:
        # Editorial trims can reuse [name] or relabel a link with [Part 1][here].
        def reference(match):
            label, source = match.groups()
            href = links.get(source or label)
            if not href:
                raise ValueError(f"Missing introduction link {match[0]} in {post['path']}")
            return f'<a href="{escape(href)}">{label}</a>'

        yield re.sub(r"\[([^\[\]]+)\](?:\[([^\[\]]+)\])?", reference, escape(post["preview"]))


env.filters["intro_paragraphs"] = intro_paragraphs


def read_posts():
    """Keep external links for posts we haven't imported yet."""
    archive = json.loads((POSTS / "archive.json").read_text())
    sources = {}
    for path in POSTS.iterdir():
        if path.suffix in (".html", ".md"):
            if path.stem in sources:
                raise ValueError(f"Duplicate post: {path.stem}")
            sources[path.stem] = path
    for key in sorted(archive.keys() | sources.keys(), reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-zA-Z0-9_-]+", key):
            raise ValueError(f"Expected YYYY-MM-DD-slug: {key}")
        day = date.fromisoformat(key[:10])
        url = day.strftime("%Y/%m/%d/") + key[11:] + "/"
        entry = archive.get(key, {})
        title = entry.get("title", "")
        author = entry.get("author", "")
        intro = entry.get("intro", [])
        excerpt = ""
        external = entry.get("url")
        body = None
        if key in sources:
            if external:
                raise ValueError(f"Post has both a local source and an external URL: {key}")
            path = sources[key]
            first, _, body = path.read_text().partition("\n")
            data = json.loads(first)
            title = data["title"]
            author = data.get("author") or author
            intro = data.get("intro", intro)
            excerpt = data.get("excerpt", "")
            if not title.strip() or not body.strip():
                raise ValueError(f"Missing title or body in {path}")
            if path.suffix == ".md":
                body = subprocess.run(
                    ["pandoc", "--from=markdown+tex_math_dollars", "--to=html5", "--mathjax", "--wrap=none"],
                    text=True, input=body, stdout=subprocess.PIPE, check=True).stdout
        if body:
            body = body.replace("<img ", '<img loading="lazy" decoding="async" ')
        yield dict(title=title, author=author, excerpt=excerpt, intro=intro if body else [],
                   preview=entry.get("preview"),
                   day=day, path=url, body=body, external=external,
                   series=entry.get("series"), publication=entry.get("publication"),
                   href="blog/" + url + "index.html" if body else external or BLOG + url)


def render(destination, template, **context):
    path = SITE / destination
    prefix = "../" * len(Path(destination).parent.parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    html = env.get_template(template).render(base=prefix, current=destination, **context)
    path.write_text(html + "\n", encoding="utf-8")


def read_events():
    """Sort workshop pages once for the archive and homepage."""
    events = json.loads((TEMPLATES / "events.json").read_text())
    urls = set()
    for item in events:
        if not all(item.get(k) for k in ("title", "url", "start", "date", "category", "description")):
            raise ValueError(f"Incomplete event listing: {item}")
        if item["year"] != date.fromisoformat(item["start"]).year:
            raise ValueError(f"Year mismatch: {item['url']}")
        if item["url"] in urls:
            raise ValueError(f"Duplicate event: {item['url']}")
        urls.add(item["url"])
    return sorted(events, key=lambda item: item["start"], reverse=True)


def asset_urls(site):
    """Give returning visitors a new URL only when a stylesheet or script changes."""
    urls = {}
    for pattern in ("assets/css/*.css", "assets/js/*.js"):
        for path in site.glob(pattern):
            version = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
            urls[path.name] = f"{path.relative_to(site).as_posix()}?v={version}"
    return urls


def build(require_complete=False, production=False):
    # Once Pages has a custom domain, routine rebuilds must stay indexable.
    production = production or (SITE / "CNAME").is_file()
    posts = list(read_posts())
    missing = [p for p in posts if p["body"] is None and not p["external"]]
    if (require_complete or production) and missing:
        raise SystemExit("Missing post bodies:\n" + "\n".join(p["path"] for p in missing))
    events = read_events()
    today = date.today().isoformat()
    events_by_url = {event["url"]: event for event in events}
    people = json.loads((TEMPLATES / "people.json").read_text())
    affiliations = json.loads((TEMPLATES / "event-affiliations.json").read_text())
    mentor_links = json.loads((TEMPLATES / "mentor-links.json").read_text())
    mentor_links.update({name: entry["profile"] for name, entry in people.items()})
    env.globals.update(events=events, people=people, mentor_links=mentor_links,
                       alt_highlights=[p for p in reversed(posts) if p["series"] == "ALT Highlights"],
                       events_by_url=events_by_url, event_affiliations=affiliations,
                       today=today, assets=asset_urls(SITE),
                       recent=[event for event in events if event["start"] < today],
                       upcoming=[event for event in reversed(events) if event["start"] >= today],
                       math=False, preview=not production, section="", description="")
    for source in sorted((TEMPLATES / "pages").glob("*.html")):
        render(source.name, "pages/" + source.name, event=events_by_url.get(source.name),
               affiliations=affiliations.get(source.name, {}))
    # Keep legacy mission links and support both forms of top-level URLs.
    render("about/index.html", "pages/about.html")
    render("community/index.html", "pages/community.html")
    render("podcast/index.html", "pages/podcast.html")
    for destination in ("events.html", "events/index.html"):
        render(destination, "events.html", title="Events", section="Events")
    for destination in ("blog/index.html", "blog/page/2/index.html"):
        render(destination, "blog.html", title="Blog", section="Blog", posts=posts)
    for post in posts:
        if post["body"] is not None:
            render("blog/" + post["path"] + "index.html", "post.html",
                   title=post["title"], section="Blog", post=post,
                   math=any(token in post["body"] for token in ("$", r"\(", r"\[")))
    print(f"Blog: {len(posts)} entries, {sum(bool(p['body']) for p in posts)} local articles, "
          f"{sum(bool(p['external']) for p in posts)} guest links, {len(missing)} awaiting import.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-complete", action="store_true",
                        help="Fail if any listed WordPress article is still external")
    parser.add_argument("--production", action="store_true",
                        help="Allow indexing after domain cutover")
    build(**vars(parser.parse_args()))
