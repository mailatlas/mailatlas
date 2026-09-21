from __future__ import annotations

import base64
import html
import os
import posixpath
import re
import urllib.parse
from collections.abc import Mapping
from html.parser import HTMLParser
from pathlib import Path


_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_ALLOWED_TAGS = {
    "a",
    "abbr",
    "address",
    "article",
    "aside",
    "b",
    "bdi",
    "bdo",
    "blockquote",
    "br",
    "caption",
    "cite",
    "code",
    "col",
    "colgroup",
    "dd",
    "del",
    "details",
    "dfn",
    "div",
    "dl",
    "dt",
    "em",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "i",
    "img",
    "ins",
    "kbd",
    "li",
    "main",
    "mark",
    "ol",
    "p",
    "pre",
    "q",
    "s",
    "samp",
    "section",
    "small",
    "span",
    "strong",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
    "var",
    "wbr",
}
_DROP_WITH_CONTENT_TAGS = {
    "applet",
    "audio",
    "canvas",
    "embed",
    "iframe",
    "math",
    "object",
    "script",
    "svg",
    "template",
    "video",
}
_STRUCTURAL_TAGS = {"body", "html"}
_GLOBAL_ATTRIBUTES = {"class", "id", "lang", "style", "title"}
_TAG_ATTRIBUTES = {
    "a": {"href"},
    "blockquote": {"dir"},
    "col": {"span", "width"},
    "colgroup": {"span", "width"},
    "del": {"datetime"},
    "img": {"alt", "height", "src", "width"},
    "ins": {"datetime"},
    "li": {"value"},
    "ol": {"reversed", "start", "type"},
    "q": {"dir"},
    "table": {"align", "border", "cellpadding", "cellspacing", "width"},
    "tbody": {"align", "valign"},
    "td": {"align", "colspan", "height", "rowspan", "valign", "width"},
    "tfoot": {"align", "valign"},
    "th": {"align", "colspan", "height", "rowspan", "scope", "valign", "width"},
    "thead": {"align", "valign"},
    "tr": {"align", "valign"},
}
_SAFE_IMAGE_MEDIA_TYPES = {
    "image/avif",
    "image/bmp",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/webp",
}
_MAX_EMBEDDED_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_EMBEDDED_IMAGES_TOTAL_BYTES = 25 * 1024 * 1024
_SAFE_STYLE_PROPERTIES = {
    "align-content",
    "align-items",
    "align-self",
    "background-color",
    "border",
    "border-bottom",
    "border-bottom-color",
    "border-bottom-left-radius",
    "border-bottom-right-radius",
    "border-bottom-style",
    "border-bottom-width",
    "border-collapse",
    "border-color",
    "border-left",
    "border-left-color",
    "border-left-style",
    "border-left-width",
    "border-radius",
    "border-right",
    "border-right-color",
    "border-right-style",
    "border-right-width",
    "border-spacing",
    "border-style",
    "border-top",
    "border-top-color",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-top-style",
    "border-top-width",
    "border-width",
    "bottom",
    "box-sizing",
    "break-after",
    "break-before",
    "break-inside",
    "caption-side",
    "clear",
    "color",
    "direction",
    "display",
    "empty-cells",
    "float",
    "font",
    "font-family",
    "font-size",
    "font-stretch",
    "font-style",
    "font-variant",
    "font-weight",
    "height",
    "justify-content",
    "left",
    "letter-spacing",
    "line-height",
    "list-style-position",
    "list-style-type",
    "margin",
    "margin-bottom",
    "margin-left",
    "margin-right",
    "margin-top",
    "max-height",
    "max-width",
    "min-height",
    "min-width",
    "object-fit",
    "opacity",
    "orphans",
    "outline",
    "outline-color",
    "outline-style",
    "outline-width",
    "overflow",
    "overflow-wrap",
    "overflow-x",
    "overflow-y",
    "padding",
    "padding-bottom",
    "padding-left",
    "padding-right",
    "padding-top",
    "page-break-after",
    "page-break-before",
    "page-break-inside",
    "position",
    "right",
    "table-layout",
    "text-align",
    "text-decoration",
    "text-indent",
    "text-overflow",
    "text-transform",
    "top",
    "unicode-bidi",
    "vertical-align",
    "white-space",
    "widows",
    "width",
    "word-break",
    "word-spacing",
}
_CSS_UNSAFE_VALUE_RE = re.compile(
    r"(?:url|expression|image|image-set|cross-fade|element)\s*\(|(?:javascript|vbscript|data|file|https?):",
    flags=re.IGNORECASE,
)
_CSS_SAFE_SELECTOR_RE = re.compile(r"^[A-Za-z0-9\s.,#*:\[\]=\"'~|^$()+>_-]+$")
_CONTROL_CHARACTER_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ASCII_LOWER_TRANSLATION = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_BASE_STYLE = """
body { color: #1e293b; font-family: Arial, Helvetica, sans-serif; line-height: 1.5; margin: 24px auto; max-width: 900px; padding: 0 20px; }
img { height: auto; max-width: 100%; }
table { border-collapse: collapse; max-width: 100%; }
td, th { vertical-align: top; }
pre { overflow-wrap: anywhere; white-space: pre-wrap; }
""".strip()


