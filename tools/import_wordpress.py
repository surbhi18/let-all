"""Convert local WordPress XML or a cPanel SQL backup to LeT-All articles offline."""

import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

import bleach
from bs4 import BeautifulSoup, Comment
from defusedxml import ElementTree

from cpanel import read_posts


ROOT = Path(__file__).resolve().parents[1]
HOSTS = {"let-all.com", "www.let-all.com"}
PERMALINK = re.compile(r"/blog/(\d{4}/\d{2}/\d{2})/([A-Za-z0-9_-]+)/?")
UPLOADS = "/blog/wp-content/uploads/"
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".mp4", ".webm", ".pdf"}
BLOCKS = "p h1 h2 h3 h4 h5 h6 div hr blockquote ul ol li pre figure figcaption table thead tbody tfoot tr th td dl dd dt video"
TAGS = (BLOCKS + " a br span em strong b i s u sup sub small mark code kbd cite img source").split()
ATTRS = {
    "*": ["id", "class", "title"], "a": ["href"], "img": ["src", "alt", "width", "height"],
    "ol": ["start"], "td": ["colspan", "rowspan"], "th": ["colspan", "rowspan"],
    "video": ["src", "poster", "controls"], "source": ["src", "type"],
}


def copy_media(name, uploads, output, warnings):
    """Copy only a file directly referenced in the published article."""
    path = Path(unquote(name))
    if (path.is_absolute() or "\\" in str(path) or any(p.startswith(".") for p in path.parts)
            or path.suffix.lower() not in MEDIA or "\0" in str(path)):
        warnings.add("Skipped unsafe or unsupported upload")
        return False
    dest = output / path
    if not dest.resolve().is_relative_to(output.resolve()):
        raise ValueError("Upload destination escapes its directory")
    source = uploads / path if uploads else None
    if source and source.resolve().is_relative_to(uploads.resolve()) and source.is_file():
        save(dest, source.read_bytes())
    elif not dest.is_file():
        warnings.add(f"Missing upload: {path}")
    return True


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == data:
        return
    # Don't replace a hand-edited article or a different image with the same name.
    with path.open("xb") as file:
        file.write(data)


def restore_notes(body, notes):
    """Replace the dynamic Gutenberg block with just its cited, published notes."""
    if not notes or "<!-- wp:footnotes /-->" not in body:
        return body
    cited = re.findall(r'data-fn="([a-f0-9-]+)"', body)
    contents = {n["id"]: n["content"] for n in json.loads(notes)}
    entries = "".join(f'<li id="{ref}">{contents[ref]} <a href="#{ref}-link">↩</a></li>'
                      for ref in dict.fromkeys(cited))
    heading = "" if ">Footnotes<" in body else "<h2>Footnotes</h2>"
    return body.replace("<!-- wp:footnotes /-->", f'{heading}<ol class="footnotes">{entries}</ol>')


def mathjax(match):
    # Convert WordPress image options and LaTeX-only layout commands to MathJax.
    text = re.sub(r"&(?:amp;)?fg=[0-9A-Fa-f]{6}(?=\$)", "", match[0])
    text = text.replace(r"\hfill \mbox{\raggedright \rule{0.1in}{0.1in}}", r"\blacksquare")
    text = text.replace(r"\Tilde{", r"\tilde{")
    if r"\ensuremath{" in text:
        # Split nested text/math switches into adjacent MathJax text and math.
        parts = []
        stack = [(False, "")]
        for token in re.findall(r"\\(?:text|ensuremath)\{|\\.|[{}]|[^\\{}]+", text):
            in_text = stack[-1][0]
            if token == r"\text{":
                stack.append((True, "" if in_text else "}"))
                parts.append("" if in_text else token)
            elif token == r"\ensuremath{":
                stack.append((False, r"\text{" if in_text else ""))
                parts.append("}" if in_text else "")
            elif token == "}":
                parts.append(stack.pop()[1])
            else:
                if token == "{":
                    stack.append((in_text, "}"))
                parts.append(token)
        text = "".join(parts).replace(r"\text{}", "")
    if r"\\" in text and r"\begin{" not in text:
        delim = match[1]
        text = delim + r"\begin{gathered}" + text[len(delim):-len(delim)] + r"\end{gathered}" + delim
    return text.replace("<", "&lt;")


