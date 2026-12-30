import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
            with patch.object(build, "SITE", site), patch.object(build, "POSTS", posts):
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


if __name__ == "__main__":
    unittest.main()
