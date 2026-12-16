#!/usr/bin/env python3
"""Build the CV family from data/cv.yaml.

Steps
  1. Read data/cv.yaml (the only hand-edited database).
  2. Fetch citation counts from OpenAlex (by DOI) and the ORCID work list.
     Network failures never stop the build: the last cache is reused.
  3. Render LaTeX from templates/ for every (design, language, length).
  4. Compile with latexmk (unless --no-pdf) into build/.
  5. Export build/cv_<lang>.json, publications.bib and a short report.

Usage:  python makecv.py [--offline] [--no-pdf] [--only NAME]
"""
from __future__ import annotations

import argparse
import hashlib
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
CACHE = BUILD / "metrics_cache.json"
FILE_PREFIX = "GZarate"

# name -> (template, language, short?)
DOCUMENTS = {
    f"{FILE_PREFIX}_fullCV_EN": ("academic.tex.j2", "en", False),
    f"{FILE_PREFIX}_shortCV_EN": ("academic.tex.j2", "en", True),
    f"{FILE_PREFIX}_fullCV_ES": ("academic.tex.j2", "es", False),
    f"{FILE_PREFIX}_shortCV_ES": ("academic.tex.j2", "es", True),
    f"{FILE_PREFIX}_publist_EN": ("publist.tex.j2", "en", False),
    f"{FILE_PREFIX}_europassCV_EN": ("europass.tex.j2", "en", False),
}

MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "es": "ene. feb. mar. abr. may. jun. jul. ago. sep. oct. nov. dic.".split(),
}
PRESENT = {"en": "present", "es": "actualidad"}


# ----------------------------------------------------------------- helpers
def tr(value, lang):
    """Pick the language from a bilingual {en:, es:} entry."""
    if isinstance(value, dict) and ("en" in value or "es" in value):
        return value.get(lang) or value.get("en") or ""
    return "" if value is None else str(value)


_UNESCAPED = re.compile(r"(?<!\\)([&%#])")


def tex(text):
    """YAML text is LaTeX already; only protect bare & % #."""
    return _UNESCAPED.sub(r"\\\1", str(text))


def fmt_date(value, lang):
    if value is None:
        return ""
    s = str(value)
    if s == "present":
        return PRESENT[lang]
    if re.fullmatch(r"\d{4}-\d{2}", s):
        y, m = s.split("-")
        return f"{MONTHS[lang][int(m) - 1]} {y}"
    return s


def fmt_range(start, end, lang):
    a, b = fmt_date(start, lang), fmt_date(end, lang)
    if not b or a == b:
        return a
    if a[-4:] == b[-4:] and len(a) > 4 and len(b) > 4:   # same year
        return f"{a[:-5]}--{b}"
    return f"{a}--{b}"


def years(start, end, lang):
    a = str(start)[:4]
    b = PRESENT[lang] if str(end) == "present" else str(end)[:4]
    return a if a == b else f"{a}--{b}"


def keep(item, short):
    if item.get("hidden"):
        return False
    return not (short and item.get("short") is False)


def norm_doi(doi):
    return str(doi).lower().replace("https://doi.org/", "").strip()


def get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "cv-builder/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


# ----------------------------------------------------------------- metrics
def fetch_metrics(data, offline):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if offline:
        return cache
    dois = [norm_doi(p["doi"]) for key in ("publications", "conferences")
            for p in data.get(key, []) if p.get("doi")]
    try:
        cites = {}
        for i in range(0, len(dois), 40):
            chunk = "|".join(dois[i:i + 40])
            res = get_json("https://api.openalex.org/works?per-page=50"
                           f"&select=doi,cited_by_count&filter=doi:{chunk}")
            for w in res["results"]:
                cites[norm_doi(w["doi"])] = w["cited_by_count"]
        orcid = data["person"]["orcid"]
        works = get_json(f"https://pub.orcid.org/v3.0/{orcid}/works")
        orcid_works = []
        for g in works.get("group", []):
            s = g["work-summary"][0]
            ids = [e["external-id-value"] for e in
                   s.get("external-ids", {}).get("external-id", [])
                   if e["external-id-type"] == "doi"]
            orcid_works.append({"title": s["title"]["title"]["value"],
                                "type": s["type"],
                                "doi": norm_doi(ids[0]) if ids else None})
        cache = {"cites": cites, "orcid": orcid_works,
                 "date": dt.date.today().isoformat()}
        BUILD.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(cache, indent=1))
    except Exception as exc:                       # keep building
        print(f"WARNING: metrics download failed ({exc}); using cache.")
    return cache


def summarize(data, metrics):
    cites = metrics.get("cites", {})
    for key in ("publications", "conferences"):
        for p in data.get(key, []):
            p["cites"] = cites.get(norm_doi(p["doi"])) if p.get("doi") else None
    allc = sorted([p["cites"] or 0 for key in ("publications", "conferences")
                   for p in data.get(key, [])], reverse=True)
    h = sum(1 for i, c in enumerate(allc) if c >= i + 1)
    pubs = [p for p in data["publications"] if p.get("status", "published") == "published"]
    return {
        "have": bool(cites),
        "n_journal": len(pubs),
        "n_conf": len(data.get("conferences", [])),
        "citations": sum(allc),
        "h": h,
        "date": metrics.get("date", ""),
    }