def _has_expected_image_signature(media_type: str, content: bytes) -> bool:
    if media_type == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if media_type == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")
    if media_type == "image/gif":
        return content.startswith((b"GIF87a", b"GIF89a"))
    if media_type == "image/webp":
        return len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP"
    if media_type == "image/bmp":
        return content.startswith(b"BM")
    if media_type == "image/avif":
        return len(content) >= 16 and content[4:8] == b"ftyp" and content[8:12] in {b"avif", b"avis"}
    return False


def _remove_css_comments(value: str) -> str | None:
    parts: list[str] = []
    cursor = 0
    while True:
        comment_start = value.find("/*", cursor)
        if comment_start < 0:
            parts.append(value[cursor:])
            return "".join(parts)
        parts.append(value[cursor:comment_start])
        comment_end = value.find("*/", comment_start + 2)
        if comment_end < 0:
            return None
        cursor = comment_end + 2


def _sanitize_css_declarations(value: str) -> str:
    uncommented = _remove_css_comments(value)
    if uncommented is None:
        return ""

    sanitized: list[str] = []
    for declaration in uncommented.split(";"):
        if ":" not in declaration:
            continue
        property_name, property_value = declaration.split(":", 1)
        normalized_name = property_name.strip().lower()
        normalized_value = property_value.strip()
        if normalized_name not in _SAFE_STYLE_PROPERTIES or not normalized_value:
            continue
        if (
            "\\" in normalized_value
            or "@" in normalized_value
            or "<" in normalized_value
            or ">" in normalized_value
            or "{" in normalized_value
            or "}" in normalized_value
            or _CONTROL_CHARACTER_RE.search(normalized_value)
            or _CSS_UNSAFE_VALUE_RE.search(normalized_value)
        ):
            continue
        sanitized.append(f"{normalized_name}: {normalized_value}")
    return "; ".join(sanitized)


def _sanitize_stylesheet(value: str) -> str:
    uncommented = _remove_css_comments(value)
    if uncommented is None:
        return ""

    rules: list[str] = []
    cursor = 0
    while True:
        opening_brace = uncommented.find("{", cursor)
        if opening_brace < 0:
            break
        closing_brace = uncommented.find("}", opening_brace + 1)
        if closing_brace < 0:
            break
        selector = uncommented[cursor:opening_brace]
        declarations = uncommented[opening_brace + 1 : closing_brace]
        cursor = closing_brace + 1
        if "{" in declarations or "}" in selector:
            continue
        normalized_selector = " ".join(selector.split())
        if (
            not normalized_selector
            or normalized_selector.startswith("@")
            or "\\" in normalized_selector
            or "<" in normalized_selector
            or ">" in normalized_selector
            or len(normalized_selector) > 500
            or not _CSS_SAFE_SELECTOR_RE.fullmatch(normalized_selector)
        ):
            continue
        sanitized_declarations = _sanitize_css_declarations(declarations)
        if sanitized_declarations:
            rules.append(f"{normalized_selector} {{ {sanitized_declarations}; }}")
    return "\n".join(rules)


