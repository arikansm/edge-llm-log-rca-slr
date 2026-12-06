# Edge-Based Log Root Cause Analysis with Lightweight LLMs — PRISMA 2020 Reproduction Package

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![PRISMA 2020](https://img.shields.io/badge/Protocol-PRISMA%202020-2A9D8F.svg)](https://www.prisma-statement.org/)

This repository provides the reproducible **PRISMA 2020** literature retrieval, canonical deduplication, screening audit log, and recall verification pipeline accompanying the systematic literature review manuscript:

> **Closing the Cloud-to-Edge Gap in Log-Based Root Cause Analysis with Lightweight Large Language Models: A Systematic Literature Review**  
> Süleyman Muhammed Arıkan<sup>1,\*</sup>, İbrahim Alper Doğru<sup>1</sup>  
> <sup>1</sup> Department of Computer Engineering, Faculty of Technology, Gazi University, Ankara, Türkiye  
> *Submitted to: Innovations in Systems and Software Engineering (ISSE) — Special Issue: Resilient, Trustworthy, and AI-Driven Software Systems for Next-Generation Applications (Springer Nature)*

---

## 1. Repository Contents

| File | Description |
| :--- | :--- |
| `01_retrieve_and_deduplicate.py` | Multi-source metadata retrieval (OpenAlex Works API, Semantic Scholar Bulk API, Google Scholar) and DOI/normalized-title deduplication pipeline (`1,871 raw -> 1,206 unique` records covering the fixed `2023-01-01` to `2026-06-30` publication window; final consolidated query snapshot archived on December 3, 2026). |
| `02_audit_canonical_corpus.py` | Deterministic audit verifying Title+Abstract+Keywords Boolean matching (`754/1,206`), IC4 edge/efficiency priority tagging (`374/1,206`), Table 1 publisher/repository breakdown, study-by-study direct database recall (`64/71 = 90.1%` with per-engine provenance), backward/forward citation snowballing (`7/71`), peer-reviewed ratio (`61/71 = 85.9%`), and the three-tier compute taxonomy (`68/71 = 95.8%` Tier-0 Unconstrained Compute; `3/71 = 4.2%` Tier-1 Near-Edge; `0/71 = 0.0%` Tier-2 Far-Edge). |
| `PRISMA_2020_Screening_Audit_Log.zip` | Compressed archive containing `PRISMA_2020_Screening_Audit_Log.xlsx`, the complete 5-sheet PRISMA 2020 screening workbook documenting study-level inclusion/exclusion decisions and specific rationales for **all 1,206 deduplicated database records + 7 snowballing studies + 12 preprint-to-peer-reviewed canonicalizations** *(packaged as a standalone `.zip` archive to prevent search-engine indexing of excluded candidate records)*. |
| `archived_data_files.zip` | Frozen December 3, 2026 retrieval and audit snapshot (`Archived Data Files/`): `gs_results.json` (181 raw Google Scholar records), `s2_results.json` (753 raw Semantic Scholar Bulk API records), `openalex_results.json` (937 raw OpenAlex title+abstract records), `prisma_deduplicated_corpus.json` (`n = 1,206` unique records), `prisma_retrieval_metadata.json`, and `prisma_audit_report.json` (`N = 71` full machine-readable audit report). |
| `requirements.txt` | Python dependencies for running the retrieval and audit scripts. |
| `CITATION.cff` | Machine-readable citation metadata. |
| `LICENSE` | MIT License. |

> **Tip for Reviewers:** You can verify the entire `N = 71` canonical audit immediately after cloning by running `python 02_audit_canonical_corpus.py` (`02` automatically reads the frozen December 3, 2026 snapshot from `archived_data_files.zip` if not yet extracted). To also re-run Step 1 deduplication offline in under 2 seconds, extract the three raw JSON files from `archived_data_files.zip` into the repository root and run `--merge-only`.

---

## 2. Installation

### Prerequisites
* **Python 3.9 or higher** (tested on Python 3.11–3.13)
* **Google Chrome** (only required if running live Google Scholar retrieval in `--gs-browser` mode; Selenium 4 automatically manages ChromeDriver)

### Setup
```bash
git clone https://github.com/arikansm/edge-llm-log-rca-slr.git
cd edge-llm-log-rca-slr

# Recommended: create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

# Install dependencies (only required for live retrieval in Step 1; Step 2 uses Python stdlib only)
pip install -r requirements.txt
```

> **Dependency Compatibility Note:** `requirements.txt` pins `bibtexparser<2` and `httpx<0.28` to prevent upstream breaking changes in `scholarly` (`bibtexparser.bibdatabase` removal in v2 and `proxies` argument removal in `httpx>=0.28`). `01_retrieve_and_deduplicate.py` also includes a built-in compatibility shim and automatic Chrome fallback.

### Optional Environment Variables & Local Exports
* `OPENALEX_API_KEY` *(optional)*: Free OpenAlex polite-pool key if you wish to increase rate limits (not required; page-based pagination works anonymously with `mailto`).
* `SERPAPI_API_KEY` *(optional)*: If set, Google Scholar queries are automatically routed via SerpAPI instead of Selenium/scholarly.
* `gs_pop.csv` or `gs_pop.json` *(optional)*: If you export Google Scholar results manually using [Harzing's Publish or Perish](https://harzing.com/resources/publish-or-perish) and save the file as `gs_pop.csv` (or `gs_pop.json`) in the repository root, Step 1 automatically ingests it without opening Chrome.

---

## 3. Usage

### Mode A: Deterministic Offline Reproduction (Recommended for Reviewers)
To reproduce the exact manuscript numbers (`1,871 raw -> 1,206 deduplicated -> 754 T+A+K / 374 IC4 -> 64 DB + 7 Snowballing = 71 primary studies`) with zero network requests:

```bash
# Quick verification (reads the frozen snapshot directly from archived_data_files.zip; no external packages needed):
python 02_audit_canonical_corpus.py
```

Or to re-execute the full Step 1 merge/deduplication pipeline + Step 2 canonical audit from the three archived raw engine exports:

```bash
# 1. Extract the three raw snapshot JSON files into the repository root:
# Linux / macOS:
unzip -j archived_data_files.zip "Archived Data Files/gs_results.json" "Archived Data Files/s2_results.json" "Archived Data Files/openalex_results.json"
# (Windows PowerShell: Expand-Archive archived_data_files.zip .; Copy-Item "Archived Data Files\*.json" .)

# 2. Re-run deduplication, canonicalization, and the full 71-study audit offline:
python 01_retrieve_and_deduplicate.py --merge-only
python 02_audit_canonical_corpus.py
```

### Mode B: Full Live Multi-Source Retrieval (Recommended Live Mode)
Google Scholar runs first using Selenium Chrome (`--gs-browser`). If Google Scholar displays a CAPTCHA, solve it once in the opened browser window; the script waits up to 120 seconds and automatically harvests all results before querying Semantic Scholar and OpenAlex:

```bash
python 01_retrieve_and_deduplicate.py --gs-browser
python 02_audit_canonical_corpus.py
```

### Mode C: Reuse Cached Google Scholar & Refresh APIs Only
To keep your existing `gs_results.json` and only refresh Semantic Scholar and OpenAlex:

```bash
python 01_retrieve_and_deduplicate.py --use-cached-gs
python 02_audit_canonical_corpus.py
```

### CLI Flag Summary (`01_retrieve_and_deduplicate.py`)

| Flag | Behavior |
| :--- | :--- |
| *(none)* | Attempts headless `scholarly` for Google Scholar, then automatically falls back to Selenium Chrome if blocked, followed by Semantic Scholar and OpenAlex. |
| `--gs-browser` | Launches Selenium Chrome immediately for Google Scholar (most reliable for live runs). |
| `--use-cached-gs` | Loads existing `gs_results.json` and queries only Semantic Scholar and OpenAlex. |
| `--merge-only` | Skips all HTTP/browser calls; merges and deduplicates local `gs_results.json`, `s2_results.json`, and `openalex_results.json`. |

---

## 4. Generated Output Files & Data Schemas

Running Steps 1 and 2 generates six JSON artifacts in the working directory (frozen December 3, 2026 copies are archived in `archived_data_files.zip`):

| File | Generated By | Description |
| :--- | :--- | :--- |
| `gs_results.json` | Step 1 | Raw Google Scholar records (`Title`, `Abstract`, `Year`, `Source`, `ArticleURL`, `FullTextURL`). |
| `s2_results.json` | Step 1 | Raw Semantic Scholar Bulk API paper objects (`paperId`, `title`, `abstract`, `year`, `externalIds`, `publicationVenue`, `fieldsOfStudy`, etc.). |
| `openalex_results.json` | Step 1 | Raw OpenAlex work objects augmented with reconstructed `abstract_text` and flattened `extracted_keywords`. |
| `prisma_deduplicated_corpus.json` | Step 1 | Standardized, deduplicated, and canonicalized candidate pool (`n = 1,206`). |
| `prisma_retrieval_metadata.json` | Step 1 | Raw source hit counts, duplicate removal totals, and pre-deduplication Table 1 bucket counts. |
| `prisma_audit_report.json` | Step 2 | Complete PRISMA accounting report, Table 1 breakdown, Boolean/IC4 verification counts, three-tier compute sensitivity metrics, and study-by-study listings for all 64 database-matched and 7 snowballing studies. |

---

## 5. Key Verified Corpus Metrics (N = 71, Publication Cut-off: June 30, 2026 | Snapshot: December 3, 2026)

- **Raw records identified:** 1,871 (OpenAlex: 937, Semantic Scholar: 753, Google Scholar: 181)
- **Duplicates removed:** 665 → **1,206 unique candidate records screened**
- **Title & abstract exclusions:** 1,138 (519 EC1, 428 EC2, 173 EC3, 10 EC4, 8 IC3)
- **Full-text assessed (Database):** 68 → **4 excluded** (2 EC1, 2 EC2) → **64 included from database (90.1%)**
- **Citation chasing (snowballing):** +7 eligible primary studies → **N = 71 final primary studies**
- **Venue rigor:** **61 peer-reviewed (85.9%)** + 10 open-repository preprints (14.1%)
- **Cloud-to-edge deployment and validation gap:**
  - **Tier-0 Unconstrained Compute:** **68/71 (95.8%)** — 45 Cloud/Data-Center Clusters + 23 On-Premise Servers/Workstations (`58/61 = 95.1%` peer-reviewed)
  - **Tier-1 Near-Edge Gateway / Hybrid:** **3/71 (4.2%)** (`3/61 = 4.9%` peer-reviewed)
  - **Tier-2 Far-Edge Constrained Embedded:** **0/71 (0.0%)** — even among compact SLM-, local-, and IoT-oriented pipelines.

> **Reproducibility Note (Live API Backfilling):** Because OpenAlex, Semantic Scholar, and Google Scholar continuously backfill mid-2026 metadata and update relevance rankings, re-running `01_retrieve_and_deduplicate.py` live at a later date may yield minor raw-count variations relative to the archived December 3, 2026 snapshot (`n = 1,871`). All deduplication, screening (`n = 1,206`), and canonical corpus audit results (`N = 71`) remain deterministically reproducible from the frozen snapshot archived in `archived_data_files.zip`.

---

## 6. License

This repository is released under the [MIT License](LICENSE).
