import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import build
from check import check
from import_wordpress import convert
from test_import_wordpress import item


class BlogTest(unittest.TestCase):
    def test_blog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / "docs"
            posts = root / "posts"
            posts.mkdir()
            # Build with placeholders for public assets rather than duplicating the PDFs.
            for path in (build.SITE / 'assets').rglob('*'):
                if path.is_file():
                    target = site / path.relative_to(build.SITE)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.touch()
            key = "2024-05-06-post-1"
            (posts / "archive.json").write_text(json.dumps({key: ["Title", "Guest researcher"]}))
            # A one-post test archive has no reports about real workshops.
            events = build.read_events()
            for event in events:
                event.pop("report", None)
            with patch.object(build, "SITE", site), patch.object(build, "POSTS", posts), \
                    patch.object(build, "read_events", return_value=events):
                build.build()
                self.assertIn('href="https://www.let-all.com/blog/2024/05/06/post-1/"',
                              (site / "blog/index.html").read_text())
                with self.assertRaises(SystemExit):
                    build.build(require_complete=True)
                xml = root / "export.xml"
                xml.write_text('<rss xmlns:wp="http://wordpress.org/export/1.2/" '
                               'xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
                               + item("post-1", r'<p>Test $a_i$.</p><img src="/blog/wp-content/uploads/fig.png">')
                               + '</channel></rss>')
                uploads = root / "uploads"
                uploads.mkdir()
                (uploads / "fig.png").write_bytes(b"test")
                self.assertEqual(convert(xml, uploads, root), 1)
                if shutil.which("pandoc"):
                    (posts / "2026-01-01-new.md").write_text(
                        '{"title":"Another post","author":"Group A"}\n\nTesting $x_1$ and **bold text**.\n')
                build.build(require_complete=True)
                post = site / "blog/2024/05/06/post-1/index.html"
                self.assertIn("Guest researcher", post.read_text())
                self.assertIn("$a_i$", post.read_text())
                self.assertIn("mathjax", post.read_text())
                html = BeautifulSoup((site / "blog/index.html").read_text(), "html.parser")
                self.assertIsNotNone(html.find("a", href="../blog/2024/05/06/post-1/index.html"))
                if shutil.which("pandoc"):
                    new = (site / "blog/2026/01/01/new/index.html").read_text()
                    self.assertIn("<strong>bold text</strong>", new)
                    self.assertIn(r"\(x_1\)", new)
                self.assertEqual(check(site), [])