def article(body, link, uploads, output, warnings):
    body = re.sub(r"\[latex\](.*?)\[/latex\]", r"$\1$", body, flags=re.S)
    body = re.sub(r"(?<!\\)\$latex\s+", "$", body)
    body = re.sub(r"(?<!\\)(\$\$?)(?!\$)(.+?)(?<!\\)\1(?!\$)", mathjax, body, flags=re.S)
    soup = BeautifulSoup(body, "html.parser")
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()  # Gutenberg block metadata
    for el in soup.select("script, style, iframe, object, embed, form, template"):
        if el.name == "script" and el.get("type", "").startswith("math/tex"):
            delim = "$$" if "display" in el["type"] else "$"
            el.replace_with(delim + el.get_text() + delim)
        else:
            el.decompose()
    # Restore the original article images whose Google Docs links can expire.
    hosted = soup.select('img[src*=".googleusercontent.com/"]')
    if link.endswith("/alt-highlights-an-interview-with-the-pc-chairs-of-alt-2021/") and len(hosted) == 2:
        hosted[0]["src"] = UPLOADS + "2021/05/chairs.png"
        hosted[0]["alt"] = "ALT 2021 program chairs Vitaly Feldman and Katrina Ligett"
        hosted[1].decompose()
    if link.endswith("-language-model-post-training/") and len(hosted) == 1:
        hosted[0]["src"] = UPLOADS + "2025/03/post-training.png"
        hosted[0]["alt"] = "Comparison of language model post-training methods"
    for el in soup.select("a[name]"):
        el["id"] = el["name"].replace(" ", "-")
    for el in soup.select('[class]'):
        if not el.get("class"):
            del el["class"]
    if soup.h1:
        for heading in soup.select("h1,h2,h3,h4,h5"):
            heading.name = f"h{int(heading.name[1]) + 1}"
    for el in soup.select("a, img, video, source"):
        for attr in ("src", "href", "poster"):
            value = el.get(attr, "").strip()
            if value.startswith("#"):
                el[attr] = value.replace(" ", "-")
                continue
            if re.fullmatch(r"[^/\s:@]+@[^/\s:@]+\.[a-zA-Z]+", value):
                el[attr] = "mailto:" + value
                continue
            if not value:
                continue
            url = urlsplit(urljoin(link, value))
            # Jetpack's image CDN puts the original host in the first path segment.
            if re.fullmatch(r"i\d+\.wp\.com", url.hostname or ""):
                url = urlsplit("https:/" + url.path)
            if url.hostname not in HOSTS:
                if attr != "href":
                    warnings.add(f"External media to review: {url.hostname}")
                continue
            if url.path.startswith(UPLOADS):
                if not copy_media(url.path[len(UPLOADS):], uploads, output, warnings):
                    del el[attr]
                    continue
                url = url._replace(query="")
            elif url.path in ("", "/", "/index.html", "/alt.html"):
                el[attr] = "../../../../../" + (url.path.lstrip("/") or "index.html")
                continue
            elif not (PERMALINK.fullmatch(url.path) or url.path in ("/blog/", "/blog/page/2/")):
                warnings.add(f"Review legacy link: {url.path}")
                continue
            local = url.path.removeprefix("/blog/")
            if not url.path.startswith(UPLOADS):
                local = local.rstrip("/") + "/index.html" if local else "index.html"
            el[attr] = "../../../../" + url._replace(scheme="", netloc="", path=local).geturl()

    # Classic Editor stores paragraphs as blank-line-separated text. Keep the
    # contents of explicit Gutenberg blocks and preformatted code intact.
    parts = []
    inline = []

    def flush():
        for paragraph in re.split(r"\n\s*\n", "".join(inline)):
            if paragraph.strip():
                parts.append(f"<p>{paragraph.strip()}</p>")
        inline.clear()

    for node in soup.contents:
        if node.name in BLOCKS.split():
            flush()
            parts.append(str(node))
        else:
            inline.append(str(node) if node.name else html.escape(str(node), quote=False))
    flush()
    # Drop event handlers, styles, embedded content, srcset and unsafe schemes.
    return bleach.clean("\n".join(parts), tags=TAGS, attributes=ATTRS, strip=True)


def xml_posts(xml):
    for item in ElementTree.parse(xml).iterfind("./channel/item"):
        if (item.findtext("{*}post_type") != "post" or item.findtext("{*}status") != "publish"
                or item.findtext("{*}post_password")):
            continue
        raw = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded", "")
        notes = next((m.findtext("{*}meta_value") for m in item.findall("{*}postmeta")
                      if m.findtext("{*}meta_key") == "footnotes"), None)
        yield item.findtext("link", "").strip(), item.findtext("title", ""), raw, notes


def convert(source, uploads=None, root=ROOT, table=None):
    if source.name.endswith((".sql", ".sql.gz")):
        archive = json.loads((root / "posts/archive.json").read_text())
        posts = read_posts(source, table, archive)
    elif table:
        raise ValueError("--table is only for a .sql or .sql.gz backup")
    else:
        posts = xml_posts(source)
    count = 0
    for link, title, raw, notes in posts:
        url = urlsplit(link)
        match = PERMALINK.fullmatch(url.path)
        if url.hostname not in HOSTS or not match:
            raise ValueError("Unexpected published post URL. Check the WordPress permalink settings.")
        day = date.fromisoformat(match[1].replace("/", "-"))
        filename = f"{day}-{match[2]}.html"
        title = html.unescape(title).strip()
        if not title or not raw.strip():
            raise ValueError(f"Empty article: {filename}")
        warnings = set()
        body = article(restore_notes(raw, notes), link, uploads, root / "docs" / UPLOADS[1:], warnings)
        body = re.sub(r'[ \t]+$', '', body, flags=re.M).rstrip()
        metadata = json.dumps({"title": title}, ensure_ascii=False)
        save(root / "posts" / filename, f"{metadata}\n{body}\n".encode())
        for message in sorted(warnings):
            print(f"{filename}: {message}", file=sys.stderr)
        count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="WordPress XML or .sql[.gz] backup outside the repository")
    parser.add_argument("--table", help="exact posts table, required for SQL (e.g. wp_posts)")
    parser.add_argument("--uploads", type=Path, help="local blog/wp-content/uploads directory")
    args = parser.parse_args()
    print(f"Converted {convert(args.source, args.uploads, table=args.table)} public posts.")
