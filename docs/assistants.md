# Abroadway in your AI assistant

Ask Claude, or any assistant that speaks the [Model Context Protocol](https://modelcontextprotocol.io),
for a job in Europe and it searches the same feed as the
[web app](https://d0m3n1c0x.github.io/job-search-agent/app/): the postings about eight hundred employers
have on their own job boards, read every night.

> *I'm an Italian cook, I speak Italian and B2 English. Where should I move, and which jobs are open there?*

The assistant compares the countries, searches the one that pays, reads the postings you like and gives
you the employer's link. It can write in any language, and so can you.

Free, with no account and no key. The search runs on your computer.

## Add it to yours

### Claude Desktop

1. Download [abroadway.mcpb](https://d0m3n1c0x.github.io/job-search-agent/abroadway.mcpb) (5 MB).
2. Open it. If nothing happens, in Claude choose **Settings → Extensions → Advanced settings → Install Extension** and pick the file.
3. Confirm, then ask for a job.

There is nothing else to install: Claude Desktop brings the Python it needs.

### Claude Code

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, one line:

```bash
claude mcp add --scope user abroadway -- uvx --from https://github.com/D0M3N1C0X/job-search-agent/archive/refs/heads/main.zip jsa mcp
```

If you already have the `jsa` command, the one line is `claude mcp add --scope user abroadway -- jsa mcp`.

### Cursor and other assistants

Most of them read a JSON file with an `mcpServers` list (Cursor: `~/.cursor/mcp.json`; in VS Code's
`mcp.json` the list is called `servers`). With uv installed, add:

```json
{
  "mcpServers": {
    "abroadway": {
      "command": "uvx",
      "args": ["--from", "https://github.com/D0M3N1C0X/job-search-agent/archive/refs/heads/main.zip", "jsa", "mcp"]
    }
  }
}
```

An assistant used only in the browser cannot start a program on your computer, so it cannot use this one.
The web app has a button for that case: "Copy for your AI", in the cover letter.

## What it can do

| Tool | What it answers |
|---|---|
| `search_jobs` | Open postings for a job title in any European language, best match first, each with the reason, what it asks for, the pay when stated with the Italian pay that buys the same, and the employer's link. Filters: countries in or out, city, remote, the languages you speak, the language of the posting, years of experience, skills, pay, age |
| `get_job` | One posting in full, with when it was last seen open |
| `compare_countries` | For 119 common jobs, what the work pays in each country, what that buys at Italian prices, how many postings are open and how many are in English or Italian: the figures of [Where it pays to go](https://d0m3n1c0x.github.io/job-search-agent/where/) |

The matching is the web app's, by rule and with no language model: a search for "cook" also finds *Koch*,
*cuisinier* and *kucharz*. What was left out, and why, is part of every answer, and so is the date of the feed.

## What it cannot do

- **Apply for you.** It only reads. You apply on the employer's site.
- **Know every job.** It covers the employers in the [catalogue](../catalogue/), not the job portals.
- **Read every posting.** Some come without their text: those are matched by title and place, and marked so when read.
- **Check what the assistant says.** The figures and links come from the tools, the words around them from the
  assistant. Open the posting before you decide.

## What goes where

- **To the site that hosts the feed:** requests for files. They are the lists of the countries you search and numbered
  files of texts, so the host sees which files were asked for, as with any site, and never the job, the languages or
  the skills.
- **To your assistant's provider:** what you write to the assistant and what the tools answer, under that provider's terms.
- **On your computer:** the last two nights' files, in `~/.cache/job-search-agent/feed` (in `.cache/feed` for a clone).
  Delete them whenever you like. Your question is not kept, and neither your `jsa` profile nor your applications are read.

## When something is off

- **The first search is slow.** The first of the day downloads the feed, up to 30 seconds for all of Europe. One country takes a few.
- **"The site could not be reached".** The answer comes from the last feed on your computer, and says its date.
- **An old version.** uv keeps the copy it downloaded: `uvx --refresh --from <the address above> jsa --version` fetches
  the current one. In Claude Desktop, download the file again and open it.
- **Anything else:** [open an issue](https://github.com/D0M3N1C0X/job-search-agent/issues). `jsa mcp` writes what goes wrong
  to standard error, which most assistants keep in their log.

## For developers

The server is [`jsa/mcp.py`](../jsa/mcp.py), written on the standard library: it answers clients of the 2026-07-28
revision of the protocol and those that still open with a handshake, back to 2024-11-05.
[`jsa/mcp_tools.py`](../jsa/mcp_tools.py) has the tools, [`jsa/public_feed.py`](../jsa/public_feed.py) the feed and its cache,
[`tools/build_bundle.py`](../tools/build_bundle.py) makes the file for Claude Desktop, and
[`tests/test_mcp.py`](../tests/test_mcp.py) tests them offline. `jsa mcp --site http://127.0.0.1:8000/` reads a site built
on your own machine.
