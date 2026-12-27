#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4", "lxml", "httpx", "cairosvg"]
# ///
"""Fetch a web page and extract its article into article.md plus a figures/ directory.

Usage: fetch.py URL NAME

NAME is an article's short name, kept under the narrate home directory (see paths.py), or a path
containing a slash.
"""

import base64
import mimetypes
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from paths import article_dir

BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset",
    "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li",
    "main", "ol", "p", "pre", "section", "table", "ul", "svg", "img", "picture",
}
DROP_TAGS = ["script", "style", "noscript", "template", "form", "button", "iframe", "nav"]
# Page furniture that sits inside the main content area on common site layouts (MediaWiki first).
DROP_SELECTORS = [
    "[role=navigation]", "[aria-hidden=true]", ".noprint", ".mw-editsection", ".mw-jump-link",
    ".navbox", ".catlinks", ".printfooter", ".reflist", ".refbegin", ".references", "sup.reference",
    ".Inline-Template", ".shortdescription", ".side-box", ".sistersitebox", ".ambox", ".vector-dropdown",
    ".vector-page-toolbar", ".vector-body-before-content", "#siteSub", "#toc", ".toc",
    ".share", ".social", ".newsletter", ".related-posts", ".comments", "#comments",
]
MIN_IMAGE_PX = 48
MIN_SVG_CHARS = 400
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) reader-fetch/0.1"


def clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" +([.,;:])", r"\1", text)


def inline(node) -> str:
    """Render inline content, keeping emphasis markers and dropping footnote markers."""
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return str(node)
    if not isinstance(node, Tag):
        return ""
    if node.name == "br":
        return " "
    if node.name == "sup" and re.fullmatch(r"\[?\d+\]?", clean(node.get_text())):
        return ""
    if node.name in ("svg", "img", "picture"):
        return ""
    classes = node.get("class") or []
    if "footnote-ref" in classes or node.get("role") == "doc-noteref":
        return ""
    # Parenthetical citations are noise when read aloud; narrative ones keep the author's name outside the span.
    if "citation" in classes and node.get_text().lstrip().startswith("("):
        return ""
    if node.name == "math":
        tex = node.find("annotation", encoding="application/x-tex")
        return f" ${clean(tex.get_text())}$ " if tex else node.get_text()
    body = "".join(inline(c) for c in node.children)
    if node.name in ("em", "i") and body.strip():
        return f"*{body.strip()}*"
    if node.name in ("strong", "b") and body.strip():
        return f"**{body.strip()}**"
    return body


def has_block_child(el: Tag) -> bool:
    return any(isinstance(d, Tag) and d.name in BLOCK_TAGS for d in el.descendants)