class LinkTest(unittest.TestCase):
    def test_direct_navigation(self):
        links = [("Events", "events.html"), ("Community", "community.html"), ("About", "about.html")]
        event_pages = {event["url"] for event in build.read_events()}
        for path in build.SITE.rglob("*.html"):
            route = path.relative_to(build.SITE).as_posix()
            with self.subTest(page=route):
                html = BeautifulSoup(path.read_text(), "html.parser")
                self.assertIsNone(html.header.select_one("details, summary, button"))
                self.assertEqual([(a.get_text(strip=True), (path.parent / a["href"]).resolve())
                                  for a in html.nav.find_all("a", recursive=False)],
                                 [(name, build.SITE / url) for name, url in links])
                active = [a.get_text(strip=True) for a in html.nav.select("[aria-current]")]
                if route == "index.html":
                    self.assertEqual(active, [])
                elif route in event_pages or route in ("events.html", "events/index.html"):
                    self.assertEqual(active, ["Events"])
                elif route in ("about.html", "about/index.html", "mission.html", "team.html",
                               "code.html", "contact.html"):
                    self.assertEqual(active, ["About"])
                else:
                    self.assertEqual(active, ["Community"])
                if html.select_one(".archive"):
                    self.assertIsNotNone(html.select_one(".archive > h1 + section.year"))

    def test_community_destinations(self):
        destinations = [
            ("Blog", "blog/index.html"), ("Podcast", "podcast.html"),
            ("YouTube", "https://www.youtube.com/channel/UCmnK1ldb-bPklZtswxMbiQA"),
            ("Resources", "resources.html"), ("Office Hours", "officehours.html")
        ]
        for route in ("community.html", "community/index.html"):
            path = build.SITE / route
            page = BeautifulSoup(path.read_text(), "html.parser")
            self.assertEqual([(a.h2.get_text(strip=True), urljoin(path.as_uri(), a["href"]))
                              for a in page.select(".community-links a")],
                             [(name, urljoin(build.SITE.as_uri() + "/", url))
                              for name, url in destinations])

    def test_section_headings(self):
        for route in ("events.html", "community.html", "about.html",
                      "events/index.html", "community/index.html", "about/index.html"):
            with self.subTest(route=route):
                page = BeautifulSoup((build.SITE / route).read_text(), "html.parser")
                self.assertIsNotNone(page.select_one("main .breadcrumbs .container h1"))
                self.assertIsNotNone(page.select_one(".breadcrumbs .page-links a"))
                self.assertEqual(len(page.select("h1")), 1)

    def test_about_destinations(self):
        contact = BeautifulSoup((build.SITE / "contact.html").read_text(), "html.parser")
        for route in ("about.html", "about/index.html", "mission.html"):
            with self.subTest(route=route):
                path = build.SITE / route
                page = BeautifulSoup(path.read_text(), "html.parser")
                self.assertIn("Our mission is to develop", page.main.get_text())
                self.assertEqual([urljoin(path.as_uri(), a["href"]) for a in page.select(".page-links a")],
                                 [(build.SITE / "team.html").as_uri(), (build.SITE / "code.html").as_uri(),
                                  path.as_uri() + "#contact"])
                self.assertEqual(page.find(id="contact"), contact.find(id="contact"))
        policy = BeautifulSoup((build.SITE / "code.html").read_text(), "html.parser")
        self.assertIsNotNone(policy.select_one('.page-links a[href="#tab-4"]'))
        self.assertIsNotNone(policy.select_one('#tab-4 a[href^="mailto:"]'))

    def test_asset_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            css = site / 'assets/css/style.css'
            js = site / 'assets/js/main.js'
            for path in (css, js):
                path.parent.mkdir(parents=True)
                path.touch()
            original = build.asset_urls(site)
            self.assertEqual(original, build.asset_urls(site))
            css.write_text('body { color: black }')
            updated = build.asset_urls(site)
            self.assertTrue(updated['style.css'].startswith('assets/css/style.css?v='))
            self.assertNotEqual(original['style.css'], updated['style.css'])
            self.assertEqual(original['main.js'], updated['main.js'])

    def test_current_profiles(self):
        people = json.loads((build.TEMPLATES / "people.json").read_text())
        seen = set()
        for route in ("team.html", "officehours.html"):
            page = BeautifulSoup((build.SITE / route).read_text(), "html.parser")
            for card in page.select(".member"):
                name = card.h4.get_text(strip=True)
                seen.add(name)
                entry = people[name]
                self.assertEqual(card.img["src"], entry["photo"])
                self.assertEqual(card.h4.a["href"], entry["profile"])
                self.assertEqual(card.span.get_text(strip=True), entry["role"])
                if route == "officehours.html":
                    self.assertEqual(card.select_one("a.btn")["href"], entry["booking"])
                else:
                    self.assertIsNone(card.select_one("a.btn"))
        self.assertEqual(seen, set(people))

    def test_public_signup(self):
        home = BeautifulSoup((build.SITE / 'index.html').read_text(), "html.parser")
        signup = home.find("a", string="Join the mailing list")
        self.assertEqual(signup["href"], "about.html#mailing-list")
        page = BeautifulSoup((build.SITE / "about.html").read_text(), "html.parser")
        instructions = page.find(id="mailing-list").find_parent("section")
        self.assertIsNotNone(instructions.find("a", href="mailto:let-all+subscribe@googlegroups.com"))
        self.assertIsNotNone(instructions.find("a", href="https://groups.google.com/g/let-all/about"))

    def test_unusable_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            page = site / "index.html"
            html = ('<title>Home</title><nav id="navigation"><a href="#main">Home</a></nav>'
                    '<h1 id="main">Home</h1><footer></footer>')
            page.write_text(html + '<a href="index.html" aria-label="Top"></a>')
            self.assertEqual(check(site), [])
            for link, problem in [
                ('<a href="">Host</a>', 'empty href'),
                ('<a href="#">Sign up</a>', 'empty href'),
                ('<a href="#main"></a>', 'unnamed link'),
                ('<a href="#gone">Schedule</a>', 'missing target'),
                ('<button aria-controls="gone">Menu</button>', 'missing ID'),
                ('<a href="mailto:">Contact</a>', 'invalid email'),
            ]:
                with self.subTest(link=link):
                    page.write_text(html + link)
                    self.assertIn(problem, " ".join(check(site)))


