# Contributing

Thanks for looking. This is a personal tool that happens to be useful to other
people, so the bar is "does it stay simple enough that one person can maintain
it", not "does it have every feature".

## The one rule that shapes everything

**No runtime dependencies.** Not one. The `.docx` writer is `zipfile` and
string building; the server is `http.server`; the dashboard is hand-written CSS
and vanilla JavaScript. This is not asceticism — it means the project still runs
in three years, on a locked-down work laptop, without a virtual environment.

A pull request that adds a dependency needs an argument that survives the
question *"could this be forty lines of standard library instead?"*. Usually it
could.

## What is most useful

**New ATS providers.** The backbone of this project is boards that publish JSON
without a key. Eight are supported (Greenhouse, Lever, Ashby, SmartRecruiters,
Recruitee, Workable, Personio, Workday). If you know another (Teamtailor, JOIN,
Softgarden, Jobvite, iCIMS, Taleo…) and it serves an unauthenticated feed, that
is the highest-value contribution there is. See `jsa/sources/ats.py`: each
provider is a fetch function and a parse function, deliberately separate so the
parser can be tested against a captured payload with no network.

**Employers for the public feed.** The nightly feed reads the boards of the
companies listed in `catalogue/candidates/`, one per line, grouped by region:
a name, and the board's handle after a `|` when the name alone does not find it.
`python3 tools/catalogue.py probe catalogue/candidates/<file>.txt` tries each
name against every supported board and keeps it only if it answers with roles
placed in Europe; nothing is added by hand. A pull request with one line is
welcome, especially outside the tech bubble the list leans on; without a
terminal, the "Add an employer" issue form does the same. For your own desktop
search, `jsa probe <slug> --add` puts a company on your watchlist.

**Translations of the web app.** Its words are in `docs/app/i18n.js`, one object
per language, Italian and English today. A language appears in the switcher
once every key has a translation (`tests/test_web_app.py` checks); countries,
languages, numbers and dates come from the browser, so they need none.

**Scoring that is wrong.** If a posting scores in a way you can show is wrong,
open an issue with the posting text and `jsa show <id>` output. Scoring is
configuration and rules, so this is fixable rather than a matter of opinion.

**Bugs.** Especially in the sources: a board changes its shape and the adapter
quietly returns nothing. That failure mode is the reason this project exists.

## What is unlikely to be merged

- Anything that submits an application on the user's behalf. Applicant tracking
  systems do not expose public submission endpoints, and a form is a signature.
  The tool prepares the packet; a human presses send.
- Scraping a portal that defends itself. It works until it doesn't, silently,
  and that is the failure this project was built to avoid.
- A web framework, an ORM, a build step, or a package manager for the frontend.
- Making the language model do work the rules can do. If a step can be a rule,
  it belongs in the code, where it can be tested.

## Working on it

```bash
git clone https://github.com/D0M3N1C0X/job-search-agent && cd job-search-agent
python3 -m jsa demo                      # a synthetic workspace, nothing fetched
python3 -m unittest discover -s tests -t .
```

The test suite runs offline in about a second and must stay that way. CI runs
it on Linux (Python 3.10 through 3.14) and, on every pull request, on macOS, and
lints with ruff and mypy:

```bash
pipx run ruff check .                    # CI pins the version; nothing to install
```

Anything that renders text from a posting, an email or a company page is
covered by `tests/test_security.py`. If you add a place where that text is
shown, written to a file or passed to a process, add a test there that feeds it
something hostile.

**Every source adapter separates fetching from parsing.** `greenhouse()` does
the request; `parse_greenhouse()` turns a payload into `Job` objects. Tests
exercise the parser against a small captured payload, so adding a provider means
adding a fixture, not a network call.

**The database schema only moves forward through migrations.** People keep
months of applications in `jobs.db`, so `SCHEMA` in `jsa/store.py` is the base
(version 1) and is never edited. To change the schema, append
`(next_version, "why", [statements])` to `MIGRATIONS`: opening an older file
copies it to `jobs.db.before-v<N>`, then applies each missing step in its own
transaction, and a file written by a newer release is refused rather than
touched. Add a case to `tests/test_migrations.py` that opens a database from the
previous version and checks its data survived.

**Tests are named after the behaviour they protect**, not the function they
call. `test_remote_does_not_rescue_a_role_in_an_excluded_country` says what
breaks if it fails.

## Releasing

1. Set the version in `pyproject.toml` and `jsa/__init__.py`.
2. In `CHANGELOG.md`, move what is under *Unreleased* into a new
   `## [x.y.z] — YYYY-MM-DD` section and add its link at the bottom.
3. Commit, then `git tag vx.y.z && git push origin vx.y.z`.

The release workflow refuses to publish if the tag, the two version strings and
the changelog disagree, or if the tests fail on the tagged commit; otherwise it
creates the GitHub release with that section as its notes.

## Style

British spelling. Comments explain *why*, never *what* — if a line needs a
comment to say what it does, rewrite the line. Commit messages say what changed
and what it fixes, in prose.

## Privacy

`profile/` holds real personal data and is git-ignored. Never commit anything
from it, and keep `profile.example/` entirely synthetic. If you open an issue,
redact your own contact details out of any pasted output.

## Conduct

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).
