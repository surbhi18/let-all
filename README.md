# Learning Theory Alliance

[GitHub Pages preview](https://surbhi18.github.io/let-all/) · [Events](https://surbhi18.github.io/let-all/events.html) · [Community](https://surbhi18.github.io/let-all/community.html) · [About](https://surbhi18.github.io/let-all/about.html) · [Blog](https://surbhi18.github.io/let-all/blog/)

The public website lives in `docs/`. Its HTML, images, slides and styles are ready to serve. The blog includes the 12 published WordPress articles from 2021–2025 at their original dated URLs and direct links to four ALT Highlights articles hosted elsewhere. The pages use MathJax for equations and require no WordPress installation or database.

## Editing

Run the build below after editing a source file. The generated HTML is in `docs/`. One build updates all pages, including the podcast alias and both addresses of the blog archive.

- **Navigation and footer** — Edit `templates/header.html` or `templates/base.html`. The Community links live in `templates/pages/community.html`. The three section pages share `templates/page-heading.html`. About and the original Mission URL use `templates/pages/about.html`. Edit `templates/about/contact.html` to update both About and the original Contact page. Team and Code of Conduct have their own templates in `templates/pages/`.
- **Events** — Add a page under `templates/pages/` and an entry in `templates/events.json`. Include the title, URL, ISO start date, display date, year, category and a brief description for the Events list. Use the original theme, session titles or a short excerpt from the program. Location, schedule anchor and report URL are optional. Include `{% include "event-link.html" %}` after the heading to link back to the archive. Rebuild after events to update the upcoming and recent lists and remove expired registration links from the page template. The build sorts by start date and updates the homepage and archive at both `events.html` and `events/`. All entries are available without JavaScript. The optional filters are in `docs/assets/js/events.js`.
- **Schedules** — Import `session_date` and `slot` from `templates/schedule.html` with context. Begin each session with `{{ session_date() }}`. Use `session_date(end_day=2)` for overnight sessions or `session_date(day=2)` for a session starting the next day. Use 24-hour times such as `slot("09:30", "10:15")` or `slot("17:00", zone="PT")` when only a start time is known. The default is Eastern time on the event start date. Use `day=2` for entries starting on the next calendar day. Each slot sits beside a `schedule-body` in the same row.
- **Workshop resources** — Add each speaker’s slides, notes or recording to `templates/workshop-materials.html`. Import `material_links` with context and add `{{ material_links(event.url, "Speaker Name") }}` to the corresponding schedule slot. Resources and the schedule then share the same links. Workshops without public materials link to their programs.
- **Talk abstracts** — Import `talk_abstract` from `templates/schedule.html`. Keep the title in a visible `<p class="talk-title">` in the scheduled slot, then wrap the original abstract paragraphs in `{% call talk_abstract("Speaker Name") %}…{% endcall %}`. The optional second argument is a stable fragment ID for links from the speaker list. For multiple talks in one slot, see `templates/pages/colt.html` and `templates/pages/fall23.html`.
- **Team and Office Hours** — Update current titles, institutions, profiles, photos and booking URLs in `templates/people.json`. Use `members(["Name", ...])` for a committee and `members(["Name", ...], book=true)` for office hours.
- **Event profiles** — Record each speaker, mentor and organizer’s institution at the time of the event in `templates/event-affiliations.json`, keyed by page filename and full name. Include moderators and practice speakers. The same record supplies the schedule, portraits and Resources page. Current profile changes do not affect historical affiliations.
- **Workshops** — Use the shared `workshop_intro` macro with the original event-specific notes inside the call block. Show the original paragraphs and links directly below the title. Use an inline `<time>` for the date. The short description in `events.json` appears only on the Events page. Define `speakers` and `organizers` as mappings from display names to (profile URL, photo path). Use `speaker_photo("Name")` and `speaker_link("Name")` in the schedule. Use `event_link("Name", "URL")` for a moderator or panelist without a speaker card. Place `event_people("Speakers", "speakers", speakers, mentors=workshop_mentors)` before the schedule and `event_people("Organizers", "trainers", organizers)` after it. The optional `mentors` argument is a list of names. The optional `volunteers` argument maps names to profile URLs, as in `templates/pages/fall25.html`. For separate committees or chairs, use a call block with `portrait_list` or `linked_names` as in `templates/pages/alt.html`. See `templates/pages/fall26.html` for per-session mentor lists.
- **Mentors** — Use profiles from `templates/people.json` for team members. List other mentors in `templates/mentor-links.json`. Conference events use `mentor_section(workshop_mentors)` after the schedule with a link to `#mentors` in the session. When portraits are available, pass a mapping from names to image paths as in `templates/pages/eurips25.html`.
- **Name order** — Rosters and workshop resources sort by surname when built. Add exceptions for compound surnames in `SURNAME_OVERRIDES` in `tools/build.py`. Keep timed sessions chronological, and list speakers with the same role in surname order within each session.
- **Other pages** — Edit `templates/pages/<name>.html`.
- **Blog** — Edit `posts/`, `templates/blog.html`, or `templates/post.html`. Only pages with math request MathJax.
- **Appearance and behavior** — Layout, site and article styles live in `docs/assets/css/`. Tabs and the back-to-top link use `docs/assets/js/main.js`. Rebuild after editing CSS or JavaScript so the generated pages request the latest file versions. Store public photos under `docs/assets/img/` and slides under `docs/assets/slides/`. The two homepage illustrations are WebP adaptations of the Alliance’s original artwork.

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

To add a post, create a file such as `posts/2026-06-01-example.md`. Start with a one-line JSON header, then add Markdown. Use `"intro":[1]` to preview the first paragraph, including author links, or `"intro":[1,2]` to show both opening paragraphs. The introduction should credit the authors since it replaces the separate byline on the archive. For a preview with a separate byline, use a plain-text `excerpt` instead. Use dollar signs for inline TeX and double dollar signs for display math.

```markdown
{"title":"An example post","author":"Author name","intro":[1]}

Author name asks how much data we need.

Here is a bound on the error $R(h)$.
```

Run the build and checks above, review the changes and commit both the source and the generated pages. The date and slug determine the URL. Imported posts use the same header followed by HTML. When removing a post, remove its generated page too.

In `posts/archive.json`, each entry has a title and author. Imported posts can select their introduction with `intro`. For an introduction written as an announcement, set `preview` to a shorter version for the archive. Use `[Author name]` to reuse the corresponding link from the selected paragraphs or `[Part 1][here]` to give an existing link a clearer label. Guest posts hosted elsewhere use `url`, `publication` and a short `preview` with author names in brackets linked through `templates/mentor-links.json`. Entries marked `"series": "ALT Highlights"` share their previews with the ALT 2021 Highlights page, which lists them in publication order.

Keep hosting backups, database dumps and WordPress exports outside the repository. The completed import tools remain available in [the pre-cleanup revision](https://github.com/surbhi18/let-all/tree/e92c634/tools).

## Publishing

GitHub Pages serves the root of `gh-pages`. The editable source and the generated `docs/` live together on `main`. After rebuilding, reviewing and committing changes on `main`, run this from the repository root with GitHub push access.

```sh
sh tools/publish.sh
```

The script checks the site and pushes both branches together. It publishes only the committed contents of `docs/` and leaves the checkout on `main`. A push to `main` alone leaves the preview unchanged. If you switch the Pages source to `main` and `/docs` in Settings → Pages, use a normal `git push` instead.

## Moving to the custom domain

Leave the custom domain blank while reviewing the preview. It deliberately uses `noindex`. Save a copy of the current DNS records before changing them.

1. Verify `let-all.com` in [GitHub account settings](https://github.com/settings/pages). Add the requested TXT record at the DNS provider and retain it after verification.
2. Set `www.let-all.com` in [Pages settings](https://github.com/surbhi18/let-all/settings/pages) before pointing traffic at GitHub. GitHub commits a `CNAME` file to `gh-pages`. On `main`, run `git fetch origin gh-pages` and confirm `git show origin/gh-pages:CNAME` contains only the intended hostname. Copy it with `git show origin/gh-pages:CNAME > docs/CNAME`.
3. Run the local build and tests above, followed by `python3 tools/check.py --cutover`. The root `docs/CNAME` makes every build indexable and switches link checks to the domain root. Review and commit the file and generated pages. Run `sh tools/publish.sh`.
4. In DNS, point `www` by CNAME to `surbhi18.github.io` and replace the apex web A record with [GitHub’s four current Pages addresses](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site). Leave mail and verification records intact.
5. Enable **Enforce HTTPS** once GitHub issues the certificate. Test both hostnames, event pages, original dated blog URLs, images, equations, slides and the mailing list. Keep the old host available while DNS updates. To roll back during that period, restore the saved web records.
6. Keep domain registration and DNS active. Confirm any mailboxes and forwarding have been migrated or are unused before ending the old web hosting plan.
