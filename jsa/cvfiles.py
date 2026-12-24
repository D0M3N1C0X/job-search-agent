"""The words of a CV saved as .odt, .rtf or the .doc that Word wrote until 2003, with the standard library only.

People keep the CV they have: LibreOffice saves .odt, TextEdit and WordPad .rtf, and many a CV written years ago is still
a .doc. Each reader returns plain text, one line per paragraph, as `docx.extract_text` does for a .docx, and raises
ValueError (or what zipfile and struct raise) on a file that is not what it says.
"""

from __future__ import annotations

import io
import re
import struct
import zipfile
from dataclasses import dataclass, replace
from html import unescape

from .util import html_to_text

# As in docx.py: no CV has more words than this, and a file made to expand is refused before it does.
MAX_TEXT_XML = 20 * 1024 * 1024

DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"          # the container of every Office file before 2007


class Protected(ValueError):
    """The file opens only with a password."""


def kind(data: bytes) -> str:
    """What the bytes are, whatever the file is called: "docx", "odt", "rtf", "doc", "pdf", "html", or "" when nothing
    says so.

    A .doc is often an .rtf, a .docx or a web page renamed, and Word opens it all the same.
    """
    head = data[:1024].lstrip(b"\xef\xbb\xbf\r\n\t ")
    if head.startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(DOC):
        return "doc"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = set(z.namelist())
        except (zipfile.BadZipFile, NotImplementedError, UnicodeDecodeError, struct.error):
            return ""                               # damaged: the reader its name asks for says so
        return "docx" if "word/document.xml" in names else "odt" if "content.xml" in names else ""
    return "html" if re.match(rb"<(?:!doctype html|html)\b", head, re.I) else ""


# ------------------------------------------------------------------------------------------------ text and web pages

def plain_text(data: bytes) -> str:
    """A text file as people save it: UTF-8, what Notepad calls Unicode (UTF-16), or the older "ANSI"."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def html_text(data: bytes) -> str:
    """A web page, which is what many sites hand out as "the CV in Word": a cell or a paragraph is a line."""
    html = re.sub(r"<!--.*?-->|<(head|title)\b.*?</\1>", " ", plain_text(data), flags=re.S | re.I)
    return html_to_text(re.sub(r"</(?:td|th|dt|dd|table|ul|ol)>", "</p>", re.sub(r"\s+", " ", html), flags=re.I))


# ------------------------------------------------------------------------------------------------ OpenDocument

# Not the person's words: comments, what a tracked change took out, an image's title and description.
_ODT_ASIDE = re.compile(r"<(office:annotation|text:tracked-changes|svg:title|svg:desc|text:note)\b[^>]*?"
                        r"(?:/>|>.*?</\1>)", re.S)
_ODT_HEADER = re.compile(r"<style:header\b[^>]*>(.*?)</style:header>", re.S)


def _odt_words(xml: str) -> str:
    xml = _ODT_ASIDE.sub("", xml)
    # Between tags a line break is a space; the format's own marks are the breaks, the tabs and the runs of spaces.
    xml = re.sub(r"\s+", " ", xml)
    xml = re.sub(r"<text:s\b[^>]*?text:c=\"(\d{1,3})\"[^>]*/>", lambda m: " " * int(m.group(1)), xml)
    xml = re.sub(r"<text:s\b[^>]*/>", " ", xml)
    xml = re.sub(r"<text:tab\b[^>]*/>", "\t", xml)
    # A text box sits inside a paragraph: its words start a line of their own.
    xml = re.sub(r"</text:(?:p|h)>|<text:line-break\b[^>]*/>|<draw:text-box\b[^>]*>", "\n", xml)
    text = unescape(re.sub(r"<[^>]+>", "", xml))
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def odt_text(data: bytes) -> str:
    """The text of a LibreOffice or OpenOffice document, page header first as `docx.extract_text` has it."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = set(z.namelist())

        def part(name: str) -> str:
            if name not in names:
                return ""
            if z.getinfo(name).file_size > MAX_TEXT_XML:
                raise ValueError(f"{name} is larger than any CV")
            return z.read(name).decode("utf-8")

        if "encryption-data" in part("META-INF/manifest.xml"):
            raise Protected("the document has a password")
        xml = part("content.xml")
        if "<office:text" not in xml:
            raise ValueError("no text document inside")
        body = _odt_words(xml[xml.index("<office:text"):])
        header = "\n".join(map(_odt_words, _ODT_HEADER.findall(part("styles.xml"))))
    return _above(header, body)


