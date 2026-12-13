# Changelog fragments

Each pull request with a user-visible change adds a file here instead of editing [`CHANGELOG.md`](../CHANGELOG.md), so two pull requests never conflict over the changelog.

- **Name:** `<slug>.<section>.md`. The slug is a few words of your own, such as the branch name; the section is one of `added`, `changed`, `deprecated`, `removed`, `fixed` or `security`, the sections of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
- **Content:** one or more Markdown list items in the changelog's style. Start a breaking change with `**Breaking:**`. A link to a file in the repository must be a full `https://github.com/Karthik-beta/fiscalclock/blob/main/…` URL: a relative link would point from `changelog.d/` now and from the repository root once the entry moves into `CHANGELOG.md`. Name a file that the same pull request adds in backticks instead, because its URL does not resolve until the pull request is merged.

For example, `changelog.d/range-operations.added.md`:

```markdown
- `overlapping`, `to_date` and `trailing` operations, as ADR-0043 decides.
```

`python -I scripts/changelog.py check` checks every fragment, and `preview` prints the next release's section. At a release, `python -I scripts/changelog.py release <version> <YYYY-MM-DD>` moves the fragments into `CHANGELOG.md` and deletes them ([RELEASING.md](../RELEASING.md)).
