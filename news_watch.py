#!/usr/bin/env python3
import html
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urljoin

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT, "config.json")
STATE_PATH = os.path.join(ROOT, "state.json")


def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def fetch_html(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 OpenClawNewsWatch"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def extract_links(base_url, page_html, mode):
    # broad anchor extraction
    anchors = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page_html, flags=re.I | re.S)
    out = []
    for href, inner in anchors:
        full = urljoin(base_url, href)
        title = strip_tags(inner)
        if not title or len(title) < 8:
            continue

        if mode == "naver":
            # Typical Naver article URLs
            if "news.naver.com" not in full:
                continue
            if not ("/article/" in full or "read.naver.com" in full):
                continue
        elif mode == "daum":
            # Typical Daum article URLs
            if "news.daum.net" not in full:
                continue
            if not ("/v/" in full or "/breakingnews/" in full):
                continue

        out.append({"title": title, "link": full})

    # de-dupe per source while preserving order
    dedup = []
    seen = set()
    for it in out:
        if it["link"] in seen:
            continue
        seen.add(it["link"])
        dedup.append(it)
    return dedup


def main():
    config = load_json(CONFIG_PATH, {})
    state = load_json(STATE_PATH, {"seen_links": [], "last_checked": None})

    max_items = int(config.get("max_items_per_run", 8))
    sources = config.get("sources", [])
    seen = set(state.get("seen_links", []))

    all_items = []
    errors = []

    for src in sources:
        name = src.get("name", "unknown")
        url = src.get("url", "")
        mode = src.get("match", "")
        try:
            page = fetch_html(url)
            items = extract_links(url, page, mode)
            for i in items:
                i["source"] = name
            all_items.extend(items)
        except Exception as e:
            errors.append({"source": name, "url": url, "error": str(e)})

    # global de-dupe
    dedup = []
    link_seen = set()
    for it in all_items:
        if it["link"] in link_seen:
            continue
        link_seen.add(it["link"])
        dedup.append(it)

    new_items = [it for it in dedup if it["link"] not in seen][:max_items]

    ordered_links = [it["link"] for it in dedup]
    for l in list(seen):
        if l not in ordered_links:
            ordered_links.append(l)

    now = datetime.now(timezone.utc).isoformat()
    state["seen_links"] = ordered_links[:1500]
    state["last_checked"] = now
    state["last_new_count"] = len(new_items)
    save_json(STATE_PATH, state)

    print(json.dumps({
        "checked_at": now,
        "new_count": len(new_items),
        "new_items": new_items,
        "errors": errors
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