def orcid_report(data, metrics):
    known = {norm_doi(p["doi"]) for key in ("publications", "conferences")
             for p in data.get(key, []) if p.get("doi")}
    known_titles = {re.sub(r"\W", "", p["title"].lower())[:40]
                    for key in ("publications", "conferences") for p in data.get(key, [])}
    missing = []
    for w in metrics.get("orcid", []):
        if w["type"] == "preprint":
            continue
        if w["doi"] and w["doi"] in known:
            continue
        if re.sub(r"\W", "", w["title"].lower())[:40] in known_titles:
            continue
        missing.append(w)
    return missing


# ----------------------------------------------------------------- render
def bold_own(authors, names):
    for n in sorted(names, key=len, reverse=True):
        authors = authors.replace(n, r"\textbf{" + n + "}")
    return authors


def render(data, summary, lang, short, template):
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROOT / "templates"),
        block_start_string=r"\BLOCK{", block_end_string="}",
        variable_start_string=r"\VAR{", variable_end_string="}",
        comment_start_string=r"\#{", comment_end_string="}",
        trim_blocks=True, autoescape=False)
    env.filters["t"] = lambda v: tex(tr(v, lang))
    env.filters["tex"] = tex
    env.filters["range"] = lambda it: fmt_range(it.get("start"), it.get("end"), lang)
    env.filters["years"] = lambda it: years(it.get("start"), it.get("end"), lang)
    env.filters["own"] = lambda a: bold_own(tex(a), data["person"].get("bold_names", []))
    env.tests["kept"] = lambda it: keep(it, short)
    today = dt.date.today()
    date_str = (f"{today.day} {MONTHS['en'][today.month - 1].rstrip('.')} {today.year}"
                if lang == "en" else
                f"{today.day} de {['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'][today.month - 1]} de {today.year}")
    pubs = [p for p in data["publications"] if p.get("status", "published") == "published"]
    return env.get_template(template).render(
        d=data, lang=lang, short=short, m=summary, pubs=pubs, today=date_str,
        L=lambda en, es: en if lang == "en" else es)


# ----------------------------------------------------------------- exports
def export_json(data, lang):
    def walk(v):
        if isinstance(v, dict):
            if set(v) <= {"en", "es"} and v:
                return tr(v, lang)
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v
    out = walk({k: v for k, v in data.items()})
    (BUILD / f"cv_{lang}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))


def export_bib(data):
    lines = []
    for key, kind in (("publications", "article"), ("conferences", "inproceedings")):
        for p in data.get(key, []):
            first = re.sub(r"\W", "", p["authors"].split(",")[0])
            word = re.sub(r"\W", "", p["title"].split()[0])
            k = f"{first}{p['year']}{word}"
            fields = {"author": " and ".join(a.strip() for a in
                                             re.split(r",? and |(?<=\.), ", p["authors"])),
                      "title": "{" + p["title"] + "}", "year": str(p["year"])}
            if kind == "article":
                fields["journal"] = p.get("journal", "")
            else:
                fields["booktitle"] = tr(p.get("venue", ""), "en")
            if p.get("doi"):
                fields["doi"] = p["doi"]
            body = ",\n".join(f"  {f} = {{{v}}}" for f, v in fields.items())
            lines.append(f"@{kind}{{{k},\n{body}\n}}\n")
    (BUILD / "publications.bib").write_text("\n".join(lines))


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use cached metrics only")
    ap.add_argument("--no-pdf", action="store_true", help="write .tex only")
    ap.add_argument("--only", help="build only documents whose name contains this")
    args = ap.parse_args()

    data = yaml.safe_load((ROOT / "data" / "cv.yaml").read_text())
    BUILD.mkdir(exist_ok=True)
    metrics = fetch_metrics(data, args.offline)
    summary = summarize(data, metrics)
    missing = orcid_report(data, metrics)

    shutil.copy(ROOT / data["person"]["photo"], BUILD / "photo.jpg")
    built, failed = [], []
    for name, (tpl, lang, short) in DOCUMENTS.items():
        if args.only and args.only not in name:
            continue
        (BUILD / f"{name}.tex").write_text(render(data, summary, lang, short, tpl))
        if args.no_pdf:
            continue
        r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error",
                            f"{name}.tex"], cwd=BUILD, capture_output=True, text=True)
        (built if r.returncode == 0 else failed).append(name)
        if r.returncode:
            print(r.stdout[-3000:])

    for lang in ("en", "es"):
        export_json(data, lang)
    export_bib(data)

    report = [f"Metrics ({summary['date'] or 'no data'}): {summary['citations']} citations, "
              f"h-index {summary['h']}, {summary['n_journal']} journal papers, "
              f"{summary['n_conf']} conference papers."]
    if missing:
        report.append("ORCID works NOT in data/cv.yaml (add them or ignore):")
        report += [f"  - {w['title']} ({w['type']}, doi {w['doi']})" for w in missing]
    report.append(f"Built: {', '.join(built) or '-'}")
    if failed:
        report.append(f"FAILED: {', '.join(failed)}")
    # Fingerprint of everything that changes the PDFs (not the date):
    # the workflow publishes a new release only when it changes.
    h = hashlib.sha256()
    for f in sorted([ROOT / "data" / "cv.yaml", ROOT / "makecv.py",
                     ROOT / data["person"]["photo"], *(ROOT / "templates").glob("*.j2")]):
        h.update(f.read_bytes())
    h.update(json.dumps(metrics.get("cites", {}), sort_keys=True).encode())
    (BUILD / "content.sha256").write_text(h.hexdigest() + "\n")
    text = "\n".join(report)
    (BUILD / "report.txt").write_text(text + "\n")
    print(text)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