class Extractor:
    def __init__(self, base_url: str, outdir: Path, client: httpx.Client):
        self.base_url = base_url
        self.outdir = outdir
        self.figdir = outdir / "figures"
        self.client = client
        self.blocks: list[str] = []
        self.figures = 0

    def add(self, text: str):
        text = text.strip()
        if text:
            self.blocks.append(text)

    def figure_marker(self, file: str | None, alt: str, caption: str, note: str = ""):
        self.figures += 1
        parts = [f"FIGURE {self.figures}"]
        if file:
            parts.append(f"file: {file}")
        if alt:
            parts.append(f"alt: {alt}")
        if caption:
            parts.append(f"caption: {caption}")
        if note:
            parts.append(f"note: {note}")
        self.add("[[" + " | ".join(parts) + "]]")

    def save_bytes(self, data: bytes, ext: str) -> str:
        self.figdir.mkdir(parents=True, exist_ok=True)
        name = f"fig-{self.figures + 1:02d}{ext}"
        (self.figdir / name).write_bytes(data)
        return f"figures/{name}"

    def image_source(self, img: Tag) -> str | None:
        for attr in ("data-src", "data-original", "data-lazy-src", "src"):
            if img.get(attr):
                return img[attr]
        srcset = img.get("srcset") or img.get("data-srcset")
        if srcset:
            return srcset.split(",")[-1].strip().split(" ")[0]
        return None

    def handle_image(self, img: Tag, caption: str = ""):
        for dim in ("width", "height"):
            value = re.sub(r"\D", "", str(img.get(dim, "")))
            if value and int(value) < MIN_IMAGE_PX:
                return
        src = self.image_source(img)
        alt = clean(img.get("alt", ""))
        if not src:
            return
        try:
            if src.startswith("data:"):
                header, payload = src.split(",", 1)
                if "base64" not in header:
                    return
                data = base64.b64decode(payload)
                ext = mimetypes.guess_extension(header[5:].split(";")[0]) or ".bin"
            else:
                url = urljoin(self.base_url, src)
                resp = self.client.get(url)
                resp.raise_for_status()
                data = resp.content
                ctype = resp.headers.get("content-type", "").split(";")[0]
                ext = Path(urlparse(url).path).suffix or mimetypes.guess_extension(ctype) or ".bin"
        except Exception as exc:
            self.figure_marker(None, alt, caption, f"download failed: {exc}")
            return
        if len(data) < 200:
            return
        file = self.save_bytes(data, ext.lower())
        if ext.lower() == ".svg":
            file = self.rasterize(self.outdir / file) or file
        self.figure_marker(file, alt, caption)

    def rasterize(self, svg_path: Path) -> str | None:
        try:
            import cairosvg

            png = svg_path.with_suffix(".png")
            cairosvg.svg2png(url=str(svg_path), write_to=str(png), output_width=1400)
            return f"figures/{png.name}"
        except Exception:
            return None

    def handle_svg(self, svg: Tag, caption: str = ""):
        markup = str(svg)
        if len(markup) < MIN_SVG_CHARS:
            return
        if "xmlns" not in svg.attrs:
            markup = markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
        title = svg.find("title")
        alt = clean(svg.get("aria-label", "") or (title.get_text() if title else ""))
        file = self.save_bytes(markup.encode(), ".svg")
        file = self.rasterize(self.outdir / file) or file
        self.figure_marker(file, alt, caption)

    def handle_figure(self, fig: Tag):
        cap = fig.find("figcaption")
        caption = clean(inline(cap)) if cap else ""
        visuals = fig.find_all(["img", "svg"])
        table = fig.find("table")
        if visuals:
            for visual in visuals:
                if visual.name == "img":
                    self.handle_image(visual, caption)
                else:
                    self.handle_svg(visual, caption)
        elif table:
            self.handle_table(table, caption)
        elif fig.find("canvas"):
            self.figure_marker(None, "", caption, "drawn by script; no image available")
        else:
            for child in fig.children:
                self.walk(child)

    def handle_table(self, table: Tag, caption: str = ""):
        cap = table.find("caption")
        caption = caption or (clean(inline(cap)) if cap else "")
        for img in table.find_all("img"):
            self.handle_image(img, clean(inline(img.find_parent(["td", "th"]) or img)))
        rows = []
        for tr in table.find_all("tr"):
            cells = [clean(inline(c)).replace("|", "/") for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            return
        width = max(len(r) for r in rows)
        lines = [f"[[TABLE | caption: {caption}]]" if caption else "[[TABLE]]"]
        for i, row in enumerate(rows):
            row += [""] * (width - len(row))
            lines.append("| " + " | ".join(row) + " |")
            if i == 0:
                lines.append("|" + " --- |" * width)
        self.add("\n".join(lines))

    def handle_list(self, lst: Tag, depth: int = 0):
        lines = []
        for n, li in enumerate(lst.find_all("li", recursive=False), 1):
            nested = li.find_all(["ul", "ol"], recursive=False)
            for sub in nested:
                sub.extract()
            bullet = f"{n}." if lst.name == "ol" else "-"
            lines.append("  " * depth + f"{bullet} {clean(inline(li))}")
            for sub in nested:
                lines.append(self.handle_list(sub, depth + 1))
        text = "\n".join(l for l in lines if l.strip())
        if depth == 0:
            self.add(text)
        return text

    def walk(self, node):
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            self.add(clean(str(node)))
            return
        if not isinstance(node, Tag):
            return
        name = node.name
        if name == "math":
            self.add(clean(inline(node)))
        elif "footnotes" in (node.get("class") or []) or node.get("role") == "doc-endnotes":
            for item in node.find_all("li") or [node]:
                for back in item.select(".footnote-back"):
                    back.decompose()
                self.add("[[FOOTNOTE]] " + clean(inline(item)))
        elif re.fullmatch(r"h[1-6]", name):
            self.add("#" * int(name[1]) + " " + clean(inline(node)))
        elif name == "p":
            for visual in node.find_all(["img", "svg"]):
                self.walk(visual)
            self.add(clean(inline(node)))
        elif name in ("ul", "ol"):
            self.handle_list(node)
        elif name == "blockquote":
            self.add("> " + clean(inline(node)))
        elif name == "pre":
            self.add("```\n" + node.get_text().strip("\n") + "\n```")
        elif name == "table":
            self.handle_table(node)
        elif name == "figure":
            self.handle_figure(node)
        elif name == "picture":
            img = node.find("img")
            if img:
                self.handle_image(img)
        elif name == "img":
            self.handle_image(node)
        elif name == "svg":
            self.handle_svg(node)
        elif name == "canvas":
            self.figure_marker(None, clean(node.get("aria-label", "")), "", "drawn by script; no image available")
        elif name == "hr":
            self.add("---")
        elif has_block_child(node):
            for child in node.children:
                self.walk(child)
        else:
            self.add(clean(inline(node)))


def pick_root(soup: BeautifulSoup) -> Tag:
    for selector in ("article", "main", "[role=main]"):
        found = soup.select(selector)
        if found:
            return max(found, key=lambda el: len(el.get_text()))
    body = soup.body or soup
    for tag in body.find_all(["header", "footer", "aside"]):
        tag.decompose()
    return body


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    url, outdir = sys.argv[1], article_dir(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(follow_redirects=True, timeout=30, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        (outdir / "page.html").write_text(resp.text)
        soup = BeautifulSoup(resp.text, "lxml")
        title = clean(soup.title.get_text()) if soup.title else ""
        for tag in soup.find_all(DROP_TAGS):
            tag.decompose()
        root = pick_root(soup)
        for tag in root.find_all("footer") + root.select(",".join(DROP_SELECTORS)):
            if not tag.decomposed:
                tag.decompose()
        extractor = Extractor(str(resp.url), outdir, client)
        extractor.walk(root)

    header = f"<!-- source: {resp.url} -->\n<!-- page title: {title} -->\n\n"
    (outdir / "article.md").write_text(header + "\n\n".join(extractor.blocks) + "\n")
    words = sum(len(b.split()) for b in extractor.blocks)
    print(f"{outdir / 'article.md'}: {len(extractor.blocks)} blocks, ~{words} words, {extractor.figures} figures")


if __name__ == "__main__":
    main()
