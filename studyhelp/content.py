from __future__ import annotations

import html
import io
import json
import posixpath
import re
import string
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader


MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024
REQUEST_TIMEOUT = 18
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@dataclass
class ExtractedSource:
    requested_type: str
    resolved_type: str
    source_url: str
    final_url: str
    title: str
    text: str
    metadata: dict[str, object] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "requestedType": self.requested_type,
            "resolvedType": self.resolved_type,
            "sourceUrl": self.source_url,
            "finalUrl": self.final_url,
            "title": self.title,
            "metadata": self.metadata,
            "notes": self.notes,
            "charactersExtracted": len(self.text or ""),
        }


class SimpleHTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.description = ""
        self._capture_title = False
        self._skip_depth = 0
        self.blocks: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._current_href = ""
        self._in_collect_tag = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
            return
        if tag == "title":
            self._capture_title = True
        if tag in {"p", "li", "h1", "h2", "h3", "article", "section", "summary"}:
            self._in_collect_tag = True
        if tag == "meta":
            meta_name = (attrs_dict.get("name") or attrs_dict.get("property") or "").lower()
            if meta_name in {"description", "og:description", "twitter:description"}:
                content = (attrs_dict.get("content") or "").strip()
                if content and not self.description:
                    self.description = content
            if meta_name in {"og:title", "twitter:title"}:
                content = (attrs_dict.get("content") or "").strip()
                if content and not self.title:
                    self.title = content
        if tag == "a":
            self._current_href = attrs_dict.get("href") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._capture_title = False
        if tag in {"p", "li", "h1", "h2", "h3", "article", "section", "summary"}:
            self._in_collect_tag = False
        if tag == "a":
            self._current_href = ""

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        clean = re.sub(r"\s+", " ", data).strip()
        if not clean:
            return
        if self._capture_title and not self.title:
            self.title = clean
        if self._current_href:
            self.links.append((clean, self._current_href))
        if self._in_collect_tag:
            self.blocks.append(clean)


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _decoded_path_name(url: str) -> Path:
    parsed = urllib.parse.urlparse(url)
    return Path(urllib.parse.unquote(parsed.path))


