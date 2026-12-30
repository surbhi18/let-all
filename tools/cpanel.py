"""Read a standard, UTF-8 cPanel mysqldump as text. Never execute SQL."""

import gzip
import re


REQUIRED = {"ID", "post_name", "post_date", "post_title", "post_content",
            "post_type", "post_status", "post_password"}
ESCAPES = {"0": "\0", "b": "\b", "n": "\n", "r": "\r", "t": "\t", "Z": "\x1a",
           "\\": "\\", "'": "'", '"': '"'}
VALUE = re.compile(r"\s*(?:'([^'\\]*(?:(?:\\.|'')[^'\\]*)*)'|NULL|(-?\d+))\s*([,)])")
SEPARATOR = re.compile(r",\s*")
INVALID = "Unsupported or incomplete mysqldump for the selected table. Use a WordPress XML export."


def rows(values, columns, fields=REQUIRED):
    """Match the whole VALUES list, including quoted commas, parentheses and escapes."""
    pos = 0
    while values.startswith("(", pos):
        pos += 1
        post = {}
        for i, column in enumerate(columns):
            token = VALUE.match(values, pos)
            end = ")" if i == len(columns) - 1 else ","
            if not token or token[3] != end:
                raise ValueError(INVALID)
            pos = token.end()
            if column in fields and token[1] is not None:
                post[column] = re.sub(r"\\.|''", lambda m: ESCAPES[m[0][1]], token[1])
            elif column in fields and token[2] is not None:
                post[column] = token[2]
        yield post
        if values.startswith(";", pos) and pos + 1 == len(values):
            return
        separator = SEPARATOR.match(values, pos)
        if not separator:
            raise ValueError(INVALID)
        pos = separator.end()
    raise ValueError(INVALID)


def footnotes(path, table, ids):
    """Only retain the footnotes metadata referenced by a public post."""
    if not ids:
        return {}
    prefix = f"INSERT INTO `{table[:-5]}postmeta` ".encode()
    columns = ("meta_id", "post_id", "meta_key", "meta_value")
    names = ("(" + ", ".join(f"`{c}`" for c in columns) + ") VALUES ").encode()
    found = {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as dump:
        for line in dump:
            if not line.startswith(prefix) or b"'footnotes'" not in line:
                continue
            if not line.startswith((prefix + names, prefix + b"VALUES ")):
                raise ValueError(INVALID)
            values = line.split(b" VALUES ", 1)[1].strip().decode("utf-8")
            for meta in rows(values, columns, columns[1:]):
                key = meta.get("post_id")
                if key in ids and meta.get("meta_key") == "footnotes":
                    found[key] = meta.get("meta_value")
    return found


def read_posts(path, table, archive):
    """Validate the selected schema and collect just the public allowlisted posts before writing."""
    if not table or not re.fullmatch(r"[A-Za-z0-9_]+_posts", table):
        raise ValueError("Specify the exact WordPress posts table with --table, e.g. --table wp_posts")
    create = f"CREATE TABLE `{table}` (".encode()
    insert = f"INSERT INTO `{table}` ".encode()
    columns = []
    posts = {}
    schema = False
    inserted = False
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as dump:
        for line in dump:
            line = line.strip()
            if line.startswith((b"SET ", b"/*!")) and b"NO_BACKSLASH_ESCAPES" in line.upper():
                raise ValueError(INVALID)
            if line == create:
                if columns or schema:
                    raise ValueError(INVALID)
                schema = True
            elif schema:
                column = re.match(rb"`([a-zA-Z0-9_]+)`\s+", line)
                if column:
                    columns.append(column[1].decode("ascii"))
                elif line.startswith(b")") and line.endswith(b";"):
                    if not REQUIRED.issubset(columns) or len(set(columns)) != len(columns):
                        raise ValueError(INVALID)
                    schema = False
                elif not line.startswith((b"PRIMARY KEY ", b"KEY ", b"UNIQUE KEY ", b"FULLTEXT KEY ")):
                    raise ValueError(INVALID)
            elif line.startswith(insert):
                prefix = insert + b"VALUES "
                if columns and not line.startswith(prefix):
                    # cPanel's --complete-insert repeats column names on each INSERT.
                    names = re.match(rb"\((`\w+`(?:, *`\w+`)*)\) VALUES ", line[len(insert):])
                    if not names or re.findall(r"`(\w+)`", names[1].decode("ascii")) != columns:
                        raise ValueError(INVALID)
                    prefix = insert + names[0]
                if not columns:
                    raise ValueError(INVALID)
                inserted = True
                try:
                    for post in rows(line[len(prefix):].decode("utf-8"), columns):
                        if (post.get("post_status") != "publish" or post.get("post_type") != "post"
                                or post.get("post_password") != ""):
                            continue
                        day = post["post_date"].split(" ", 1)[0]
                        slug = post["post_name"]
                        key = f"{day}-{slug}"
                        if key not in archive:
                            continue
                        if key in posts or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                            raise ValueError(INVALID)
                        link = f"https://www.let-all.com/blog/{day.replace('-', '/')}/{slug}/"
                        posts[key] = link, post["post_title"], post["post_content"], post["ID"]
                except (UnicodeError, KeyError):
                    raise ValueError(INVALID) from None
    if schema or not inserted:
        raise ValueError(INVALID)
    notes = footnotes(path, table, {pid for _, _, body, pid in posts.values() if "data-fn" in body})
    return [(link, title, body, notes.get(pid)) for link, title, body, pid in posts.values()]
