import json
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import build
from check import check


class BlogTest(unittest.TestCase):
    def test_archive_excerpts(self):
        posts = list(build.read_posts())
        self.assertTrue(any(post["intro"] for post in posts))
        for route in ("blog/index.html", "blog/page/2/index.html"):
            page = build.SITE / route
            html = BeautifulSoup(page.read_text(), "html.parser")
            rows = html.select(".archive article")
            self.assertEqual(len(rows), len(posts))
            for preview in html.select(".excerpt"):
                self.assertNotRegex(preview.text, r"(?i)^(today\b|we['’]re back|we have another)")
            for row, post in zip(rows, posts):
                with self.subTest(route=route, post=post["title"]):
                    excerpts = row.select(".excerpt")
                    if post["external"] and post["preview"]:
                        self.assertEqual(row.select_one(".byline").text, post["publication"])
                        self.assertEqual(len(excerpts), 1)
                        self.assertNotRegex(excerpts[0].text, r"[\[\]]")
                        names = [a.text for a in excerpts[0].select("a")]
                        self.assertEqual(post["author"].replace(" and ", ", ").split(", "), names)
                        continue
                    if not post["intro"]:
                        self.assertEqual([p.text for p in excerpts], [post["excerpt"]] if post["excerpt"] else [])
                        continue
                    self.assertIsNone(row.select_one(".byline"))
                    article = (page.parent / row.select_one("h3 a")["href"]).resolve()
                    body = BeautifulSoup(article.read_text(), "html.parser").select_one(".body")
                    paragraphs = body.find_all("p", recursive=False)
                    originals = [paragraphs[n - 1] for n in post["intro"]]
                    if post["preview"]:
                        self.assertEqual(len(excerpts), 1)
                        self.assertNotRegex(excerpts[0].text, r"[\[\]]")
                    else:
                        self.assertEqual([p.text for p in excerpts], [p.text.strip() for p in originals])
                    self.assertCountEqual([urljoin(page.as_uri(), a["href"]) for a in row.select(".excerpt a")],
                                          [urljoin(article.as_uri(), a["href"]) for p in originals for a in p.select("a")])
            rohith = html.find("a", string="Rohith Kuditipudi")
            self.assertEqual(rohith["href"], "https://web.stanford.edu/~rohithk/")
            self.assertTrue(rohith.parent.text.startswith("Watermarking of language models"))
            part_one = html.find("a", string="Part 1")
            self.assertIn("pac-learning-part-1/index.html", part_one["href"])

    def test_alt_highlights_links(self):
        index = build.SITE / "blog/2021/04/20/alt-highlights-2021/index.html"
        article = BeautifulSoup(index.read_text(), "html.parser")
        links = [urljoin(index.as_uri(), a["href"]) for a in article.select(".body p:last-of-type a")]
        self.assertEqual(len(set(links)), 6)
        highlights = build.SITE / "highlights.html"
        page = BeautifulSoup(highlights.read_text(), "html.parser")
        items = page.select("#articles > li")
        self.assertEqual([urljoin(highlights.as_uri(), li.a["href"]) for li in items], links)
        descriptions = [item.select_one(".excerpt").get_text(strip=True) for item in items]
        self.assertEqual(len(set(descriptions)), 6)
        self.assertTrue(all(descriptions))
        for route in ("blog/index.html", "blog/page/2/index.html"):
            page = build.SITE / route
            html = BeautifulSoup(page.read_text(), "html.parser")
            rows = html.select(".archive article")
            titles = [urljoin(page.as_uri(), row.h3.a["href"]) for row in rows]
            for link, description in zip(links, descriptions):
                self.assertEqual(titles.count(link), 1)
                row = rows[titles.index(link)]
                self.assertEqual(row.select_one(".excerpt").get_text(strip=True), description)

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
            (posts / "archive.json").write_text(json.dumps({key: {"title": "Title", "author": "Guest researcher"}}))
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
                (posts / f"{key}.html").write_text(
                    '{"title":"Title"}\n<p>Test $a_i$.</p><img src="../../../../wp-content/uploads/fig.png">')
                uploads = site / "blog/wp-content/uploads"
                uploads.mkdir(parents=True)
                (uploads / "fig.png").write_bytes(b"test")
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
    def test_custom_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            for path in build.SITE.rglob("*"):
                if path.is_file() and path.suffix != ".html":
                    target = site / path.relative_to(build.SITE)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.touch()
            domain = site / "CNAME"
            domain.write_text("www.let-all.com\n")
            with patch.object(build, "SITE", site):
                build.build()
            self.assertEqual(check(site), [])
            self.assertEqual(domain.read_text(), "www.let-all.com\n")
            # Preview-only paths and noindex must fail even without --cutover.
            home = site / "index.html"
            home.write_text(home.read_text() + '<meta name="robots" content="noindex">'
                            '<a href="/let-all/events.html">Events</a>')
            domain.write_text("www.let-all.com\nexample.com\n")
            errors = check(site)
            self.assertTrue(any("CNAME" in e for e in errors))
            self.assertTrue(any("noindex" in e for e in errors))
            self.assertTrue(any("missing let-all/events.html" in e for e in errors))

    def test_legacy_home_links(self):
        home = BeautifulSoup((build.SITE / "index.html").read_text(), "html.parser")
        self.assertEqual(home.find(id="trainers")["href"], "team.html")
        self.assertIsNotNone(home.find(id="upcomingEventsContainer"))

    def test_direct_navigation(self):
        links = [("Events", "events.html"), ("Community", "community.html"), ("About", "about.html")]
        event_pages = {event["url"] for event in build.read_events()}
        for path in build.SITE.rglob("*.html"):
            route = path.relative_to(build.SITE).as_posix()
            with self.subTest(page=route):
                html = BeautifulSoup(path.read_text(), "html.parser")
                self.assertEqual(len(html.select("main h1")), 1)
                self.assertTrue(html.select_one('meta[name="description"]')["content"].strip())
                brand = html.header.select_one(".logo a")
                self.assertEqual(brand.get_text(strip=True), "Learning Theory Alliance")
                self.assertEqual((path.parent / brand["href"]).resolve(), build.SITE / "index.html")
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

    def test_homepage_links(self):
        home = BeautifulSoup((build.SITE / "index.html").read_text(), "html.parser")
        self.assertEqual(home.select_one("#ways-heading").text, "Explore LeT-All")
        self.assertEqual([(link.h3.text, link["href"]) for link in home.select(".ways a")],
                         [("Events", "events.html"), ("Office Hours", "officehours.html"),
                          ("Blog", "blog/index.html"), ("Podcast", "podcast.html"),
                          ("Resources", "resources.html")])
        for url in ("blog/index.html", "podcast.html"):
            self.assertEqual(len(home.main.find_all("a", href=url)), 1)
        self.assertNotIn("volunteer", home.get_text().lower())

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
            for group in page.select(".row"):
                names = [card.get_text(strip=True) for card in group.select(".member h3 > a")]
                self.assertEqual(names, sorted(names, key=build.surname_key))
            for card in page.select(".member"):
                name = card.h3.a.get_text(strip=True)
                seen.add(name)
                entry = people[name]
                self.assertEqual(card.img["src"], entry["photo"])
                self.assertEqual(card.h3.a["href"], entry["profile"])
                self.assertEqual(card.span.get_text(strip=True), entry["role"])
                if route == "officehours.html":
                    self.assertEqual(card.select_one("a.btn")["href"], entry["booking"])
                else:
                    self.assertIsNone(card.select_one("a.btn"))
        self.assertEqual(seen, set(people))

    def test_team_membership(self):
        team = BeautifulSoup((build.SITE / "team.html").read_text(), "html.parser")
        groups = {group.h2.text: group for group in team.select("#team > .committee")}
        self.assertEqual(list(groups)[-3:], ["Advisory Committee", "Founding Team", "Past Members"])
        current = groups["Mentoring Committee"]
        self.assertIn("Ira Globus-Harris", [a.text for a in current.select("h3 > a")])
        communications = groups["Communications Committee"]
        self.assertIn("Abhishek Shetty", [a.text for a in communications.select("h3 > a")])
        former = groups["Past Members"]
        past = {h.a.text: h.small.get_text(strip=True) for h in former.select("h3")}
        self.assertEqual(len(past), len(former.select("h3")))
        for name in ("Ciara Pike-Burke", "Vatsal Sharan", "Lydia Zakynthinou"):
            self.assertEqual(past[name], "(Mentoring)")
        self.assertEqual(past["Tijana Zrnic"], "(Mentoring and Communications)")
        self.assertTrue(set(past).isdisjoint(a.text for a in team.select(".committee:not(#past-members) h3 > a")))
        credits = former.select('h3 small a[href="colt.html#trainers"]')
        self.assertEqual({link.find_parent("h3").a.text for link in credits}, {"Ramya Korlakai Vinayak", "John Wright"})
        office = BeautifulSoup((build.SITE / "officehours.html").read_text(), "html.parser")
        for name in ("Lydia Zakynthinou", "Tijana Zrnic"):
            self.assertIsNotNone(office.select_one(f'a[aria-label="Book a time with {name}"]'))
        self.assertIsNone(office.select_one('h3 small'))

    def test_public_signup(self):
        home = BeautifulSoup((build.SITE / 'index.html').read_text(), "html.parser")
        self.assertFalse(home.select('a[href$="#mailing-list"]'))
        self.assertEqual([(a["href"], a.get_text(strip=True)) for a in home.select("#hero a")],
                         [("about.html", "Learn more→")])
        community = BeautifulSoup((build.SITE / "community.html").read_text(), "html.parser")
        self.assertIsNotNone(community.select_one('main a[href="about.html#mailing-list"]'))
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
                self.assertIsNone(html.select_one('.event-filters input, article[data-people]'))
                self.assertEqual([a['href'] for a in html.select("article h3 a")],
                                 [base + url for url in urls])
                for row, item in zip(rows, events):
                    self.assertEqual(row.time["datetime"], item["start"])
                    self.assertEqual(row["data-type"], item["category"])
                    self.assertEqual(row.p.text, item["description"])
                    self.assertEqual(row.find_parent("section")["data-year"], str(item["year"]))
                    if item.get("report"):
                        self.assertIsNotNone(row.find("a", href=base + item["report"]))
                    if item.get("schedule"):
                        self.assertIsNotNone(row.find("a", href=base + item["url"] + "#" + item["schedule"]))
                for field, key in (("year", "year"), ("type", "category")):
                    options = html.select(f'select[name="{field}"] option')[1:]
                    self.assertEqual({o.get_text() for o in options}, {str(e[key]) for e in events})

    def test_surname_order(self):
        names = ["Luís Espírito Santo", "Nicolò Cesa-Bianchi", "Anna Chen", "Cristóbal Guzmán",
                 "Daniel Hsu", "Sitan Chen", "Tim van Erven"]
        self.assertEqual(sorted(names, key=build.surname_key),
                         ["Nicolò Cesa-Bianchi", "Anna Chen", "Sitan Chen", "Tim van Erven",
                          "Luís Espírito Santo", "Cristóbal Guzmán", "Daniel Hsu"])

    def test_event_affiliations(self):
        records = json.loads((build.TEMPLATES / "event-affiliations.json").read_text())
        self.assertLessEqual(set(records), {e["url"] for e in build.read_events()})
        for event in build.read_events():
            route = event["url"]
            with self.subTest(event=route):
                page = BeautifulSoup((build.SITE / route).read_text(), "html.parser")
                self.assertEqual(page.h1.get_text(strip=True), event["title"])
                expected = records.get(route, {})
                credited = set()
                for label in page.select(".affiliation"):
                    name = label.find_previous_sibling().get_text(strip=True)
                    self.assertTrue(expected[name].strip())
                    self.assertEqual(label.get_text(strip=True), f"({expected[name]})")
                    credited.add(name)
                self.assertEqual(credited, set(expected))
                for talks in page.select("#schedule .talks"):
                    names = [node.text for node in talks.select(".talk-title .person-name, .talk-title a")]
                    self.assertEqual(names, sorted(names, key=build.surname_key))
                    self.assertEqual(len(names), len(talks.select(".talk-title > .affiliation")))
                    self.assertEqual(len(names), len(talks.find_all("li", recursive=False)))
                for item in page.select(".event-people li"):
                    self.assertEqual(len(item.select(".affiliation")), 1)
                for heading in page.select("#schedule h4, #schedule p"):
                    links = [a for a in heading.select("a") if a.get_text(strip=True) in expected]
                    if heading.name == "h4" or heading.get_text(strip=True).startswith(("Moderator:", "Panelists:")):
                        self.assertEqual(len(links), len(heading.select('a[href^="http"]')))
                        self.assertEqual(len(links), len(heading.select(".affiliation")))
                    if "Discussant:" not in heading.get_text():
                        names = [link.get_text(strip=True) for link in links]
                        self.assertEqual(names, sorted(names, key=build.surname_key))

    def test_event_introductions(self):
        for event in build.read_events():
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                intro = page.select_one("main > .workshop-intro")
                self.assertEqual(intro.h1.text, event["title"])
                self.assertIsNotNone(intro.select_one(".event-return + h1"))
                self.assertIsNone(intro.find("details"))
                self.assertTrue(intro.select_one("h1 + p").get_text(strip=True))
                if not event.get("schedule"):
                    continue
                for anchor in ("schedule", "mentors", "trainers"):
                    self.assertEqual(bool(intro.find("a", href="#" + anchor)), bool(page.find(id=anchor)))
                paragraphs = intro.select("p:not(.event-return)")
                self.assertNotIn(event["description"], [p.get_text(strip=True) for p in paragraphs])
                dates = intro.select("time")
                self.assertEqual(len(dates), 1)
                self.assertEqual(dates[0]["datetime"], event["start"])
                self.assertIn(event["date"], dates[0].text)
                self.assertIn(str(event["year"]), dates[0].text)

    def test_workshop_resources(self):
        records = json.loads((build.TEMPLATES / "event-affiliations.json").read_text())
        routes = {e["title"]: e["url"] for e in build.read_events()}
        page = BeautifulSoup((build.SITE / "resources.html").read_text(), "html.parser")
        workshop_links = [a["href"] for a in page.select("#resources .resource-group h3 a")]
        self.assertEqual(workshop_links, [event["url"] for event in build.read_events()
                                          if event["category"] == "Workshops"])
        for group in page.select("#resources .resource-group"):
            route = routes[group.h3.get_text(strip=True)]
            self.assertEqual(group.h3.a["href"], route)
            program = BeautifulSoup((build.SITE / route).read_text(), "html.parser")
            names = []
            for item in group.select("li"):
                name = item.select_one(".person-name").get_text(strip=True)
                names.append(name)
                self.assertEqual(item.small.get_text(strip=True), f"({records[route][name]})")
                for link in item.select("a"):
                    slot_link = program.select_one('#schedule a[href="' + link["href"] + '"]')
                    self.assertIsNotNone(slot_link, (route, name, link["href"]))
                    self.assertIn(name, slot_link.find_parent(class_="schedule-item").get_text())
            if not names:
                self.assertIsNotNone(group.find("a", href=route + "#schedule"))
            if route == "fall26.html":
                self.assertEqual(len(group.select('li a[href*="youtube.com/watch"]')), 5)
            self.assertEqual(names, sorted(names, key=build.surname_key))

    def test_event_rosters(self):
        for event in build.read_events():
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                for group in page.select(".event-people .roster"):
                    names = [node.get_text(strip=True) for node in group.select(".person-name")]
                    self.assertTrue(names)
                    self.assertEqual(names, sorted(names, key=build.surname_key))
                    for link in group.select(".member"):
                        self.assertTrue(link["href"] and link.img["src"])
                        self.assertEqual(link.get_text(strip=True), link.span.get_text(strip=True))
                        self.assertNotIn(",", link.select_one(".person-name").get_text())
                if event["category"] != "Workshops":
                    continue
                self.assertIsNotNone(page.select_one('.event-return a[href="#schedule"]'))
                self.assertEqual(bool(page.select_one('.event-return a[href="#mentors"]')),
                                 bool(page.select_one('#mentors')))
                self.assertIsNotNone(page.select_one('#course-details + #speakers'))
                self.assertIsNotNone(page.select_one(
                    '#speakers + #schedule, #speakers + #student-speakers + #schedule, #mentors + #schedule'))
                jump = page.select_one('.event-return a[href="#trainers"]')
                self.assertEqual(bool(jump), bool(page.select_one('#trainers')))
                if jump:
                    self.assertIsNotNone(page.select_one('#schedule + #trainers'))
                profiles = [(a.select_one(".person-name").get_text(strip=True), a["href"], a.img["src"])
                            for a in page.select("#speakers .member, #student-speakers .member")]
                self.assertTrue(profiles)
                self.assertEqual(len(profiles), len(set(profiles)))
                scheduled = set()
                for item in page.select("#schedule .schedule-item"):
                    if not item.h4 or "Welcome Remarks" in item.h4.get_text():
                        continue
                    for img in item.select(".speaker img"):
                        name = img["alt"]
                        link = next(a for a in item.select("h4 a, .talk-title a") if a.get_text(strip=True) == name)
                        scheduled.add((name, link["href"], img["src"]))
                self.assertEqual(set(profiles), scheduled)

    def test_event_schedules(self):
        for event in build.read_events():
            if not event.get("schedule"):
                continue
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                schedule = page.find(id=event["schedule"])
                self.assertEqual(schedule.h2.get_text(strip=True), "Event Schedule")
                self.assertIsNone(schedule.select_one(".tab-pane .tab-pane"))
                times = schedule.select(".schedule-time time")
                self.assertTrue(times)
                self.assertEqual(times, schedule.select("time"))
                self.assertEqual(len(times), len(schedule.select(".schedule-item")))
                for slot in times:
                    start = datetime.fromisoformat(slot["datetime"])
                    self.assertTrue(slot.text.startswith(start.strftime("%H:%M")))
                    self.assertRegex(slot.text, r"^\d\d:\d\d(?:–\d\d:\d\d)? [A-Z]+$")
                    self.assertIsNotNone(slot.parent.find_next_sibling(class_="schedule-body"))
                for session in schedule.select(".tab-pane"):
                    starts = [t["datetime"] for t in session.select("time")]
                    self.assertEqual(starts, sorted(starts))
                    self.assertTrue(starts)
                    self.assertEqual(len(session.select(".schedule-date")), 1)
                    heading = session.select_one("h3.schedule-date:first-child")
                    self.assertIsNotNone(heading)
                    self.assertFalse(session.select(".schedule-item .schedule-date"))
                    first, last = (datetime.fromisoformat(starts[i]) for i in (0, -1))
                    self.assertIn(f"{first:%B} {first.day}", heading.text)
                    self.assertTrue(heading.text.endswith(f"{last.day}, {last.year}"))
                    self.assertEqual("–" in heading.text, first.date() != last.date())

    def test_talk_abstracts(self):
        expected = {"alt.html": (2, 2), "alt22.html": (2, 2),
                    "colt.html": (3, 3), "fall23.html": (7, 3)}
        for route, counts in expected.items():
            with self.subTest(event=route):
                page = BeautifulSoup((build.SITE / route).read_text(), "html.parser")
                self.assertNotIn("abstracts at the end", page.get_text().lower())
                panels = page.select("#schedule .tab-pane")
                self.assertEqual(tuple(len(p.select("details.abstract")) for p in panels), counts)
                for abstract in page.select("details.abstract"):
                    self.assertNotIn("open", abstract.attrs)
                    self.assertEqual(abstract.summary.text, "Abstract")
                    self.assertTrue(abstract.select_one(".abstract-body").get_text(strip=True))
                    title = abstract.find_previous_sibling()
                    self.assertIn("talk-title", title["class"])
                    self.assertIsNone(title.find_parent("details"))
                    row = abstract.find_parent(class_="schedule-item")
                    self.assertIsNotNone(row.time)
                    name = title.select_one(".person-name, a") or row.h4.a
                    self.assertIn(name.text, abstract.summary["aria-label"])

    def test_workshop_credits(self):
        for route, anchor, label, count in (("alt", "volunteers", "Session chair", 8),
                                           ("colt", "session-chairs", "Session chair", 8),
                                           ("fall22", "session-chairs", "Session chair", 4),
                                           ("fall23", "activity-leads", "Leads", 7)):
            with self.subTest(event=route):
                page = BeautifulSoup((build.SITE / (route + ".html")).read_text(), "html.parser")
                scheduled = {(a.text, a["href"]) for p in page.select("#schedule p")
                             if p.get_text(strip=True).startswith(label + ":") for a in p.select("a")}
                links = page.select(f"#trainers #{anchor} + .volunteer-list a")
                self.assertEqual(count, len(links))
                self.assertEqual(scheduled, {(a.text, a["href"]) for a in links})
                self.assertEqual([a.text for a in links], sorted((a.text for a in links), key=build.surname_key))

    def test_alt_workshop_roles(self):
        page = BeautifulSoup((build.SITE / "alt.html").read_text(), "html.parser")
        self.assertEqual(page.select_one("#speakers h2").text, "Invited Speakers")
        self.assertEqual(page.select_one("#speakers + #student-speakers h2").text,
                         "Student and Postdoc Speakers")
        presenters = [n.text for n in page.select("#student-speakers .person-name")]
        self.assertEqual(presenters, ["Ainesh Bakshi", "Marco Carmosino", "Emily Diana", "Mingda Qiao"])
        self.assertCountEqual(presenters, [h.select("a")[-1].text for h in page.select("#schedule h4")
                                           if "Talk Dissection" in h.text])
        self.assertEqual([n.text for n in page.select("#trainers h2 + ul .person-name")],
                         ["Surbhi Goel", "Nika Haghtalab", "Ellen Vitercik"])
        self.assertEqual([n.text for n in page.select("#social-committee + ul .person-name")],
                         ["Sumegha Garg", "Suriya Gunasekar", "Thodoris Lykouris"])
        self.assertEqual(len(page.select("#social-committee + ul a img")), 3)

    def test_student_speakers(self):
        page = BeautifulSoup((build.SITE / "fall23.html").read_text(), "html.parser")
        self.assertEqual(page.select_one("#speakers h2").text, "Invited Speakers")
        self.assertEqual(page.select_one("#speakers + #student-speakers h2").text, "Student Speakers")
        names = []
        for link in page.select("#student-speakers a"):
            name = link.get_text(strip=True)
            names.append(name)
            talk = page.find("details", id=link["href"].removeprefix("#"))
            self.assertEqual(talk.find_parent("li").select_one(".person-name").text, name)
        self.assertEqual(len(names), 10)
        self.assertEqual(names, sorted(set(names), key=build.surname_key))
        self.assertFalse(set(names) & {n.text for n in page.select("#speakers .person-name")})

    def test_workshop_mentors(self):
        for workshop, count in (("fall22", 27), ("fall23", 30), ("fall26", 16),
                                ("spring24", 10), ("fall25", 17)):
            with self.subTest(workshop=workshop):
                page = BeautifulSoup((build.SITE / (workshop + ".html")).read_text(), "html.parser")
                self.assertEqual(len(page.select(".mentor-list")), 1)
                self.assertEqual(page.select_one("#speakers ~ #mentors > h2").text, "Mentors")
                names = [a.get_text(strip=True) for a in page.select("#mentors .mentor-list a")]
                self.assertEqual(len(names), count)
                self.assertEqual(len(set(names)), count)
                self.assertNotIn("Mentors:", page.select_one("#schedule").get_text())
                if workshop in ("fall22", "fall23", "fall26"):
                    groups = page.select("#schedule .session-mentors")
                    self.assertEqual(len(groups), 2)
                    self.assertCountEqual([a.text for group in groups for a in group.select("a")], names)
                    for number, group in enumerate(groups, 1):
                        self.assertEqual(group.find_parent(class_="tab-pane")["id"], f"day-{number}")
                        self.assertEqual(group.summary.text, f"Session {number} mentors")
                if workshop == "fall26":
                    self.assertIn("Surbhi Goel", names)
                    self.assertIn("Omer Reingold", names)

    def test_volunteer_links(self):
        for workshop, count in (("alt", 8), ("fall23", 9), ("fall25", 2)):
            with self.subTest(workshop=workshop):
                page = BeautifulSoup((build.SITE / (workshop + ".html")).read_text(), "html.parser")
                heading = "Volunteer Session Chairs" if workshop == "alt" else "Volunteers"
                self.assertEqual(page.select_one("#trainers #volunteers").text, heading)
                credits = page.select_one("#volunteers + .volunteer-list")
                links = credits.select("a")
                names = [link.get_text(strip=True) for link in links]
                self.assertEqual(len(links), count)
                self.assertEqual(len({link["href"] for link in links}), count)
                self.assertEqual(names, sorted(set(names), key=build.surname_key))
                self.assertEqual(credits.get_text(strip=False).strip(), ", ".join(names))
                for link in links:
                    self.assertRegex(link["href"], r"^https://[^/\s]+")

    def test_mentor_links(self):
        profiles = json.loads((build.TEMPLATES / "mentor-links.json").read_text())
        people = json.loads((build.TEMPLATES / "people.json").read_text())
        self.assertFalse(profiles.keys() & people.keys())
        profiles.update({name: entry["profile"] for name, entry in people.items()})
        for event in build.read_events():
            with self.subTest(event=event["url"]):
                page = BeautifulSoup((build.SITE / event["url"]).read_text(), "html.parser")
                for link in page.select('main a[href^="http"]'):
                    name = (link.select_one(".person-name") or link).get_text(strip=True)
                    if name in profiles:
                        self.assertEqual(link["href"], profiles[name], name)
                for roster in page.select(".mentor-list"):
                    self.assertEqual(page.select_one("#mentors > h2").text, "Mentors")
                    if event["category"] != "Workshops":
                        self.assertIsNotNone(page.select_one('#schedule a[href="#mentors"]'))
                    names = []
                    for item in roster.select("li"):
                        name = (item.select_one(".person-name") or item.a).get_text(strip=True)
                        names.append(name)
                        self.assertEqual(item.a["href"], profiles[name])
                        self.assertRegex(item.a["href"], r"^https://[^/\s]+")
                        if event["url"] in ("eurips25.html", "neurips25.html"):
                            self.assertIsNotNone(item.a.img)
                    self.assertTrue(names)
                    self.assertEqual(names, sorted(set(names), key=build.surname_key))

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
