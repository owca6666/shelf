# Contributing

**Reporting a problem:** say which version you use (bottom of **Settings**), Windows or Docker, what you did and what happened. For a missing cover or price, give the ISBN and title.

**Never attach** your backup, exported library, `session.key` or API key to an issue.

**Security problems:** please report them privately under the repository's **Security** tab, not in an issue.

**Changing the code:** run `python -m pytest` and, in `web/`, `npm run typecheck`. Add a test for anything you fix. A new shop or source must allow automated access in its `robots.txt` and terms, and must not need a login or a way around a block.
