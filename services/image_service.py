"""Educational photograph retrieval service (Wikimedia Commons + optional Unsplash)."""

from __future__ import annotations

import hashlib
import io
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from PIL import Image, ImageOps

USER_AGENT = "PaperPilotStudio/2.0 (Educational PDF Generator; contact: akshitdhiman2004d@gmail.com)"
REQUEST_TIMEOUT = 10
DOWNLOAD_TIMEOUT = 15
MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024  # 8 MB cap per photo
TARGET_MAX_WIDTH = 1280
TARGET_MAX_HEIGHT = 820
JPEG_QUALITY = 84

# Terms that commonly produce irrelevant or non-photographic Wikimedia files
BANNED_TITLE_TERMS = (
    "logo",
    "icon",
    "flag",
    "coat of arms",
    "seal of",
    "emblem",
    "map of",
    "svg",
    "screenshot",
    "diagram",
    "chart",
    "graph",
    "poster",
    "book cover",
    "stamp",
    "signature",
    "coin",
    "banner",
    "button",
    "badge",
    "symbol",
    "wordmark",
    "vector",
    "cartoon",
    "clipart",
    "meme",
)

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "using",
    "photo", "image", "picture", "photograph", "illustration", "modern", "concept",
    "system", "overview", "introduction", "chapter", "section", "high", "quality",
    "view", "close", "up", "showing", "digital", "technology", "based", "data",
}

ALLOWED_LICENSE_HINTS = (
    "cc0",
    "cc-by",
    "cc by",
    "public domain",
    "pd-",
    "pd ",
    "attribution",
    "share alike",
    "gfdl",
    "unsplash",
    "free",
)


def _strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _extract_keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z]{3,}", (text or "").lower())
    return {w for w in words if w not in STOP_WORDS}


def _is_acceptable_license(license_str: str) -> bool:
    low = (license_str or "").lower().strip()
    if not low:
        return False
    # Reject explicitly non-commercial / no-derivatives if marked strictly restricted
    if "non-free" in low or "fair use" in low or "copyrighted" in low:
        return False
    return any(hint in low for hint in ALLOWED_LICENSE_HINTS)


def _score_candidate(title: str, description: str, keywords: set[str], width: int, height: int) -> float:
    low_title = (title or "").lower()
    low_desc = (description or "").lower()

    for banned in BANNED_TITLE_TERMS:
        if banned in low_title:
            return -10.0

    # Prefer landscape educational photos with good resolution
    if width < 480 or height < 320:
        return -10.0
    ratio = width / max(1, height)
    if ratio < 0.72 or ratio > 2.35:
        return -5.0

    title_words = _extract_keywords(low_title)
    desc_words = _extract_keywords(low_desc)

    score = 0.0
    if keywords:
        title_hits = len(keywords & title_words)
        desc_hits = len(keywords & desc_words)
        # Require at least one keyword overlap somewhere meaningful
        if title_hits == 0 and desc_hits == 0:
            return -1.0
        score += title_hits * 3.5 + min(desc_hits, 4) * 1.1
    else:
        score += 1.0

    # Slight preference for crisp landscape photos
    if 1.2 <= ratio <= 1.85:
        score += 1.2
    if width >= 900:
        score += 0.8
    if any(ext in low_title for ext in (".jpg", ".jpeg")):
        score += 0.5
    return score


