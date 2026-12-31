# Learning Theory Alliance

[GitHub Pages preview](https://surbhi18.github.io/let-all/) · [Events](https://surbhi18.github.io/let-all/events.html) · [Community](https://surbhi18.github.io/let-all/community.html) · [About](https://surbhi18.github.io/let-all/about.html) · [Blog](https://surbhi18.github.io/let-all/blog/)

The public website lives in `docs/`. Its HTML, images, slides and styles are ready to serve. The blog includes the 12 published WordPress articles from 2021–2025 at their original dated URLs. The pages use MathJax for equations and require no WordPress installation or database.

## Editing

Run the build below after editing a source file. The generated HTML is in `docs/`. One build updates all pages, including the podcast alias and both addresses of the blog archive.

- **Navigation and footer** — Edit `templates/header.html` or `templates/base.html`. The Community links live in `templates/pages/community.html`. The three section pages share `templates/page-heading.html`. About and the original Mission URL use `templates/pages/about.html`. Edit `templates/about/contact.html` to update both About and the original Contact page. Team and Code of Conduct have their own templates in `templates/pages/`.
- **Events** — Add a page under `templates/pages/` and an entry in `templates/events.json`. Include the title, URL, ISO start date, display date, year, category and description. Location, schedule anchor and report URL are optional. Include `{% include "event-link.html" %}` after the heading to link back to the archive. Rebuild after events to update the upcoming and recent lists and remove expired registration links from the page template. The build sorts by start date and updates the homepage and archive at both `events.html` and `events/`. All entries are available without JavaScript. The optional filters are in `docs/assets/js/events.js`.
- **Team and Office Hours** — Update the current title, institution, profile, photo and optional booking URL in `templates/people.json`. Both pages use `templates/person.html`. Use `person("Name")` for a committee and `person("Name", book=true)` for an office-hours host.
- **Event profiles** — Dated pages show linked names and photos only. In each workshop template, list the speakers once in `speakers` as name → (profile URL, photo path). Use `speaker_photo("Name")` and `speaker_link("Name")` in the schedule. Place `event_people("Speakers", "speakers", speakers)` before the schedule and `event_people("Organizers", "trainers", organizers)` after it when organizers are listed. The optional `volunteers` argument adds a separate credit below organizers. Pass a list of names as `mentors` to the speaker section for a single alphabetical line below the portraits. If the archive identifies mentors by session, keep the two lists in the source and pass `mentors=session_1_mentors + session_2_mentors`. See `templates/pages/fall26.html` and `templates/pages/fall25.html` for examples.
- **Mentor links** — Use the same display name in the roster and in `templates/mentor-links.json`. Names in `templates/people.json` use the existing profile URL there. The build requires a profile for each name. Conference roundtables use `mentor_names(workshop_mentors)` to preserve their original order.
- **Other pages** — Edit `templates/pages/<name>.html`.
- **Blog** — Edit `posts/`, `templates/blog.html`, or `templates/post.html`. Only pages with math request MathJax.
- **Appearance and behavior** — Layout, site and article styles live in `docs/assets/css/`. Tabs and the back-to-top link use `docs/assets/js/main.js`. Rebuild after editing CSS or JavaScript so the generated pages request the latest file versions. Store public photos under `docs/assets/img/` and slides under `docs/assets/slides/`.

## Local build

Use Python 3.9 or newer. For Markdown posts, install Pandoc as well.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 tools/build.py --require-complete
python3 tools/check.py
python3 -m unittest discover -s tools -v
```

The checks validate local destinations and fragments, flag empty or unnamed links, and check that accessibility attributes reference elements on the same page. External websites, booking availability and email delivery need separate checks.

To add a post, create a file such as `posts/2026-06-01-example.md`. Start with a one-line JSON header, then add Markdown. Use dollar signs for inline TeX and double dollar signs for display math.

```markdown
{"title":"An example post","author":"Author name"}

Here is a bound on the error $R(h)$.
```

Run the build and checks above, review the changes and commit both the source and the generated pages. The date and slug determine the URL. Imported posts use the same header followed by HTML. When removing a post, remove its generated page too.

## Reimporting the WordPress archive

Keep the entire hosting backup, database and XML export **outside this repository**. The public repository contains the website and tools only. Never copy the full hosting directory into the Pages folder.

Use **one** of the following commands, with the actual local paths. The first accepts a WordPress Tools → Export file. The second accepts a standard cPanel MySQL dump, plain or gzipped. Replace `wp_posts` with the exact table name. The importer reads the dump as text and never executes SQL.

```sh
python3 tools/import_wordpress.py ../export.xml --uploads ../public_html/blog/wp-content/uploads
python3 tools/import_wordpress.py ../database.sql.gz --table wp_posts --uploads ../public_html/blog/wp-content/uploads
```

Both routes filter out drafts, password-protected posts and comments. The SQL route also requires an exact date and slug match in `posts/archive.json`. The importer copies only referenced uploads and refuses to overwrite edited files. Review warnings about external images, missing files and older links. Guest bylines are maintained in `posts/archive.json`. The original comment system and private data are excluded. The static contact page links directly to the Alliance email address.

## Publishing

GitHub Pages serves the root of `gh-pages`. The editable source and the generated `docs/` live together on `main`. After rebuilding, reviewing and committing changes on `main`, run this from the repository root with GitHub push access.

```sh
sh tools/publish.sh
```

The script checks the site and pushes both branches together. It publishes only the committed contents of `docs/` and leaves the checkout on `main`. A push to `main` alone leaves the preview unchanged. If you switch the Pages source to `main` and `/docs` in Settings → Pages, use a normal `git push` instead.

For the preview, leave the custom domain empty. For a later cutover, rebuild with `python3 tools/build.py --require-complete --production` to allow indexing, then run `python3 tools/check.py --cutover`. Confirm old event links, dated post URLs, figures, equations, slides and the mailing list. Configure the domain in Pages before updating web DNS. Preserve mail records and check HTTPS on both hostnames before retiring the old host.