# ------------------------------------------------------------------------------------------------ Rich Text Format

_RTF = re.compile(rb"\\([a-zA-Z]{1,32})(-?\d{1,10})?[ ]?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|([^\\{}\r\n]+)|[\r\n]+",
                  re.S)
# Groups with no words of the page: fonts, styles, pictures, a field's instruction, the bullets a list draws, and the
# copy of a text box kept for older programs.
_RTF_ASIDE = frozenset(
    b"colortbl stylesheet info pict object objdata footer footerl footerr footerf footnote annotation fldinst listtext"
    b" pntext shprslt sn sv nonshppict xe tc".split())
_RTF_HEADER = frozenset((b"header", b"headerl", b"headerr", b"headerf"))
# "\*" says "leave this group out if you do not know it": the ones that lead to a text box's words are known.
_RTF_KNOWN = frozenset((b"shpinst", b"shptxt"))
_RTF_SAYS = {b"par": "\n", b"line": "\n", b"sect": "\n", b"page": "\n", b"column": "\n", b"cell": "\n", b"nestcell": "\n",
             b"shptxt": "\n", b"tab": "\t", b"emdash": "—", b"endash": "–", b"bullet": "•", b"lquote": "‘",
             b"rquote": "’", b"ldblquote": "“", b"rdblquote": "”", b"emspace": " ", b"enspace": " ", b"qmspace": " "}
_RTF_SYMBOL = {b"~": " ", b"_": "-", b"-": "", b"{": "{", b"}": "}", b"\\": "\\", b"\n": "\n", b"\r": "\n", b"\t": "\t"}
# The code page of a font's \fcharset. 2 is a font of symbols, whose bytes are drawings.
_SYMBOLS = "symbols"
_CHARSET = {2: _SYMBOLS, 77: "mac_roman", 128: "cp932", 129: "cp949", 134: "gbk", 136: "cp950", 161: "cp1253",
            162: "cp1254", 163: "cp1258", 177: "cp1255", 178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874",
            238: "cp1250"}


@dataclass
class _Group:
    """What holds inside one pair of braces, and is forgotten at its end."""

    into: str = "body"          # "body", "header", "fonts", or "" for a group left out
    font: int = -1
    after_u: int = 1            # how many characters repeat a \\u one for programs without Unicode
    unseen: bool = False        # hidden, or taken out by a tracked change


def _drawn(raw: bytes, page: str) -> str:
    if page == _SYMBOLS:
        return "".join("•" if byte == 0xB7 else " " for byte in raw)
    try:
        return raw.decode(page, errors="replace")
    except LookupError:
        return raw.decode("cp1252", errors="replace")