def _sanitize_link(value: str) -> str | None:
    normalized = value.strip()
    if not normalized or _CONTROL_CHARACTER_RE.search(normalized) or "\\" in normalized:
        return None
    if normalized.startswith("#"):
        return normalized
    if normalized.startswith("//"):
        return None

    try:
        parsed = urllib.parse.urlsplit(normalized)
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"} and parsed.netloc:
        return normalized
    if scheme == "mailto" and parsed.path:
        return normalized
    return None


def _protect_closed_title_content(value: str) -> str:
    lowered = value.translate(_ASCII_LOWER_TRANSLATION)
    parts: list[str] = []
    cursor = 0
    while True:
        title_start = lowered.find("<title", cursor)
        if title_start < 0:
            parts.append(value[cursor:])
            return "".join(parts)
        boundary_index = title_start + len("<title")
        if boundary_index < len(value) and not (value[boundary_index].isspace() or value[boundary_index] == ">"):
            parts.append(value[cursor:boundary_index])
            cursor = boundary_index
            continue
        opening_end = lowered.find(">", boundary_index)
        if opening_end < 0:
            parts.append(value[cursor:])
            return "".join(parts)
        closing_start = lowered.find("</title>", opening_end + 1)
        if closing_start < 0:
            parts.append(value[cursor:])
            return "".join(parts)
        closing_end = closing_start + len("</title>")
        parts.append(value[cursor : opening_end + 1])
        parts.append(value[opening_end + 1 : closing_start].replace("<", "&lt;"))
        parts.append(value[closing_start:closing_end])
        cursor = closing_end


class _AssetResolver:
    def __init__(
        self,
        source_path: Path,
        allowed_assets: Mapping[Path, str],
    ) -> None:
        self._source_directory = source_path.expanduser().resolve().parent
        self._allowed_assets: dict[Path, str] = {}
        for path, media_type in allowed_assets.items():
            normalized_media_type = media_type.lower().split(";", 1)[0].strip()
            resolved_path = path.expanduser().resolve()
            if normalized_media_type not in _SAFE_IMAGE_MEDIA_TYPES or not resolved_path.is_file():
                continue
            self._allowed_assets[resolved_path] = normalized_media_type
        self._asset_references: dict[str, Path] = {}
        for path in self._allowed_assets:
            try:
                relative_reference = os.path.relpath(path, self._source_directory)
            except ValueError:
                continue
            self._asset_references[posixpath.normpath(relative_reference.replace("\\", "/"))] = path
        self._embedded_cache: dict[Path, str] = {}
        self._rejected_assets: set[Path] = set()
        self._embedded_bytes = 0

    def resolve(self, value: str) -> str | None:
        normalized = value.strip().replace("\\", "/")
        if (
            not normalized
            or normalized.startswith("//")
            or _CONTROL_CHARACTER_RE.search(normalized)
        ):
            return None

        try:
            parsed = urllib.parse.urlsplit(normalized)
        except ValueError:
            return None
        if parsed.scheme or parsed.netloc:
            return None

        decoded_path = urllib.parse.unquote(parsed.path).replace("\\", "/")
        if (
            not decoded_path
            or "\x00" in decoded_path
            or decoded_path.startswith("/")
            or re.match(r"^[A-Za-z]:", decoded_path)
        ):
            return None
        candidate = self._asset_references.get(posixpath.normpath(decoded_path))
        if candidate is None:
            return None
        media_type = self._allowed_assets.get(candidate)
        if media_type is None:
            return None

        cached = self._embedded_cache.get(candidate)
        if cached is not None:
            return cached
        if candidate in self._rejected_assets:
            return None
        try:
            if candidate.stat().st_size > _MAX_EMBEDDED_IMAGE_BYTES:
                self._rejected_assets.add(candidate)
                return None
            content = candidate.read_bytes()
        except OSError:
            self._rejected_assets.add(candidate)
            return None
        if (
            len(content) > _MAX_EMBEDDED_IMAGE_BYTES
            or self._embedded_bytes + len(content) > _MAX_EMBEDDED_IMAGES_TOTAL_BYTES
            or not _has_expected_image_signature(media_type, content)
        ):
            self._rejected_assets.add(candidate)
            return None
        encoded = base64.b64encode(content).decode("ascii")
        reference = f"data:{media_type};base64,{encoded}"
        self._embedded_cache[candidate] = reference
        self._embedded_bytes += len(content)
        return reference


