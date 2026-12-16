# Guillermo Wenceslao Zarate Segura — CV

Applied physicist (plasma physics, numerical simulation).
ORCID [0000-0001-9763-1885](https://orcid.org/0000-0001-9763-1885).

The links below always point to the most recent version:

| Document | English | Español |
|---|---|---|
| Full CV | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_fullCV_EN.pdf) | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_fullCV_ES.pdf) |
| Short CV | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_shortCV_EN.pdf) | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_shortCV_ES.pdf) |
| Europass-style CV | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_europassCV_EN.pdf) | — |
| Publication list | [PDF](https://github.com/wences999/CV/releases/latest/download/GZarate_publist_EN.pdf) | — |

Machine-readable versions for other uses (web page, applications, reports):
[cv_en.json](https://github.com/wences999/CV/releases/latest/download/cv_en.json) ·
[cv_es.json](https://github.com/wences999/CV/releases/latest/download/cv_es.json) ·
[publications.bib](https://github.com/wences999/CV/releases/latest/download/publications.bib)

## How it works

Only human-written files are under version control; every PDF is generated.

- `data/cv.yaml` — **the only file normally edited.** All entries, in English and Spanish.
  `short: false` keeps an item out of the short CV; `hidden: true` keeps it out of every CV.
- `assets/photo.jpg` — photograph.
- `templates/` — LaTeX designs: `academic` (full/short, EN/ES), `europass` (EN), `publist` (EN).
- `makecv.py` — downloads citation counts from [OpenAlex](https://openalex.org) (by DOI) and the
  work list from ORCID, renders the templates and compiles them. It also reports works that are
  in ORCID but missing from `data/cv.yaml`.
- `.github/workflows/cv.yml` — runs `makecv.py` on every push that touches the data or templates,
  and every Monday to refresh citations. It publishes a GitHub Release (the permanent URLs above)
  only when something changed, and keeps the five newest releases.

## Updating

1. Edit `data/cv.yaml` (on github.com: open the file, pencil icon, *Commit changes*).
2. That's it: a few minutes later the links above serve the new PDFs.

Local build: `pip install pyyaml jinja2` and a TeX Live installation, then `python makecv.py`
(`--offline` reuses the cached citations, `--only shortCV` builds a subset). Output goes to `build/`.