def rtf_text(data: bytes) -> str:
    """The text of a Rich Text file: WordPad, TextEdit, LibreOffice, Word, and the .doc that is one inside."""
    if not data[:1024].lstrip(b"\xef\xbb\xbf\r\n\t ").startswith(b"{\\rtf"):
        raise ValueError("not Rich Text")
    out: dict[str, list[str]] = {"body": [], "header": []}
    now, around = _Group(), list[_Group]()
    pages: dict[int, str] = {}
    default, repeat, raw, star = "cp1252", 0, b"", False

    def flush() -> None:
        nonlocal raw
        if raw and now.into in out and not now.unseen:
            out[now.into].append(_drawn(raw, pages.get(now.font) or default))
        raw = b""

    def say(text: str) -> None:
        flush()
        if now.into in out and not now.unseen:
            out[now.into].append(text)

    at = 0
    while m := _RTF.match(data, at):
        at = m.end()
        word, number, code, symbol, brace, plain = m.groups()
        if brace:
            flush()
            repeat, star = 0, False
            if brace == b"{":
                around.append(now)
                now = replace(now)
            elif around:
                now = around.pop()
        elif symbol == b"*":
            star = True
        elif repeat and (code or symbol or plain):
            # The stand-in after a \\u character: as many characters as \\uc said, letters or codes.
            if plain:
                plain, repeat = plain[repeat:], max(0, repeat - len(plain))
                raw += plain
            else:
                repeat -= 1
        elif code:
            raw += bytes.fromhex(code.decode("ascii"))
        elif plain:
            raw += plain
        elif symbol:
            say(_RTF_SYMBOL.get(symbol, ""))
        elif word:
            value = int(number) if number else None
            if word in _RTF_ASIDE or (star and word not in _RTF_KNOWN):
                flush()
                now.into = ""
            elif word == b"fonttbl":
                now.into = "fonts"
            elif word in _RTF_HEADER:
                now.into = "header" if now.into else ""
            elif word == b"u" and value is not None:
                say(chr(value % 65536))
                repeat = now.after_u
            elif word == b"uc":
                now.after_u = value or 0
            elif word == b"bin":
                at += max(0, value or 0)
            elif word == b"f":
                flush()
                now.font = value or 0
            elif word == b"fcharset" and now.into == "fonts":
                pages[now.font] = _CHARSET.get(value or 0, "")
            elif word == b"ansicpg" and value:
                default = "utf-8" if value == 65001 else f"cp{value}"
            elif word == b"mac":
                default = "mac_roman"
            elif word in (b"v", b"deleted"):
                flush()
                now.unseen = value != 0
            elif word == b"plain":
                flush()
                now.unseen = False
            elif word in _RTF_SAYS:
                say(_RTF_SAYS[word])
            star = False
    flush()
    return _above(_whole(out["header"]), _whole(out["body"]))


