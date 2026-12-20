"""Scan the public Epic Games Publisher Index for Romanian publishers."""
import argparse
import csv
import json
import os
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://store.epicgames.com"
MARKER = '{"__typename":"PaginatedPublisherIndex"'
FIELDS = ["title", "publisher", "legal_name", "city", "country", "seller_id", "namespace", "offer_id", "epic_search_url", "verified_at"]

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", str(s or "").casefold()) if not unicodedata.combining(c)).strip()

def parse_index(raw):
    pos = raw.find(MARKER)
    if pos < 0:
        raise ValueError("Publisher Index data missing; page structure or access may have changed")
    result, _ = json.JSONDecoder().raw_decode(raw[pos:])
    if not isinstance(result.get("data"), list) or not isinstance(result.get("paging"), dict):
        raise ValueError("Unexpected Publisher Index structure")
    return result

def fetch(page):
    url = BASE + "/publisher-index?" + urlencode({"lang": "en-US", "page": page})
    req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    with urlopen(req, timeout=30) as resp:
        return parse_index(resp.read().decode("utf-8"))

def extract(data, country):
    rows = {}
    publishers = set()
    unknown = 0
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for entry in data:
        contact = entry.get("contact") or {}
        actual = contact.get("country")
        if not actual:
            unknown += 1
        if norm(actual) != norm(country):
            continue
        seller_id = str(entry.get("sellerId") or "")
        if not seller_id:
            continue
        publishers.add(seller_id)
        for offer in entry.get("offers") or []:
            oid = str(offer.get("id") or "")
            namespace = str(offer.get("namespace") or "")
            title = offer.get("title")
            if not (oid and namespace and title):
                continue
            key = namespace + ":" + oid
            rows[key] = dict(zip(FIELDS, [
                title, str(entry.get("sellerName") or "").strip(),
                contact.get("legalName") or "", contact.get("city") or "",
                actual, seller_id, namespace, oid,
                BASE + "/en-US/browse?" + urlencode({"q": title, "sortBy": "relevancy"}),
                now,
            ]))
    return rows, publishers, unknown

def atomic_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)

def save(state, state_path, output):
    atomic_json(state_path, state)
    # Keep previously verified records during refresh; replace them only when
    # a complete new cycle has finished.
    rows = {**state["previous"], **state["current"]}
    tmp = output.with_suffix(output.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sorted(rows.values(), key=lambda r: (r["title"].casefold(), r["offer_id"])))
    os.replace(tmp, output)
    return len(rows), len({r["seller_id"] for r in rows.values()})

def run(args):
    state_path, output = Path(args.state), Path(args.output)
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {
        "country": args.country, "next_page": 1, "page_size": None, "cycle": 1,
        "previous": {}, "current": {}, "scanned": 0, "unknown": 0,
        "cooldown_until": 0, "completed_at": None, "total": None,
    }
    if norm(state["country"]) != norm(args.country):
        raise ValueError("Use a separate state/output file for another country")
    while True:
        try:
            if state["cooldown_until"] > time.time():
                print("Cooldown active; no requests made.", flush=True)
            else:
                for _ in range(args.limit):
                    page = state["next_page"]
                    try:
                        time.sleep(args.delay)
                        result = fetch(page)
                        paging = result["paging"]
                        start, count, total = (int(paging[k]) for k in ("start", "count", "total"))
                        data = result["data"]
                        if page == 1:
                            if start != 0 or count <= 0:
                                raise ValueError("Unexpected first page")
                            state["page_size"] = count
                        if start != (page - 1) * state["page_size"]:
                            raise ValueError(f"Unexpected offset {start} on page {page}")
                        if not data and start < total:
                            raise ValueError("Unexpected empty page")
                        rows, publishers, unknown = extract(data, args.country)
                        state["current"].update(rows)
                        state["scanned"] += len(data)
                        state["unknown"] += unknown
                        state["total"] = total
                        state["next_page"] += 1
                        print(f"Page {page}: {len(data)} publishers; {len(publishers)} matching publishers, {len(rows)} matching offers", flush=True)
                        complete = start + len(data) >= total
                        if complete:
                            state["previous"] = state["current"]
                            state["current"] = {}
                            state["completed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                            state["last_cycle"] = {"publishers_scanned": state["scanned"], "unknown_country": state["unknown"], "total": total}
                            state["cycle"] += 1
                            state["next_page"] = 1
                            state["scanned"] = state["unknown"] = 0
                            print("Full index pass completed; next run starts a refresh.", flush=True)
                        save(state, state_path, output)
                        if complete:
                            break
                    except HTTPError as exc:
                        retry = exc.headers.get("Retry-After", "")
                        state["cooldown_until"] = time.time() + max(args.pause, int(retry) if retry.isdigit() else 1800)
                        print(f"HTTP {exc.code}; stopping batch and retaining next page.", flush=True)
                        break
                    except (URLError, TimeoutError, ValueError, KeyError) as exc:
                        print(f"Scan stopped on page {page}: {exc}", flush=True)
                        break
        except KeyboardInterrupt:
            args.continuous = False
        finally:
            n, p = save(state, state_path, output)
            print(f"Saved {n} matching offers / {p} publishers; next page: {state['next_page']}", flush=True)
        if not args.continuous:
            break
        try:
            time.sleep(max(args.pause, state["cooldown_until"] - time.time()))
        except KeyboardInterrupt:
            break

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default="Romania")
    parser.add_argument("--limit", type=int, default=10, help="Maximum index pages per batch")
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument("--pause", type=int, default=1800)
    parser.add_argument("--continuous", action="store_true")
    parser.add_argument("--state", default="state.json")
    parser.add_argument("--output", default="games.csv")
    args = parser.parse_args()
    if args.limit < 1 or args.delay < 1 or args.pause < 60:
        parser.error("limit >= 1, delay >= 1, pause >= 60 required")
    run(args)

if __name__ == "__main__":
    main()
