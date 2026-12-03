#!/usr/bin/env python3
"""Open GovCon recompete audit: rank the US federal prime contracts that end next.

Standard library only (Python 3.9+). Reads the open list of the 10,000 highest value
US federal prime contracts ending 2026 to 2028 (USAspending.gov records, published by
SpecStream on Hugging Face), adds the live SpecStream count and newest rows for each
NAICS code and agency you ask for, and writes a BD ready report and a ranked CSV.

    python3 govcon_audit.py --naics 541512,541519 --zero-options-only
    python3 govcon_audit.py --agency "Department of Veterans Affairs" --top 40
    python3 govcon_audit.py --incumbent leidos --out govcon-audit
    python3 govcon_audit.py --offline-sample          # bundled real rows, no network
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict, Iterable, List, Optional, Tuple

VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_CSV = os.path.join(HERE, "sample_contracts.csv")
OPEN_DATA_URL = (
    "https://huggingface.co/datasets/SpecStreamAI/us-federal-expiring-contracts-2026-2028/resolve/main/data.csv"
)
API = "https://api.specstream.ai"
TOOL_URL = "https://specstream.ai/tools/expiring-contract-lookup"
BUILD_URL = "https://buy.stripe.com/fZueV5arFfer8TucQybAs0i"
USER_AGENT = "open-govcon-recompete-audit/%s (+https://github.com/Specstreamai/open-govcon-recompete-audit)" % VERSION
CTA = (
    "Every expiring prime contract, for every NAICS code and agency: %s . "
    "Pro Pass $49/mo for 5,000 rows a month, or a Managed Dataset Build for $499 (%s)."
) % (TOOL_URL, BUILD_URL)

FIELDS = [
    "award_id", "incumbent", "uei", "agency", "sub_agency", "naics", "naics_name", "set_aside",
    "business_size", "obligated", "value", "expires", "potential_end", "start", "city", "state",
    "scope", "source",
]

# Each source names its columns its own way: the open CSV, the SpecStream list API and the
# lookup tool's JSON. One map turns all three into FIELDS.
ALIASES: Dict[str, Tuple[str, ...]] = {
    "award_id": ("award_id", "Award ID"),
    "incumbent": ("incumbent_contractor", "Incumbent contractor", "incumbent"),
    "uei": ("uei", "UEI"),
    "agency": ("agency", "Agency"),
    "sub_agency": ("sub_agency", "Sub agency"),
    "naics": ("naics", "NAICS", "NAICS code"),
    "naics_name": ("naics_sector", "NAICS sector", "naics_name", "NAICS name"),
    "set_aside": ("set_aside", "Set aside", "Set-aside"),
    "business_size": ("business_size", "Business size"),
    "obligated": ("total_obligated_usd", "Total obligated USD", "obligated"),
    "value": ("potential_value_usd", "Potential value USD", "value"),
    "expires": ("expiration_date", "Expiration date", "expires", "Current end date"),
    "potential_end": ("potential_end", "Potential end", "Potential end date"),
    "start": ("start_date", "Start date", "start"),
    "city": ("place_city", "Place city"),
    "state": ("place_state", "Place state", "state"),
    "scope": ("scope", "Scope"),
    "source": ("source", "Source"),
}
MONEY_FIELDS = ("obligated", "value")


# ---------------------------------------------------------------- rows

def money(text: object) -> float:
    """'$1,234.50', '1234.5', 1234 and '' all become a float (0.0 when empty or unreadable)."""
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = re.sub(r"[^0-9.\-]", "", str(text or ""))
    try:
        return float(cleaned) if cleaned not in ("", ".", "-") else 0.0
    except ValueError:
        return 0.0


def parse_day(text: str) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def normalize(raw: Dict[str, object]) -> Dict[str, object]:
    row: Dict[str, object] = {}
    for field, names in ALIASES.items():
        value: object = ""
        for name in names:
            if name in raw and raw[name] not in (None, ""):
                value = raw[name]
                break
        row[field] = money(value) if field in MONEY_FIELDS else str(value).strip()
    if isinstance(raw.get("small_business"), bool) and not row["business_size"]:
        row["business_size"] = "SMALL BUSINESS" if raw["small_business"] else "OTHER THAN SMALL BUSINESS"
    row["naics"] = re.sub(r"\D", "", str(row["naics"]))[:6]
    return row


def zero_options(row: Dict[str, object]) -> bool:
    """True when no option years are left: the potential end is the current end (or earlier,
    or missing). These contracts cannot be stretched by an option; they are recompeted,
    bridged or dropped."""
    end, last = parse_day(str(row["expires"])), parse_day(str(row["potential_end"]))
    if end is None:
        return False
    return last is None or last <= end


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def read_csv(path: str) -> List[Dict[str, object]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [normalize(r) for r in csv.DictReader(fh)]


# ---------------------------------------------------------------- network

Fetch = Callable[[str], Tuple[int, bytes]]


def http_get(url: str, timeout: float = 60.0) -> Tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/csv"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read() or b""
    except (urllib.error.URLError, OSError) as err:
        return 0, str(err).encode()


def load_open_data(cache_dir: str, fetch: Fetch = http_get, refresh: bool = False) -> List[Dict[str, object]]:
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, "open-data.csv")
    if refresh or not os.path.exists(path):
        status, body = fetch(OPEN_DATA_URL)
        if status != 200 or not body:
            raise RuntimeError("could not download the open list (HTTP %s). Try --offline-sample or --csv." % status)
        with open(path, "wb") as fh:
            fh.write(body)
    return read_csv(path)


def full_agency_names(agencies: List[str], rows: Iterable[Dict[str, object]]) -> List[str]:
    """'Veterans Affairs' becomes 'Department of Veterans Affairs' when the rows hold that name,
    so the live list page is found by its real slug."""
    names = sorted({str(r["agency"]) for r in rows if r["agency"]})
    out: List[str] = []
    for term in agencies:
        hits = [n for n in names if term.lower() in n.lower()]
        for name in hits or [term]:
            if name not in out:
                out.append(name)
    return out


def live_pages(naics: List[str], agencies: List[str]) -> List[str]:
    pages = ["/data/expiring-contracts/naics/%s" % code for code in naics if len(code) == 6]
    pages += ["/data/expiring-contracts/agency/%s" % slug(a) for a in agencies]
    return pages


def live_lists(pages: List[str], fetch: Fetch = http_get) -> Tuple[List[dict], List[Dict[str, object]], List[str]]:
    """For each SpecStream list page: its full count (GET /v1/data/lists) and its newest rows
    (GET /v1/data/lists/sample). Both are free and need no key. Returns (lists, rows, not_fetched)."""
    lists: List[dict] = []
    rows: List[Dict[str, object]] = []
    missed: List[str] = []
    for page in pages:
        query = urllib.parse.urlencode({"page": page})
        status, body = fetch("%s/v1/data/lists?%s" % (API, query))
        if status != 200:
            missed.append("%s (%s)" % (page, "rate limited, try again within the hour" if status == 429 else "HTTP %s" % status))
            continue
        try:
            info = json.loads(body)
        except ValueError:
            missed.append("%s (unreadable answer)" % page)
            continue
        lists.append({"page": page, "title": info.get("title", page), "rows": int(info.get("rows") or 0),
                      "updated": info.get("updated", ""), "period": info.get("period", "")})
        status, body = fetch("%s/v1/data/lists/sample?%s" % (API, query))
        if status == 200:
            try:
                for raw in json.loads(body).get("rows", []):
                    row = normalize(raw)
                    row["origin"] = "specstream live"
                    rows.append(row)
            except ValueError:
                pass
    return lists, rows, missed


# ---------------------------------------------------------------- filter and rank

def filter_rows(rows: Iterable[Dict[str, object]], naics: List[str] = (), agencies: List[str] = (),
                incumbent: str = "", zero_only: bool = False, min_value: float = 0.0,
                ends_within: int = 0, today: Optional[dt.date] = None) -> List[Dict[str, object]]:
    today = today or dt.date.today()
    agency_keys = [a.lower() for a in agencies]
    who = incumbent.lower().strip()
    kept = []
    for row in rows:
        if naics and not any(str(row["naics"]).startswith(code) for code in naics):
            continue
        if agency_keys and not any(k in str(row["agency"]).lower() or k in str(row["sub_agency"]).lower() for k in agency_keys):
            continue
        if who and who not in str(row["incumbent"]).lower() and who != str(row["uei"]).lower():
            continue
        if zero_only and not zero_options(row):
            continue
        if min_value and float(row["value"]) < min_value:
            continue
        end = parse_day(str(row["expires"]))
        if end is None or end < today:
            continue
        if ends_within and (end - today).days > ends_within:
            continue
        kept.append(row)
    return kept


def dedupe(rows: Iterable[Dict[str, object]]) -> List[Dict[str, object]]:
    seen, out = set(), []
    for row in rows:
        key = row["award_id"] or (row["incumbent"], row["expires"], row["value"])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def score(row: Dict[str, object], today: dt.date) -> float:
    """Recompete priority, 0 to 100: value 50 (log scale, $1M scores 0, $10B scores 50),
    timing 30 (full marks 6 to 18 months out, the window where capture still shapes the
    solicitation), no options left 20."""
    value = max(float(row["value"]), 1.0)
    value_pts = min(max((math.log10(value) - 6.0) / 4.0, 0.0), 1.0) * 50
    days = (parse_day(str(row["expires"])) - today).days
    if 180 <= days <= 540:
        timing = 30.0
    elif days < 180:
        timing = 30.0 * max(days, 0) / 180
    else:
        timing = max(30.0 - (days - 540) / 365 * 20, 5.0)
    return round(value_pts + timing + (20.0 if zero_options(row) else 0.0), 1)


def rank(rows: List[Dict[str, object]], today: dt.date) -> List[Dict[str, object]]:
    for row in rows:
        row["score"] = score(row, today)
        row["days_left"] = (parse_day(str(row["expires"])) - today).days
        row["zero_options"] = zero_options(row)
    return sorted(rows, key=lambda r: (-r["score"], -float(r["value"]), str(r["award_id"])))


# ---------------------------------------------------------------- report

def usd(value: float) -> str:
    for size, mark in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= size:
            return "$%.2f%s" % (value / size, mark)
    return "$%.0f" % value


def quarter(day: str) -> str:
    d = parse_day(day)
    return "%d Q%d" % (d.year, (d.month - 1) // 3 + 1) if d else "unknown"


def group(rows: List[Dict[str, object]], key: Callable[[Dict[str, object]], str]) -> List[Tuple[str, int, float, int]]:
    acc: Dict[str, List[float]] = {}
    for row in rows:
        slot = acc.setdefault(key(row) or "unknown", [0, 0.0, 0])
        slot[0] += 1
        slot[1] += float(row["value"])
        slot[2] += 1 if row["zero_options"] else 0
    return sorted(((k, int(v[0]), v[1], int(v[2])) for k, v in acc.items()), key=lambda t: -t[2])


def cell(text: object, width: int = 60) -> str:
    text = re.sub(r"\s+", " ", str(text)).replace("|", "/")
    return text if len(text) <= width else text[: width - 3].rstrip() + "..."


def summarize(rows: List[Dict[str, object]]) -> dict:
    zero = [r for r in rows if r["zero_options"]]
    total = sum(float(r["value"]) for r in rows)
    zero_value = sum(float(r["value"]) for r in zero)
    return {
        "contracts": len(rows), "value": total, "zero_options": len(zero), "zero_value": zero_value,
        "zero_share": (zero_value / total) if total else 0.0,
        "incumbents": len({r["incumbent"] for r in rows}), "agencies": len({r["agency"] for r in rows}),
    }


def write_csv(path: str, rows: List[Dict[str, object]]) -> None:
    cols = ["rank", "score", "days_left", "zero_options"] + FIELDS
    with open(path, "w", newline="", encoding="utf-8") as fh:
        out = csv.writer(fh)
        out.writerow(cols)
        for i, row in enumerate(rows, 1):
            out.writerow([i] + [("yes" if row[c] else "no") if c == "zero_options" else
                                ("%.0f" % row[c] if c in MONEY_FIELDS else row.get(c, "")) for c in cols[1:]])


def render(rows: List[Dict[str, object]], args: argparse.Namespace, lists: List[dict], missed: List[str],
           source: str, today: dt.date, top: int) -> str:
    s = summarize(rows)
    scope = []
    if args.naics:
        scope.append("NAICS " + ", ".join(args.naics))
    if args.agency:
        scope.append("agency " + ", ".join(args.agency))
    if args.incumbent:
        scope.append("incumbent matching \"%s\"" % args.incumbent)
    if args.zero_options_only:
        scope.append("no option years left")
    if args.ends_within:
        scope.append("ending within %d days" % args.ends_within)
    if args.min_value:
        scope.append("potential value %s or more" % usd(args.min_value))
    lines = [
        "# GovCon recompete audit",
        "",
        "Run on %s. Scope: %s. Rows: %s." % (today.isoformat(), "; ".join(scope) or "all contracts", source),
        "",
        "## Headline",
        "",
        "| Measure | Value |",
        "|---|---|",
        "| Contracts ending | %s |" % format(s["contracts"], ","),
        "| Potential value | %s |" % usd(s["value"]),
        "| No option years left | %s contracts, %s (%.1f%% of the value) |" % (
            format(s["zero_options"], ","), usd(s["zero_value"]), s["zero_share"] * 100),
        "| Incumbents | %s |" % format(s["incumbents"], ","),
        "| Agencies | %s |" % format(s["agencies"], ","),
        "",
        "A contract with no option years left cannot be stretched by exercising an option. The agency"
        " recompetes it, bridges it, or lets it lapse, so it is the cleanest opening for a new prime.",
        "",
    ]
    if lists:
        lines += ["## Full lists on SpecStream (live)", "", "| List | Contracts | Updated |", "|---|---|---|"]
        lines += ["| %s | %s | %s |" % (cell(l["title"], 80), format(l["rows"], ","), l["updated"]) for l in lists]
        lines.append("")
    lines += [
        "## Top %d recompete targets" % min(top, len(rows)),
        "",
        "Score out of 100: value 50, timing 30 (best 6 to 18 months out), no options left 20.",
        "",
        "| # | Score | Incumbent | Agency | NAICS | Potential value | Ends | Days | Options left | Award |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(rows[:top], 1):
        lines.append("| %d | %.1f | %s | %s | %s | %s | %s | %d | %s | [%s](%s) |" % (
            i, r["score"], cell(r["incumbent"], 40), cell(r["sub_agency"] or r["agency"], 36), r["naics"],
            usd(float(r["value"])), r["expires"], r["days_left"], "none" if r["zero_options"] else "yes",
            cell(r["award_id"], 24), r["source"]))
    lines += ["", "## By agency", "", "| Agency | Contracts | Potential value | No options left |", "|---|---|---|---|"]
    lines += ["| %s | %d | %s | %d |" % (cell(k, 50), n, usd(v), z) for k, n, v, z in group(rows, lambda r: str(r["agency"]))[:15]]
    lines += ["", "## By NAICS code", "", "| NAICS | Contracts | Potential value | No options left |", "|---|---|---|---|"]
    lines += ["| %s | %d | %s | %d |" % (cell(k, 70), n, usd(v), z)
              for k, n, v, z in group(rows, lambda r: "%s %s" % (r["naics"], r["naics_name"]))[:15]]
    lines += ["", "## Incumbents with the most value at stake", "",
              "Displacement targets: the primes with the most value ending. See `knowledge/naics-incumbent-displacement-guide.md`.",
              "", "| Incumbent | Contracts | Potential value | No options left |", "|---|---|---|---|"]
    lines += ["| %s | %d | %s | %d |" % (cell(k, 50), n, usd(v), z) for k, n, v, z in group(rows, lambda r: str(r["incumbent"]))[:15]]
    lines += ["", "## When they end", "", "| Quarter | Contracts | Potential value | No options left |", "|---|---|---|---|"]
    lines += ["| %s | %d | %s | %d |" % (k, n, usd(v), z)
              for k, n, v, z in sorted(group(rows, lambda r: quarter(str(r["expires"]))), key=lambda t: t[0])]
    lines += ["", "## Next actions", "",
              "1. Take the top 10 rows into your pipeline and open a capture file for each (`knowledge/zero-option-recompete-playbook.md`).",
              "2. For each, find the forecast, sources sought or RFI on SAM.gov and the agency acquisition forecast.",
              "3. For each incumbent above, run the displacement checks in `knowledge/naics-incumbent-displacement-guide.md`.",
              "4. Rerun this audit monthly: end dates move when agencies extend or modify awards.", ""]
    if missed:
        lines += ["## Not fetched", ""] + ["* %s" % m for m in missed] + [""]
    lines += ["Data: USAspending.gov prime award records. Each award links to its USAspending page.", "", CTA]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- main

def split(values: Optional[List[str]]) -> List[str]:
    out: List[str] = []
    for v in values or []:
        out += [p.strip() for p in v.split(",") if p.strip()]
    return out


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Rank US federal prime contracts ending 2026 to 2028 for recompete capture.")
    p.add_argument("--naics", action="append", help="NAICS code or prefix, comma separated or repeated (541512, 5415)")
    p.add_argument("--agency", action="append", help="agency or sub agency name, or part of it (\"Veterans Affairs\")")
    p.add_argument("--incumbent", default="", help="incumbent name (part of it) or UEI")
    p.add_argument("--zero-options-only", action="store_true", help="keep contracts with no option years left")
    p.add_argument("--min-value", type=float, default=0.0, help="lowest potential value in USD")
    p.add_argument("--ends-within", type=int, default=0, help="keep contracts ending within this many days")
    p.add_argument("--top", type=int, default=50, help="rows in the report table (the CSV has all)")
    p.add_argument("--out", default="govcon-audit", help="output folder")
    p.add_argument("--csv", help="read rows from this CSV instead of the open list")
    p.add_argument("--offline-sample", action="store_true", help="use the bundled sample rows, no network")
    p.add_argument("--no-live", action="store_true", help="skip the live SpecStream list counts and newest rows")
    p.add_argument("--refresh", action="store_true", help="download the open list again")
    p.add_argument("--today", help="run as if today were this date (YYYY-MM-DD)")
    args = p.parse_args(argv)
    args.naics = [re.sub(r"\D", "", n) for n in split(args.naics) if re.sub(r"\D", "", n)]
    args.agency = split(args.agency)
    return args


def run(argv: Optional[List[str]] = None, fetch: Fetch = http_get) -> Tuple[str, List[Dict[str, object]]]:
    args = parse_args(argv)
    today = parse_day(args.today) if args.today else dt.date.today()
    os.makedirs(args.out, exist_ok=True)
    lists: List[dict] = []
    missed: List[str] = []
    if args.offline_sample:
        rows, source = read_csv(SAMPLE_CSV), "bundled sample of 40 real USAspending awards"
    elif args.csv:
        rows, source = read_csv(args.csv), os.path.basename(args.csv)
    else:
        rows = load_open_data(os.path.join(args.out, ".cache"), fetch, args.refresh)
        source = "open list of the %s highest value contracts (%s)" % (format(len(rows), ","), OPEN_DATA_URL)
    if not args.offline_sample and not args.no_live and (args.naics or args.agency):
        pages = live_pages(args.naics, full_agency_names(args.agency, rows))
        lists, extra, missed = live_lists(pages, fetch)
        rows = rows + extra
        if extra:
            source += " plus %d newest rows from SpecStream live lists" % len(extra)
    kept = rank(dedupe(filter_rows(rows, args.naics, args.agency, args.incumbent, args.zero_options_only,
                                   args.min_value, args.ends_within, today)), today)
    report = render(kept, args, lists, missed, source, today, args.top)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report)
    write_csv(os.path.join(args.out, "recompetes.csv"), kept)
    with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump({"run": today.isoformat(), "version": VERSION, "summary": summarize(kept), "lists": lists,
                   "not_fetched": missed, "top": [{k: r[k] for k in ("award_id", "incumbent", "agency", "naics",
                   "value", "expires", "potential_end", "score")} for r in kept[:args.top]]}, fh, indent=2)
    return report, kept


def main(argv: Optional[List[str]] = None) -> int:
    try:
        report, kept = run(argv)
    except RuntimeError as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    args = parse_args(argv)
    s = summarize(kept)
    print("%s contracts, %s potential value; %s with no option years left (%s). Report: %s" % (
        format(s["contracts"], ","), usd(s["value"]), format(s["zero_options"], ","), usd(s["zero_value"]),
        os.path.join(args.out, "report.md")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