def _search_wikimedia(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Search Wikimedia Commons API for freely licensed photographic files with retry on busy."""
    if not query or len(query.strip()) < 2:
        return []

    url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",  # File namespace
        "gsrsearch": query.strip(),
        "gsrlimit": str(max(6, min(limit, 12))),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1280",
    }
    headers = {"User-Agent": USER_AGENT}
    payload: dict[str, Any] = {}
    for attempt in range(2):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            payload = resp.json()
            err_code = str((payload.get("error") or {}).get("code") or "").lower()
            if err_code in ("cirrussearch-too-busy-error", "maxlag", "ratelimited") and attempt == 0:
                time.sleep(0.9)
                continue
            break
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
                continue
            return []

    pages = (payload.get("query") or {}).get("pages") or {}
    keywords = _extract_keywords(query)
    candidates: list[dict[str, Any]] = []

    for page in pages.values():
        title = page.get("title", "")
        ii_list = page.get("imageinfo") or []
        if not ii_list:
            continue
        info = ii_list[0]
        mime = (info.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue

        width = int(info.get("thumbwidth") or info.get("width") or 0)
        height = int(info.get("thumbheight") or info.get("height") or 0)
        orig_w = int(info.get("width") or width)
        orig_h = int(info.get("height") or height)
        img_url = info.get("thumburl") or info.get("url") or ""
        if not img_url or not img_url.startswith("http"):
            continue

        extmeta = info.get("extmetadata") or {}
        license_name = _strip_html((extmeta.get("LicenseShortName") or {}).get("value", ""))
        if not _is_acceptable_license(license_name):
            continue

        desc = _strip_html((extmeta.get("ImageDescription") or {}).get("value", ""))[:260]
        artist = _strip_html((extmeta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons Contributor"
        page_url = info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{quote(title)}"

        score = _score_candidate(title, desc, keywords, orig_w, orig_h)
        if score <= 0.5:
            continue

        candidates.append(
            {
                "url": img_url,
                "orig_url": info.get("url") or img_url,
                "title": title.replace("File:", "").strip(),
                "description": desc,
                "author": artist,
                "license": license_name or "CC / Wikimedia",
                "source_name": "Wikimedia Commons",
                "source_url": page_url,
                "width": width,
                "height": height,
                "score": score,
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def _search_wikipedia_pageimages(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """
    Reliable secondary educational photo source using Wikipedia PageImages API.
    Returns lead photographs from relevant Wikipedia articles (generally free CC/PD media).
    """
    if not query or len(query.strip()) < 2:
        return []

    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query.strip(),
        "gsrlimit": str(max(4, min(limit, 8))),
        "prop": "pageimages|info",
        "piprop": "thumbnail|original|name",
        "pithumbsize": "1280",
        "inprop": "url",
    }
    headers = {"User-Agent": USER_AGENT}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()
    except Exception:
        return []

    pages = (payload.get("query") or {}).get("pages") or {}
    keywords = _extract_keywords(query)
    candidates: list[dict[str, Any]] = []

    for page in pages.values():
        thumb = page.get("thumbnail") or {}
        orig = page.get("original") or {}
        img_name = str(page.get("pageimage") or "")
        low_name = img_name.lower()
        if not thumb.get("source") or any(ext in low_name for ext in (".svg", ".gif", ".tif")):
            continue
        title = str(page.get("title") or "")
        w = int(thumb.get("width") or 0)
        h = int(thumb.get("height") or 0)
        score = _score_candidate(f"{title} {img_name}", title, keywords, w, h)
        if score <= 0.4:
            continue
        candidates.append(
            {
                "url": thumb["source"],
                "orig_url": orig.get("source") or thumb["source"],
                "title": f"{title} ({img_name.replace('_', ' ')})",
                "description": title,
                "author": "Wikimedia Commons Contributor",
                "license": "CC / Public Domain (via Wikipedia)",
                "source_name": "Wikimedia / Wikipedia",
                "source_url": page.get("fullurl") or f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                "width": w,
                "height": h,
                "score": score,
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def _search_unsplash(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search Unsplash API when UNSPLASH_ACCESS_KEY is configured in environment."""
    access_key = (os.getenv("UNSPLASH_ACCESS_KEY") or "").strip()
    if not access_key or not query or len(query.strip()) < 2:
        return []

    url = "https://api.unsplash.com/search/photos"
    headers = {
        "Authorization": f"Client-ID {access_key}",
        "Accept-Version": "v1",
        "User-Agent": USER_AGENT,
    }
    params = {
        "query": query.strip(),
        "per_page": str(max(3, min(limit, 8))),
        "orientation": "landscape",
        "content_filter": "high",
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except Exception:
        return []

    keywords = _extract_keywords(query)
    candidates: list[dict[str, Any]] = []
    for item in results:
        urls = item.get("urls") or {}
        img_url = urls.get("regular") or urls.get("small")
        if not img_url:
            continue
        desc = (item.get("alt_description") or item.get("description") or "").strip()
        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        score = _score_candidate(desc, desc, keywords, w, h)
        if score <= 0.2:
            continue
        user = item.get("user") or {}
        author = user.get("name") or user.get("username") or "Unsplash Photographer"
        page_url = (item.get("links") or {}).get("html") or "https://unsplash.com"
        candidates.append(
            {
                "url": img_url,
                "title": desc[:90] or query.strip(),
                "description": desc[:220],
                "author": author,
                "license": "Unsplash License",
                "source_name": "Unsplash",
                "source_url": page_url,
                "width": w,
                "height": h,
                "score": score + 0.6,  # Slight preference for crisp curated Unsplash photography
            }
        )
    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def _download_and_compress(url: str, dest_path: Path) -> tuple[int, int] | None:
    """Download an image safely, validate with Pillow, resize keeping aspect ratio, and save JPEG."""
    headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
    try:
        with requests.get(url, headers=headers, timeout=DOWNLOAD_TIMEOUT, stream=True) as resp:
            resp.raise_for_status()
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and not any(t in ctype for t in ("image/", "octet-stream")):
                return None
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=16384):
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    return None
                chunks.append(chunk)
            raw = b"".join(chunks)
        if len(raw) < 4096:
            return None

        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            if img.width < 360 or img.height < 220:
                return None
            if img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                converted = img.convert("RGBA")
                bg.paste(converted, mask=converted.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            img.thumbnail((TARGET_MAX_WIDTH, TARGET_MAX_HEIGHT), Image.Resampling.LANCZOS)
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(dest_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            return img.width, img.height
    except Exception:
        return None


def fetch_relevant_photo(
    spec: dict[str, Any],
    temp_dir: Path,
    used_urls: set[str] | None = None,
) -> dict[str, Any] | None:
    """
    Search Wikimedia Commons (and Unsplash if configured) for a relevant educational photograph.
    Downloads, validates, resizes/compresses, and returns visual metadata dict or None if unavailable.
    """
    query = str(spec.get("query") or spec.get("keywords") or "").strip()
    if not query:
        return None

    used = used_urls if used_urls is not None else set()
    candidates: list[dict[str, Any]] = []

    # Try Unsplash first if user configured UNSPLASH_ACCESS_KEY
    candidates.extend(_search_unsplash(query, limit=5))
    # Search Wikimedia Commons (free educational photos, no key needed)
    candidates.extend(_search_wikimedia(query, limit=10))
    # Always fall back to Wikipedia PageImages if Wikimedia file search is busy or sparse
    if len(candidates) < 2:
        candidates.extend(_search_wikipedia_pageimages(query, limit=6))

    # Deduplicate and sort
    seen: set[str] = set()
    unique_candidates: list[dict[str, Any]] = []
    for c in candidates:
        u = c["url"]
        if u in used or u in seen:
            continue
        seen.add(u)
        unique_candidates.append(c)
    unique_candidates.sort(key=lambda c: c["score"], reverse=True)

    # Try top few candidates in case a host blocks or returns invalid bytes
    for cand in unique_candidates[:5]:
        digest = hashlib.sha1(cand["url"].encode("utf-8")).hexdigest()[:12]
        dest = temp_dir / f"photo_{digest}.jpg"
        dims = _download_and_compress(cand["url"], dest)
        if not dims and cand.get("orig_url") and cand["orig_url"] != cand["url"]:
            dims = _download_and_compress(cand["orig_url"], dest)
        if dims:
            used.add(cand["url"])
            w, h = dims
            caption = str(spec.get("caption") or "").strip() or cand["title"]
            explanation = str(spec.get("explanation") or "").strip()
            return {
                "kind": "photo",
                "path": str(dest),
                "filename": dest.name,
                "width": w,
                "height": h,
                "caption": caption,
                "explanation": explanation,
                "query": query,
                "author": cand["author"],
                "license": cand["license"],
                "source_name": cand["source_name"],
                "source_url": cand["source_url"],
                "credit": f"{cand['author']} ({cand['source_name']}, {cand['license']})",
            }
    return None
