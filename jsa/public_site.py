"""Where the public site lives: one address for every link the code writes.

Until Abroadway has its own domain the site is GitHub Pages. Once the domain is bought and its zone is on
Cloudflare, DOMAIN names it here and wrangler.jsonc routes the same hostname to the site; the build then
writes every canonical address, the sitemap and the links in the legal pages with it, and GitHub Pages
keeps serving the same build as a copy. tests/test_public_site.py fails if the two files disagree.
"""

from __future__ import annotations

DOMAIN = ""                                              # e.g. "abroadway.com": no scheme, no www, no slash
PAGES = "https://d0m3n1c0x.github.io/job-search-agent"   # GitHub Pages, which serves the site in any case
SITE = f"https://{DOMAIN}" if DOMAIN else PAGES


def page_path(rel: str) -> str:
    """The path a page is reached at, from its file under the site: index.html -> /, privacy.html -> /privacy.

    The same form on both hosts: Cloudflare answers /privacy.html with a redirect to /privacy and serves
    /privacy itself, and GitHub Pages serves /privacy as privacy.html.
    """
    if rel == "index.html" or rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel.removesuffix(".html")


def url(rel: str) -> str:
    """The public address of a page or file of the site, from its path under the site."""
    return SITE + (page_path(rel) if rel.endswith(".html") else "/" + rel.lstrip("/"))