class EventTest(unittest.TestCase):
    def test_archive(self):
        events = build.read_events()
        urls = [e["url"] for e in events]
        self.assertEqual([e['start'] for e in events], sorted((e['start'] for e in events), reverse=True))
        for directory in ("", "events/"):
            with self.subTest(directory=directory):
                base = "../" if directory else ""
                path = "events/index.html" if directory else "events.html"
                html = BeautifulSoup((build.SITE / path).read_text(), "html.parser")
                rows = html.select(".event-list article")
                self.assertEqual([a['href'] for a in html.select("article h3 a")],
                                 [base + url for url in urls])
                for row, item in zip(rows, events):
                    self.assertEqual(row.time["datetime"], item["start"])
                    self.assertEqual(row["data-type"], item["category"])
                    self.assertEqual(row.find_parent("section")["data-year"], str(item["year"]))
                    if item.get("report"):
                        self.assertIsNotNone(row.find("a", href=base + item["report"]))
                    if item.get("schedule"):
                        self.assertIsNotNone(row.find("a", href=base + item["url"] + "#" + item["schedule"]))
                for field, key in (("year", "year"), ("type", "category")):
                    options = html.select(f'select[name="{field}"] option')[1:]
                    self.assertEqual({o.get_text() for o in options}, {str(e[key]) for e in events})

    def test_event_rosters(self):
        for event in build.read_events():
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                for group in page.select("section[id^=trainers], #speakers"):
                    self.assertTrue(group.select(".roster .member"))
                    for link in group.select(".roster .member"):
                        self.assertTrue(link["href"] and link.img["src"])
                        self.assertEqual(link.get_text(strip=True), link.span.get_text(strip=True))
                        self.assertNotIn(",", link.get_text())
                if event["category"] != "Workshops":
                    continue
                self.assertIsNotNone(page.select_one('.event-return a[href="#schedule"]'))
                self.assertIsNotNone(page.select_one('#course-details + #speakers + #schedule'))
                jump = page.select_one('.event-return a[href="#trainers"]')
                self.assertEqual(bool(jump), bool(page.select_one('#trainers')))
                if jump:
                    self.assertIsNotNone(page.select_one('#schedule + #trainers'))
                profiles = [(a.get_text(strip=True), a["href"], a.img["src"])
                            for a in page.select("#speakers .member")]
                self.assertTrue(profiles)
                self.assertEqual(len(profiles), len(set(profiles)))
                scheduled = set()
                for item in page.select("#schedule .schedule-item"):
                    if not item.h4 or "Welcome Remarks" in item.h4.get_text():
                        continue
                    for img in item.select(".speaker img"):
                        name = img["alt"]
                        link = next(a for a in item.select("h4 a") if a.get_text(strip=True) == name)
                        scheduled.add((name, link["href"], img["src"]))
                self.assertEqual(set(profiles), scheduled)

    def test_workshop_mentors(self):
        for workshop, count in (("fall22", 27), ("fall23", 30), ("fall26", 16),
                                ("spring24", 10), ("fall25", 17)):
            with self.subTest(workshop=workshop):
                page = BeautifulSoup((build.SITE / (workshop + ".html")).read_text(), "html.parser")
                self.assertEqual(len(page.select(".mentor-list")), 1)
                line = page.select_one("#speakers .roster + p.mentor-list")
                self.assertEqual(line.strong.text, "Mentors")
                names = [a.get_text(strip=True) for a in line.select("a")]
                self.assertEqual(names, sorted(names, key=str.lower))
                self.assertEqual(line.get_text(strip=False).strip(), "Mentors " + ", ".join(names))
                self.assertEqual(len(names), count)
                self.assertEqual(len(set(names)), count)
                self.assertNotIn("Mentors:", page.select_one("#schedule").get_text())
                if workshop == "fall26":
                    self.assertIn("Surbhi Goel", names)
                    self.assertIn("Omer Reingold", names)
                if workshop in ("fall23", "fall25"):
                    self.assertEqual(page.select_one("#trainers h3").text, "Volunteers")
                    self.assertTrue(page.select_one("#trainers h3 + p").get_text(strip=True))

    def test_mentor_links(self):
        profiles = json.loads((build.TEMPLATES / "mentor-links.json").read_text())
        people = json.loads((build.TEMPLATES / "people.json").read_text())
        profiles.update({name: entry["profile"] for name, entry in people.items()})
        for event in build.read_events():
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                for line in page.select(".mentor-list, #schedule p"):
                    if not line.get_text().strip().startswith(("Mentors ", "Mentors:")):
                        continue
                    links = line.find_all("a")
                    names = [a.get_text(strip=True) for a in links]
                    self.assertTrue(names)
                    credit = line.get_text().strip().removeprefix("Mentors").lstrip(": ").rstrip(".")
                    self.assertEqual(credit, ", ".join(names))
                    for name, link in zip(names, links):
                        self.assertEqual(link["href"], profiles[name])
                        self.assertRegex(link["href"], r"^https://[^/\s]+")

    def test_back_to_archive(self):
        for event in build.read_events():
            page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
            self.assertIsNotNone(page.select_one('main a[href="events.html"]'), event["url"])
            self.assertEqual("Past event" in page.main.get_text(),
                             event["start"] < build.date.today().isoformat())

    def test_event_navigation(self):
        home = BeautifulSoup((build.SITE / "index.html").read_text(), "html.parser")
        self.assertEqual([a['href'] for a in home.select(".latest-list a")],
                         [e["url"] for e in build.read_events() if e["start"] < build.date.today().isoformat()][:3])
        self.assertIsNotNone(home.select_one('.latest-events a[href="events.html"]'))


if __name__ == "__main__":
    unittest.main()