def _decoded_basename(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return posixpath.basename(urllib.parse.unquote(parsed.path))


def _upload_url(file_name: str) -> str:
    safe_name = urllib.parse.quote(file_name or "uploaded-file")
    return f"upload:///{safe_name}"


def _guess_type(path_or_url: str, content_type: str, requested_type: str) -> str:
    lowered = (requested_type or "").strip().lower()
    if lowered and lowered not in {"auto", "link"}:
        return lowered

    mime = (content_type or "").lower()
    path = urllib.parse.urlparse(path_or_url).path.lower()
    if "pdf" in mime or path.endswith(".pdf"):
        return "pdf"
    if "zip" in mime or path.endswith(".zip"):
        return "archive"
    if (
        mime.startswith("text/")
        or "json" in mime
        or "markdown" in mime
        or "csv" in mime
        or re.search(r"\.(txt|md|json|csv)$", path)
    ):
        return "text"
    if mime.startswith("image/") or re.search(r"\.(png|jpg|jpeg|gif|webp|bmp)$", path):
        return "image"
    if mime.startswith("audio/") or re.search(r"\.(mp3|wav|m4a|ogg|aac|flac)$", path):
        return "audio"
    if mime.startswith("video/") or re.search(r"\.(mp4|mov|avi|mkv|webm)$", path):
        return "video"
    if "youtube.com" in path_or_url or "youtu.be" in path_or_url:
        return "video"
    if "html" in mime or not mime:
        return "web"
    return "web"


def _is_local_path(value: str) -> bool:
    candidate = value.strip()
    if not candidate:
        return False
    lowered = candidate.lower()
    if lowered.startswith("file:///"):
        return True
    if re.match(r"^[A-Za-z]:[\\/]", candidate):
        return True
    if candidate.startswith((".\\", "..\\", "./", "../", "\\", "/")):
        return True

    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme in {"http", "https"}:
        return False
    if parsed.scheme and len(parsed.scheme) == 1 and parsed.scheme in string.ascii_letters and parsed.path.startswith(("\\", "/")):
        return True
    if parsed.scheme:
        return False
    return Path(candidate).expanduser().exists()


def _normalize_remote_url(source: str) -> str:
    parsed = urllib.parse.urlparse(source)
    if parsed.scheme:
        return source
    if _is_local_path(source):
        return source
    return f"https://{source}"


def _load_local_file(source: str) -> tuple[bytes, str, str]:
    if source.startswith("file:///"):
        parsed = urllib.parse.urlparse(source)
        path = urllib.request.url2pathname(parsed.path)
    else:
        path = source
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Local file not found: {file_path}")
    if file_path.stat().st_size > MAX_DOWNLOAD_BYTES:
        raise ValueError("Local file is too large for the demo app.")
    data = file_path.read_bytes()
    return data, file_path.as_uri(), _content_type_from_path(file_path)


def _content_type_from_path(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".pdf": "application/pdf",
        ".zip": "application/zip",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".html": "text/html",
        ".htm": "text/html",
        ".json": "application/json",
        ".csv": "text/csv",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".mp4": "video/mp4",
    }.get(suffix, "application/octet-stream")


def _fetch_remote_bytes(url: str) -> tuple[bytes, str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        raw = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(raw) > MAX_DOWNLOAD_BYTES:
            raise ValueError("Remote file is too large for this demo.")
        content_type = response.headers.get_content_type() or response.headers.get("Content-Type", "")
        final_url = response.geturl()
    return raw, final_url, content_type


def _decode_bytes(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _extract_pdf(data: bytes) -> tuple[str, dict[str, object]]:
    reader = PdfReader(io.BytesIO(data))
    pages = []
    for page in reader.pages:
        pages.append((page.extract_text() or "").strip())
    text = "\n\n".join(page for page in pages if page)
    metadata = {
        "pageCount": len(reader.pages),
        "pdfMetadata": {str(key): str(value) for key, value in (reader.metadata or {}).items()},
    }
    return _normalize_text(text), metadata


def _extract_html(data: bytes) -> tuple[str, dict[str, object]]:
    parser = SimpleHTMLTextParser()
    decoded = _decode_bytes(data)
    parser.feed(decoded)
    blocks = [_normalize_text(block) for block in parser.blocks if len(_normalize_text(block)) > 20]
    text = " ".join(blocks[:200])
    metadata = {
        "title": parser.title,
        "description": parser.description,
        "linkCount": len(parser.links),
    }
    if parser.description:
        text = f"{parser.description} {text}".strip()
    return _normalize_text(html.unescape(text)), metadata


def _extract_text_file(data: bytes) -> tuple[str, dict[str, object]]:
    decoded = _decode_bytes(data)
    normalized = _normalize_text(decoded)
    line_count = len([line for line in decoded.splitlines() if line.strip()])
    return normalized, {"lineCount": line_count}


def _extract_zip(data: bytes) -> tuple[str, dict[str, object], list[str]]:
    notes: list[str] = []
    snippets: list[str] = []
    files: list[dict[str, object]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            files.append({"name": info.filename, "size": info.file_size})
            lower = info.filename.lower()
            if info.file_size > MAX_DOWNLOAD_BYTES:
                notes.append(f"Skipped oversized archive entry: {info.filename}")
                continue
            if not re.search(r"\.(pdf|txt|md|html|htm|json|csv)$", lower):
                continue
            payload = archive.read(info)
            if lower.endswith(".pdf"):
                text, _ = _extract_pdf(payload)
            elif lower.endswith((".html", ".htm")):
                text, _ = _extract_html(payload)
            else:
                text, _ = _extract_text_file(payload)
            if text:
                snippets.append(f"From {info.filename}: {text[:1800]}")
    combined = " ".join(snippets)
    if not combined:
        notes.append("The archive was downloaded, but no readable text-heavy files were found inside it.")
    metadata = {"archiveEntries": files[:30], "entryCount": len(files)}
    return _normalize_text(combined), metadata, notes


def _parse_png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return None
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return width, height


def _parse_jpeg_size(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\xff\xd8"):
        return None
    index = 2
    while index < len(data) - 9:
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        if marker in {0xC0, 0xC1, 0xC2, 0xC3}:
            height = int.from_bytes(data[index + 5:index + 7], "big")
            width = int.from_bytes(data[index + 7:index + 9], "big")
            return width, height
        size = int.from_bytes(data[index + 2:index + 4], "big")
        index += 2 + size
    return None


def _extract_image_metadata(data: bytes, url: str) -> tuple[str, dict[str, object], list[str]]:
    notes = [
        "Offline mode can inspect image metadata, but deep visual understanding is limited without a multimodal model."
    ]
    dimensions = _parse_png_size(data) or _parse_jpeg_size(data)
    name = _decoded_basename(url) or "linked image"
    guessed_caption = re.sub(r"[-_]+", " ", Path(name).stem).strip() or "linked image"
    text = f"Image source: {guessed_caption}."
    metadata: dict[str, object] = {"fileName": name, "byteSize": len(data)}
    if dimensions:
        metadata["dimensions"] = {"width": dimensions[0], "height": dimensions[1]}
        text += f" Detected dimensions are {dimensions[0]} by {dimensions[1]} pixels."
    return _normalize_text(text), metadata, notes


def _extract_binary_stub(kind: str, url: str) -> tuple[str, dict[str, object], list[str]]:
    name = _decoded_basename(url) or f"{kind} source"
    notes = [
        f"Direct {kind} transcription is not available offline, so the app falls back to metadata and surrounding page text when possible."
    ]
    text = f"{kind.title()} source identified as {name}."
    metadata = {"fileName": name}
    return text, metadata, notes


def _extract_video_or_audio_page(url: str, kind: str) -> tuple[str, dict[str, object], list[str]]:
    data, final_url, content_type = _fetch_remote_bytes(url)
    resolved = _guess_type(final_url, content_type, kind)
    notes: list[str] = []
    if "youtube.com" in final_url or "youtu.be" in final_url:
        transcript, metadata, transcript_notes = _extract_youtube_transcript(final_url)
        notes.extend(transcript_notes)
        if transcript:
            return transcript, metadata, notes
    if "text/html" in content_type or resolved == "web":
        text, metadata = _extract_html(data)
        notes.append(f"Used page metadata and visible text from the {kind} landing page.")
        return text, metadata, notes
    stub_text, metadata, stub_notes = _extract_binary_stub(kind, final_url)
    notes.extend(stub_notes)
    return stub_text, metadata, notes


def _build_extracted_source(
    requested_type: str,
    source_label: str,
    final_url: str,
    content_type: str,
    data: bytes,
    *,
    local_source: bool = False,
    uploaded_source: bool = False,
    remote_fetch_url: str | None = None,
) -> ExtractedSource:
    resolved_type = _guess_type(final_url, content_type, requested_type)
    notes: list[str] = []
    metadata: dict[str, object] = {"contentType": content_type}
    title = ""
    text = ""

    if resolved_type == "pdf":
        text, extra = _extract_pdf(data)
        metadata.update(extra)
        title = _decoded_path_name(final_url).stem or "PDF document"
    elif resolved_type == "archive":
        text, extra, archive_notes = _extract_zip(data)
        metadata.update(extra)
        notes.extend(archive_notes)
        title = _decoded_path_name(final_url).name or "Compressed study bundle"
    elif resolved_type == "image":
        text, extra, image_notes = _extract_image_metadata(data, final_url)
        metadata.update(extra)
        notes.extend(image_notes)
        title = str(metadata.get("fileName", "Image source"))
    elif resolved_type in {"video", "audio"}:
        if local_source or uploaded_source:
            text, extra, media_notes = _extract_binary_stub(resolved_type, final_url)
            if uploaded_source:
                media_notes.append("Uploaded media files are supported as references, but offline transcription is limited.")
            elif local_source:
                media_notes.append("Local media files are supported as references, but offline transcription is limited.")
        else:
            text, extra, media_notes = _extract_video_or_audio_page(remote_fetch_url or source_label, resolved_type)
        metadata.update(extra)
        notes.extend(media_notes)
        title = str(extra.get("title") or extra.get("fileName") or f"{resolved_type.title()} source")
    elif resolved_type == "text":
        text, extra = _extract_text_file(data)
        metadata.update(extra)
        title = _decoded_path_name(final_url).name or "Text source"
    elif "html" in content_type or resolved_type == "web":
        text, extra = _extract_html(data)
        metadata.update(extra)
        title = str(extra.get("title") or "Web source")
        if extra.get("description"):
            notes.append("Summaries were built from visible page text plus the page description metadata.")
    else:
        text, extra = _extract_text_file(data)
        metadata.update(extra)
        title = _decoded_path_name(final_url).name or "Study source"

    if not text:
        text = "No readable text could be extracted from this source."
        notes.append("Extraction returned very little readable text, so some outputs may be generic.")

    return ExtractedSource(
        requested_type=requested_type,
        resolved_type=resolved_type,
        source_url=source_label,
        final_url=final_url,
        title=title,
        text=text,
        metadata=metadata,
        notes=notes,
    )


def _find_json_object(source: str, anchor: str) -> dict[str, object] | None:
    start = source.find(anchor)
    if start == -1:
        return None
    brace_start = source.find("{", start)
    if brace_start == -1:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace_start, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                snippet = source[brace_start:index + 1]
                try:
                    return json.loads(snippet)
                except json.JSONDecodeError:
                    return None
    return None


def _extract_youtube_transcript(url: str) -> tuple[str, dict[str, object], list[str]]:
    notes: list[str] = []
    watch_url = url
    if "youtu.be/" in url:
        video_id = url.rstrip("/").split("/")[-1]
        watch_url = f"https://www.youtube.com/watch?v={video_id}"
    request = urllib.request.Request(watch_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        html_page = _decode_bytes(response.read(MAX_DOWNLOAD_BYTES))
        final_url = response.geturl()

    player_response = _find_json_object(html_page, "ytInitialPlayerResponse")
    if not player_response:
        notes.append("Could not decode the YouTube player data, so the app fell back to page metadata.")
        text, metadata = _extract_html(html_page.encode("utf-8", errors="ignore"))
        return text, metadata, notes

    details = player_response.get("videoDetails", {})
    title = str(details.get("title", "")).strip()
    description = str(details.get("shortDescription", "")).strip()
    metadata = {"title": title, "description": description, "watchUrl": final_url}
    captions = (
        player_response.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    if not captions:
        notes.append("No public transcript track was available for this YouTube video.")
        return _normalize_text(f"{title}. {description}"), metadata, notes

    base_url = captions[0].get("baseUrl")
    if not base_url:
        notes.append("A transcript track existed, but it did not include a readable URL.")
        return _normalize_text(f"{title}. {description}"), metadata, notes

    transcript_request = urllib.request.Request(base_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(transcript_request, timeout=REQUEST_TIMEOUT) as response:
        transcript_xml = response.read(MAX_DOWNLOAD_BYTES)
    root = ElementTree.fromstring(transcript_xml)
    parts = []
    for node in root.findall(".//text"):
        if node.text:
            parts.append(html.unescape(node.text))
    transcript = _normalize_text(" ".join(parts))
    if description:
        transcript = _normalize_text(f"{title}. {description}. {transcript}")
    metadata["transcriptLength"] = len(transcript)
    notes.append("YouTube transcript detected and used for analysis.")
    return transcript, metadata, notes


def load_source(requested_type: str, source: str) -> ExtractedSource:
    source = source.strip()
    if not source:
        raise ValueError("Please provide a source URL or a local file path.")

    source = _normalize_remote_url(source)
    local_source = source.startswith("file:///") or _is_local_path(source)
    try:
        if local_source:
            data, final_url, content_type = _load_local_file(source)
        else:
            data, final_url, content_type = _fetch_remote_bytes(source)
    except urllib.error.HTTPError as error:
        raise ValueError(f"Could not fetch the source. HTTP {error.code}.") from error
    except urllib.error.URLError as error:
        raise ValueError(f"Could not reach the source URL: {error.reason}.") from error
    except FileNotFoundError as error:
        raise ValueError(str(error)) from error

    return _build_extracted_source(
        requested_type=requested_type,
        source_label=source,
        final_url=final_url,
        content_type=content_type,
        data=data,
        local_source=local_source,
        remote_fetch_url=source,
    )


def load_uploaded_file(
    requested_type: str,
    file_name: str,
    content_type: str,
    data: bytes,
) -> ExtractedSource:
    if not data:
        raise ValueError("The uploaded file was empty.")
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ValueError("Uploaded file is too large for the demo app.")
    final_url = _upload_url(file_name)
    return _build_extracted_source(
        requested_type=requested_type,
        source_label=file_name or "uploaded file",
        final_url=final_url,
        content_type=content_type or _content_type_from_path(Path(file_name or "upload.bin")),
        data=data,
        uploaded_source=True,
    )