def _whole(parts: list[str]) -> str:
    """The pieces as one text: the two halves of an emoji joined, the drawings of a symbol font as bullets or nothing."""
    text = "".join(parts).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    text = re.sub(r"[\ue000-\uf8ff]", lambda m: "•" if m.group() == "\uf0b7" else " ", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def _above(header: str, body: str) -> str:
    """The page header first, each line once and only if the body does not say it: often the name and the contacts."""
    said = set(body.split("\n"))
    above = dict.fromkeys(line for line in header.split("\n") if line and line not in said)
    return "\n".join([*above, body]).strip()


# ------------------------------------------------------------------------------------------------ Word 97 to 2003

_END = 0xFFFFFFFA               # from here up a sector number is a mark: end of chain, free, a table's own


def _streams(data: bytes) -> dict[str, bytes]:
    """The files inside an old Office file, which is a small file system: 512-byte sectors in chains."""
    if len(data) < 512 or not data.startswith(DOC):
        raise ValueError("not an Office 97 file")
    shift, small_shift = struct.unpack_from("<HH", data, 30)
    first, _, limit, small_first = struct.unpack_from("<4I", data, 48)
    more, = struct.unpack_from("<I", data, 68)
    if shift not in (9, 12) or small_shift != 6:
        raise ValueError("unknown sector size")
    size = 1 << shift
    numbers = f"<{size // 4}I"

    def sector(n: int) -> bytes:
        block = data[(n + 1) * size:(n + 2) * size]
        if len(block) < size:
            block = block.ljust(size, b"\0")
        return block

    tables = [n for n in struct.unpack_from("<109I", data, 76) if n < _END]
    seen = 0
    while more < _END and seen < 1024:
        *listed, more = struct.unpack(numbers, sector(more))
        tables += [n for n in listed if n < _END]
        seen += 1
    after = [n for table in tables[:4096] for n in struct.unpack(numbers, sector(table))]

    def chain(n: int, links: list[int]) -> list[int]:
        found: list[int] = []
        while n < len(links):
            found.append(n)
            if len(found) > len(links):
                raise ValueError("a chain of sectors that never ends")
            n = links[n]
        return found

    def read(n: int) -> bytes:
        return b"".join(map(sector, chain(n, after)))

    listing = read(first)
    small_after = [n for at in chain(small_first, after) for n in struct.unpack(numbers, sector(at))]
    small = b""
    found: dict[str, bytes] = {}
    for at in range(0, len(listing) - 127, 128):
        length, = struct.unpack_from("<H", listing, at + 64)
        sort = listing[at + 66]
        start, amount = struct.unpack_from("<II", listing, at + 116)
        name = listing[at:at + max(0, min(length, 64) - 2)].decode("utf-16-le", "replace")
        if sort == 5:
            small = read(start)
        elif sort == 2 and name not in found:
            if amount < limit:
                found[name] = b"".join(small[n * 64:n * 64 + 64] for n in chain(start, small_after))[:amount]
            else:
                found[name] = read(start)[:amount]
    return found


def doc_text(data: bytes) -> str:
    """The text of a .doc: Word 97 to 2003 keeps it in pieces, in the order a table of its own gives."""
    files = _streams(data)
    if "EncryptedPackage" in files:                     # a .docx with a password is one of these files too
        raise Protected("the document has a password")
    main = files.get("WordDocument", b"")
    if len(main) < 0x1AA or struct.unpack_from("<H", main)[0] != 0xA5EC:
        raise ValueError("no Word document inside")
    version, = struct.unpack_from("<H", main, 2)
    flags, = struct.unpack_from("<H", main, 0x0A)
    if flags & 0x0100:
        raise Protected("the document has a password")
    if version < 0xC1:
        raise ValueError("written by a Word older than 97")
    table = files.get("1Table" if flags & 0x0200 else "0Table", b"")
    at, length = struct.unpack_from("<II", main, 0x1A2)
    pieces = table[at:at + length]
    while pieces[:1] == b"\x01":                        # formatting, before the pieces
        pieces = pieces[3 + struct.unpack_from("<H", pieces, 1)[0]:]
    if pieces[:1] != b"\x02":
        raise ValueError("no table of pieces")
    count = (struct.unpack_from("<I", pieces, 1)[0] - 4) // 12
    ends = struct.unpack_from(f"<{count + 1}I", pieces, 5)
    words: list[str] = []
    for i in range(count):
        many = ends[i + 1] - ends[i]
        where, = struct.unpack_from("<I", pieces, 5 + 4 * (count + 1) + 8 * i + 2)
        if many < 0 or many > len(main):
            raise ValueError("a piece larger than the document")
        if where & 0x40000000:
            where = (where & 0x3FFFFFFF) // 2
            words.append(main[where:where + many].decode("cp1252", "replace").ljust(many))
        else:
            words.append("".join(map(chr, struct.unpack_from(f"<{many}H", main, where))))
    text = "".join(words)
    # One after the other: the page, footnotes, headers and footers, (macros), comments, endnotes, text boxes.
    body, notes, heads, macros, comments, ends_, boxes = struct.unpack_from("<7I", main, 0x4C)
    start = body + notes
    at, length = struct.unpack_from("<II", main, 0xF2)
    marks = struct.unpack_from(f"<{length // 4}I", table, at) if length else ()
    header = "".join(text[start + marks[i]:start + marks[i + 1]]
                     for i in range(6, len(marks) - 2) if i % 6 in (0, 1, 4))
    start += heads + macros + comments + ends_
    return _above(_doc_words(header), _doc_words(text[:body] + "\r" + text[start:start + boxes]))


def _doc_words(text: str) -> str:
    # A field is \x13 instruction \x14 what is shown \x15: a link, a page number, a date.
    text = re.sub(r"\x13[^\x13\x14\x15]*\x14?|\x15", "", text)
    text = re.sub(r"\x07+|[\r\x0b\x0c]", "\n", text).replace("\x1e", "-").replace("\xa0", " ")
    return _whole([re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)])
