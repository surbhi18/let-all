import gzip
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from import_wordpress import convert


def item(slug, body, state="publish", password="", kind="post"):
    return f"""<item>
      <link>https://www.let-all.com/blog/2024/05/06/{slug}/</link>
      <title>Learning &amp; theory</title>
      <wp:post_type>{kind}</wp:post_type><wp:status>{state}</wp:status>
      <wp:post_password>{password}</wp:post_password>
      <content:encoded><![CDATA[{body}]]></content:encoded>
      <wp:comment><wp:comment_author_email>private@example.com</wp:comment_author_email></wp:comment>
    </item>"""


class WordPressTest(unittest.TestCase):
    def test_sql(self):
        sql = r"""CREATE TABLE `prefix_posts` (
  `ID` bigint(20) unsigned NOT NULL,
  `post_name` varchar(200) NOT NULL,
  `post_title` text NOT NULL,
  `post_date` datetime NOT NULL,
  `post_content` longtext NOT NULL,
  `post_type` varchar(20) NOT NULL,
  `post_status` varchar(20) NOT NULL,
  `post_password` varchar(255) NOT NULL,
  PRIMARY KEY (`ID`)
) ENGINE=InnoDB;
INSERT INTO `other_posts` VALUES (0,'unrelated');
INSERT INTO `prefix_posts` VALUES (1,'post-1','What\'s (new), today?','2024-05-06 13:45:00','A ),( $\\le$.\n\nB<script>bad()</script>','post','publish',''),(2,'post-1','x','2024-05-06 00:00:00','secret','post','publish','pwd'),(3,'post-1','x','2024-05-06 00:00:00','secret','post','draft',''),(4,'post-1','x','2024-05-06 00:00:00','secret','page','publish',''),(5,'other','x','2024-05-06 00:00:00','secret','post','publish','');
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            posts = root / "posts"
            posts.mkdir()
            (posts / "archive.json").write_text('{"2024-05-06-post-1": []}')
            backup = root / "backup.sql"
            backup.write_text(sql)
            for table in (None, "wrong_posts", "prefix_users"):
                with self.assertRaises(ValueError):
                    convert(backup, root=root, table=table)
            for malformed in [sql.replace("post_password", "unknown"), sql.rstrip()[:-1]]:
                backup.write_text(malformed)
                with self.assertRaises(ValueError):
                    convert(backup, root=root, table="prefix_posts")
            self.assertEqual(list(posts.glob("*.html")), [])
            backup.write_text(sql)
            gz = root / "backup.sql.gz"
            gz.write_bytes(gzip.compress(sql.encode()))
            for source in (backup, gz):
                self.assertEqual(convert(source, root=root, table="prefix_posts"), 1)
            self.assertEqual((posts / "2024-05-06-post-1.html").read_text(),
                             '{"title": "What\'s (new), today?"}\n<p>A ),( $\\le$.</p>\n<p>B</p>\n')

    def test_cpanel_footnotes_and_math(self):
        sql = r"""CREATE TABLE `wp_posts` (
  `ID` int,
  `post_name` text,
  `post_title` text,
  `post_date` datetime,
  `post_content` text,
  `post_type` text,
  `post_status` text,
  `post_password` text
);
INSERT INTO `wp_posts` (`ID`, `post_name`, `post_title`, `post_date`, `post_content`, `post_type`, `post_status`, `post_password`) VALUES (1,'a','A','2024-01-02 00:00:00','<p>$latex \\text{A \\ensuremath{h}.}&amp;fg=000000$<sup data-fn="abc"><a href="#abc" id="abc-link">1</a></sup></p><!-- wp:footnotes /-->','post','publish','');
INSERT INTO `wp_postmeta` (`meta_id`, `post_id`, `meta_key`, `meta_value`) VALUES (1,1,'other','private'),(2,2,'footnotes','private'),(3,1,'footnotes','[{"id":"abc","content":"Examples $latex x\\\\\\\\y$"},{"id":"def","content":"private"}]');
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            posts = root / "posts"
            posts.mkdir()
            (posts / "archive.json").write_text('{"2024-01-02-a": []}')
            backup = root / "backup.sql"
            backup.write_text(sql)
            self.assertEqual(convert(backup, root=root, table="wp_posts"), 1)
            article = (posts / "2024-01-02-a.html").read_text()
            self.assertIn(r"$\text{A }h\text{.}$", article)
            self.assertIn(r'<li id="abc">Examples $\begin{gathered}x\\y\end{gathered}$', article)
            self.assertNotIn("private", article)
            backup.write_text(sql.replace("`ID`, `post_name`", "`post_name`, `ID`"))
            with self.assertRaises(ValueError):
                convert(backup, root=root, table="wp_posts")

    def test_import(self):
        body = r"""First $a_i \le b$.

Second <em>paragraph</em>.

If $a<b$, use [latex]a^2[/latex].
<!-- wp:paragraph --><p><a href="https://let-all.com/blog/2024/05/06/post-1/#fig">Figure</a></p>
<figure id="fig"><img onerror="bad()" src="https://i0.wp.com/www.let-all.com/blog/wp-content/uploads/2024/image.jpg?w=960"></figure>
<script type="math/tex; mode=display">x^2</script>
<script>bad()</script><a href="javascript:bad()">unsafe</a>
<img src="/blog/wp-content/uploads/missing.png">
<img src="/blog/wp-content/uploads/%2e%2e/private.jpg">
<img src="/blog/wp-content/uploads/linked.jpg">"""
        items = [item("post-1", body), item("draft", "private", "draft"),
                 item("secret", "private", password="pwd"), item("page", "private", kind="page")]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xml = root / "export.xml"
            xml.write_text('<rss xmlns:wp="http://wordpress.org/export/1.2/" '
                           'xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
                           + "".join(items) + "</channel></rss>")
            uploads = root / "uploads"
            (uploads / "2024").mkdir(parents=True)
            (uploads / "2024/image.jpg").write_bytes(b"image")
            (root / "private.jpg").write_bytes(b"private")
            (uploads / "linked.jpg").symlink_to(root / "private.jpg")
            errors = io.StringIO()
            with redirect_stderr(errors):
                self.assertEqual(convert(xml, uploads, root), 1)
                self.assertEqual(convert(xml, uploads, root), 1)
            src = root / "posts/2024-05-06-post-1.html"
            header, article = src.read_text().split("\n", 1)
            self.assertEqual(json.loads(header), {"title": "Learning & theory"})
            for expected in (r"<p>First $a_i \le b$.</p>", "<p>Second <em>paragraph</em>.</p>",
                             "If $a&lt;b$, use $a^2$.",
                             "../../../../2024/05/06/post-1/index.html#fig", "$$x^2$$", "<figure",
                             "../../../../wp-content/uploads/2024/image.jpg"):
                self.assertIn(expected, article)
            for removed in ("private", "bad()", "script", "wp:paragraph", "onerror", "i0.wp.com"):
                self.assertNotIn(removed, article)
            self.assertIn("missing.png", errors.getvalue())
            self.assertEqual([p.relative_to(root).as_posix() for p in (root / "docs").rglob("*") if p.is_file()],
                             ["docs/blog/wp-content/uploads/2024/image.jpg"])
            src.write_text("manual edit")
            with self.assertRaises(FileExistsError):
                convert(xml, uploads, root)


if __name__ == "__main__":
    unittest.main()