class _SanitizingHtmlParser(HTMLParser):
    def __init__(self, asset_resolver: _AssetResolver) -> None:
        super().__init__(convert_charrefs=True)
        self._asset_resolver = asset_resolver
        self._body_parts: list[str] = []
        self._open_tags: list[str] = []
        self._open_tag_counts: dict[str, int] = {}
        self._blocked_tags: list[str] = []
        self._blocked_tag_counts: dict[str, int] = {}
        self._head_depth = 0
        self._style_parts: list[str] | None = None
        self._styles: list[str] = []
        self._title_parts: list[str] | None = None
        self._has_body_content = False
        self.title = "MailAtlas email export"

    @property
    def body(self) -> str:
        while self._open_tags:
            popped = self._open_tags.pop()
            self._decrement_count(self._open_tag_counts, popped)
            self._body_parts.append(f"</{popped}>")
        return "".join(self._body_parts)

    @property
    def stylesheet(self) -> str:
        return "\n".join(style for style in self._styles if style)

    @property
    def needs_text_fallback(self) -> bool:
        return not self._has_body_content

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized_tag = tag.lower()
        if self._blocked_tags:
            if normalized_tag not in _VOID_TAGS:
                self._blocked_tags.append(normalized_tag)
                self._blocked_tag_counts[normalized_tag] = self._blocked_tag_counts.get(normalized_tag, 0) + 1
            return
        if normalized_tag in _DROP_WITH_CONTENT_TAGS:
            if normalized_tag not in _VOID_TAGS:
                self._blocked_tags.append(normalized_tag)
                self._blocked_tag_counts[normalized_tag] = self._blocked_tag_counts.get(normalized_tag, 0) + 1
            return
        if normalized_tag == "body":
            self._head_depth = 0
            self._style_parts = None
            if self._title_parts is not None:
                candidate = " ".join("".join(self._title_parts).split())
                if candidate:
                    self.title = candidate
                self._title_parts = None
            return
        if normalized_tag == "head":
            self._head_depth += 1
            return
        if normalized_tag == "style":
            self._style_parts = []
            return
        if normalized_tag == "title":
            self._title_parts = []
            return
        if normalized_tag in _STRUCTURAL_TAGS or normalized_tag not in _ALLOWED_TAGS:
            return
        if self._head_depth:
            return

        sanitized_attrs = self._sanitize_attributes(normalized_tag, attrs)
        rendered_attrs = "".join(
            f' {name}="{html.escape(value, quote=True)}"' for name, value in sanitized_attrs
        )
        self._body_parts.append(f"<{normalized_tag}{rendered_attrs}>")
        if normalized_tag == "hr" or (
            normalized_tag == "img"
            and any(name == "src" or (name == "alt" and value.strip()) for name, value in sanitized_attrs)
        ):
            self._has_body_content = True
        if normalized_tag not in _VOID_TAGS:
            self._open_tags.append(normalized_tag)
            self._open_tag_counts[normalized_tag] = self._open_tag_counts.get(normalized_tag, 0) + 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        normalized_tag = tag.lower()
        if self._blocked_tags:
            if self._blocked_tag_counts.get(normalized_tag, 0):
                while self._blocked_tags:
                    popped = self._blocked_tags.pop()
                    self._decrement_count(self._blocked_tag_counts, popped)
                    if popped == normalized_tag:
                        break
            return
        if normalized_tag == "style" and self._style_parts is not None:
            sanitized = _sanitize_stylesheet("".join(self._style_parts))
            if sanitized:
                self._styles.append(sanitized)
            self._style_parts = None
            return
        if normalized_tag == "title" and self._title_parts is not None:
            candidate = " ".join("".join(self._title_parts).split())
            if candidate:
                self.title = candidate
            self._title_parts = None
            return
        if normalized_tag == "head":
            self._head_depth = max(0, self._head_depth - 1)
            return
        if normalized_tag in _STRUCTURAL_TAGS or normalized_tag not in _ALLOWED_TAGS:
            return
        if not self._open_tag_counts.get(normalized_tag, 0):
            return

        while self._open_tags:
            popped = self._open_tags.pop()
            self._decrement_count(self._open_tag_counts, popped)
            self._body_parts.append(f"</{popped}>")
            if popped == normalized_tag:
                break

    def handle_data(self, data: str) -> None:
        if self._blocked_tags:
            return
        if self._style_parts is not None:
            self._style_parts.append(data)
            return
        if self._title_parts is not None:
            self._title_parts.append(data)
            return
        if self._head_depth:
            return
        self._body_parts.append(html.escape(data, quote=False))
        if data.strip():
            self._has_body_content = True

    def _sanitize_attributes(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> list[tuple[str, str]]:
        allowed_names = _GLOBAL_ATTRIBUTES | _TAG_ATTRIBUTES.get(tag, set())
        sanitized: list[tuple[str, str]] = []
        seen: set[str] = set()
        for raw_name, raw_value in attrs:
            name = raw_name.lower()
            if name in seen or name not in allowed_names:
                continue
            seen.add(name)
            value = raw_value or ""
            if name == "src":
                resolved = self._asset_resolver.resolve(value)
                if resolved is not None:
                    sanitized.append((name, resolved))
                continue
            if name == "href":
                safe_link = _sanitize_link(value)
                if safe_link is not None:
                    sanitized.append((name, safe_link))
                continue
            if name == "style":
                safe_style = _sanitize_css_declarations(value)
                if safe_style:
                    sanitized.append((name, safe_style))
                continue
            if name == "dir":
                normalized_dir = value.strip().lower()
                if normalized_dir in {"auto", "ltr", "rtl"}:
                    sanitized.append((name, normalized_dir))
                continue
            if not _CONTROL_CHARACTER_RE.search(value):
                sanitized.append((name, value))
        return sanitized

    @staticmethod
    def _decrement_count(counts: dict[str, int], tag: str) -> None:
        remaining = counts[tag] - 1
        if remaining:
            counts[tag] = remaining
        else:
            del counts[tag]


def sanitize_html_document(
    html_content: str,
    *,
    source_path: str | Path,
    allowed_assets: Mapping[Path, str] | None = None,
    fallback_text: str | None = None,
) -> str:
    """Return inert, presentation-oriented HTML suitable for export or PDF rendering."""

    source = Path(source_path).expanduser().resolve()
    resolver = _AssetResolver(source, allowed_assets or {})
    parser = _SanitizingHtmlParser(resolver)
    parser.feed(_protect_closed_title_content(html_content))
    parser.close()

    content_security_policy = (
        "default-src 'none'; "
        "img-src data:; "
        "style-src 'unsafe-inline'; "
        "script-src 'none'; connect-src 'none'; font-src 'none'; media-src 'none'; "
        "object-src 'none'; frame-src 'none'; child-src 'none'; worker-src 'none'; "
        "base-uri 'none'; form-action 'none'"
    )
    source_styles = parser.stylesheet
    stylesheet = _BASE_STYLE if not source_styles else f"{_BASE_STYLE}\n{source_styles}"
    rendered_body = parser.body
    if parser.needs_text_fallback and fallback_text:
        paragraphs = [
            f"<p>{html.escape(paragraph.strip())}</p>"
            for paragraph in fallback_text.split("\n\n")
            if paragraph.strip()
        ]
        rendered_body = "".join(paragraphs) or "<p>No body text available.</p>"

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        f'  <meta http-equiv="Content-Security-Policy" content="{html.escape(content_security_policy, quote=True)}">\n'
        f"  <title>{html.escape(parser.title)}</title>\n"
        f"  <style>{stylesheet}</style>\n"
        "</head>\n"
        f"<body>{rendered_body}</body>\n"
        "</html>\n"
    )
