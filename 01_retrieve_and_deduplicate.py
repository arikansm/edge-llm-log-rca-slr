"""
Step 1: PRISMA 2020 Multi-Source Literature Retrieval and Deduplication
=======================================================================
Manuscript: "Closing the Cloud-to-Edge Gap in Log-Based Root Cause Analysis with
             Lightweight Large Language Models: A Systematic Literature Review" (Innovations in Systems and Software Engineering)

Publication Cut-off : June 30, 2026 (2023-01-01 to 2026-06-30) | Final Snapshot: December 3, 2026
Search Scope   : Strictly Title, Abstract, and Keywords across three scholarly indices:
  [1/3] Google Scholar (runs first; supports --gs-browser, --use-cached-gs,
        Publish-or-Perish CSV/JSON, SerpAPI, or scholarly)
  [2/3] Semantic Scholar Bulk API (Core + Extended G1 sub-queries)
  [3/3] OpenAlex Works API (title_and_abstract.search; page-based, no API key needed)

CLI Flags:
  --gs-browser     : Launch Chrome via Selenium directly for Google Scholar
  --use-cached-gs  : Reuse existing gs_results.json and only re-query S2 & OpenAlex
  --merge-only     : Skip all network requests; re-deduplicate existing gs_results.json,
                     s2_results.json, and openalex_results.json locally

Outputs:
  - gs_results.json, s2_results.json, openalex_results.json
  - prisma_deduplicated_corpus.json  (deduplicated & canonicalized record pool)
  - prisma_retrieval_metadata.json   (raw source and pre-dedup index counts for Step 2)
"""

import csv
import json
import os
import random
import re
import sys
import time
from collections import Counter
import requests

CONTACT_EMAIL = "suleymanmuhammed.arikan@gazi.edu.tr"
OPENALEX_API_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
HEADERS = {"User-Agent": f"PRISMA2020-SLR-Retrieval/3.1 (mailto:{CONTACT_EMAIL})"}
DATE_FROM = "2023-01-01"
DATE_TO = "2026-06-30"
GS_MAX_RESULTS = 200  # Top 200 relevance-ranked results across GS Q1 (140) and Q2 (60)

# ==============================================================================
# 1. BOOLEAN QUERY DEFINITIONS (Title, Abstract & Keywords)
# ==============================================================================
G1_CORE_TERMS = [
    "Root Cause Analysis", "root-cause analysis", "root cause", "root-cause",
    "root causing", "root-causing", "root cause identification", "RCA",
    "failure diagnosis", "fault diagnosis", "failure analysis",
    "fault localization", "fault localisation", "failure localization",
    "incident diagnosis", "incident management", "incident mitigation",
    "troubleshooting",
]

G1_EXTENDED_TERMS = [
    "causal discovery", "cluster diagnosis", "recommended resolutions",
    "performance issues", "resource bottlenecks", "monitoring and analysis",
]

G1_TERMS = G1_CORE_TERMS + [t for t in G1_EXTENDED_TERMS if t not in G1_CORE_TERMS]

G2_TERMS = [
    "log", "logs", "software logs", "system logs", "log data", "log analysis",
    "execution trace", "execution traces", "traces", "alerts",
    "telemetry", "observability", "cloud incidents", "microservice", "microservices",
    "observation data", "troubleshooting guides", "misconfiguration",
    "IT operations", "ML infrastructure", "Defects4J",
]

G3_TERMS = [
    "large language model", "large language models", "LLM", "LLMs",
    "lightweight LLM", "lightweight LLMs", "lLLM", "lLLMs",
    "small language model", "small language models", "SLM", "SLMs",
    "contextual embedding language model", "contextual embedding language models",
    "GPT-4", "DeepSeek", "conversational AI agent",
]

# Known superseded preprint -> canonical peer-reviewed DOI mappings applied during pre-screening (Section 2.3).
# The 12 additional full-text preprint-to-peer-reviewed venue promotions verified prior to the Dec 3, 2026
# snapshot are tracked in 02_audit_canonical_corpus.py (ALT_DOIS) and Sheet 5 of PRISMA_2020_Screening_Audit_Log.xlsx.
CANONICAL_PREPRINT_MAP = {
    "10.48550/arxiv.2305.15778": "10.1145/3627703.3629553",              # RCACopilot arXiv -> ACM EuroSys 2024
    "10.21203/rs.3.rs-6727010/v1": "10.1109/icecai66283.2025.11170930",  # TraceLM Research Square -> IEEE ICECAI 2025
    "10.36227/techrxiv.174857727.77774878/v1": "10.1109/icecai66283.2025.11170930",  # TraceLM TechRxiv -> IEEE ICECAI 2025
}

PREPRINT_BUCKETS = {"arXiv", "Zenodo", "Research Square", "Other Publishers (no DOI)"}

TABLE1_BUCKETS = [
    "IEEE Xplore",
    "ACM Digital Library",
    "Springer",
    "Elsevier / ScienceDirect",
    "Wiley",
    "MDPI",
    "Other Publishers (with DOI)",
    "Other Publishers (no DOI)",
    "arXiv",
    "Zenodo",
    "Research Square",
]


# ==============================================================================
# 2. PLATFORM-ADAPTED QUERY BUILDERS
# ==============================================================================
def build_gs_queries():
    """
    Two compact Boolean queries strictly within Google Scholar's 256-character
    search box limit (Q1: 204 chars; Q2: 246 chars).
    """
    return [
        (
            '("Root Cause Analysis" OR "RCA" OR "failure diagnosis" OR "fault localization") '
            '("log" OR "logs" OR "traces" OR "incidents") '
            '("large language model" OR "LLM" OR "small language model" OR "SLM" OR "GPT-4")'
        ),
        (
            '("causal discovery" OR "cluster diagnosis" OR "recommended resolutions" OR "incident mitigation") '
            '("log" OR "logs" OR "telemetry" OR "observation data" OR "troubleshooting guides") '
            '("LLM" OR "SLM" OR "language model" OR "conversational AI agent")'
        ),
    ]


def build_s2_queries():
    """Splits G1 into Core and Extended clauses to stay within Semantic Scholar Bulk API URL limits."""
    g1_core = " | ".join(f'"{t}"' for t in G1_CORE_TERMS)
    g1_ext = " | ".join(f'"{t}"' for t in G1_EXTENDED_TERMS)
    g2 = " | ".join(f'"{t}"' for t in G2_TERMS)
    g3 = " | ".join(f'"{t}"' for t in G3_TERMS)
    return [
        f"+({g1_core}) +({g2}) +({g3})",
        f"+({g1_ext}) +({g2}) +({g3})",
    ]


def build_oa_query():
    """Unified Boolean query for OpenAlex title_and_abstract.search."""
    g1 = " OR ".join(f'"{t}"' for t in G1_TERMS)
    g2 = " OR ".join(f'"{t}"' for t in G2_TERMS)
    g3 = " OR ".join(f'"{t}"' for t in G3_TERMS)
    return f"({g1}) AND ({g2}) AND ({g3})"


# ==============================================================================
# 3. [1/3] GOOGLE SCHOLAR RETRIEVAL (RUNS FIRST)
# ==============================================================================
def _load_pop_csv(csv_path):
    """Loads Harzing's Publish or Perish CSV export into standardized dicts."""
    records = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append({
                "Title": row.get("Title") or row.get("title") or "",
                "Abstract": row.get("Abstract") or row.get("abstract") or "",
                "Year": row.get("Year") or row.get("year") or "",
                "Source": row.get("Source") or row.get("Publication") or row.get("Venue") or "",
                "DOI": row.get("DOI") or row.get("doi") or "",
                "ArticleURL": row.get("ArticleURL") or row.get("URL") or "",
                "FullTextURL": row.get("FullTextURL") or row.get("EprintURL") or "",
                "Keywords": row.get("Keywords") or row.get("keywords") or "",
            })
    return records


def _fetch_gs_via_serpapi(gs_queries, api_key, max_results):
    print("SERPAPI_API_KEY detected; querying Google Scholar via SerpAPI...")
    results = []
    seen_titles = set()
    q_limits = [140, 60]
    for q_idx, (gs_query, q_cap) in enumerate(zip(gs_queries, q_limits), start=1):
        for start in range(0, q_cap, 20):
            params = {
                "engine": "google_scholar",
                "q": gs_query,
                "as_ylo": 2023,
                "as_yhi": 2026,
                "start": start,
                "num": 20,
                "api_key": api_key,
            }
            res = requests.get("https://serpapi.com/search.json", params=params, timeout=25)
            if res.status_code != 200:
                print(f"SerpAPI [Q{q_idx}] HTTP {res.status_code}: {res.text[:200]}")
                break
            organic = res.json().get("organic_results") or []
            if not organic:
                break
            for item in organic:
                title = (item.get("title") or "").strip()
                tnorm = normalize_title(title)
                if not tnorm or tnorm in seen_titles:
                    continue
                seen_titles.add(tnorm)
                pub_info = item.get("publication_info") or {}
                resources = item.get("resources") or []
                pdf_link = resources[0].get("link") if resources else ""
                year_match = re.search(r"\b(202[3-6])\b", pub_info.get("summary") or "")
                results.append({
                    "Title": title,
                    "Abstract": item.get("snippet") or "",
                    "Year": year_match.group(1) if year_match else "",
                    "Source": pub_info.get("summary") or "",
                    "ArticleURL": item.get("link") or "",
                    "FullTextURL": pdf_link,
                })
            print(f"Google Scholar (SerpAPI Q{q_idx}) pool: {len(results)}")
            if len(organic) < 20:
                break
            time.sleep(0.5)
    return results[:max_results]


def _ensure_scholarly_bibtex_compat():
    """Shims legacy bibtexparser 1.x submodules when bibtexparser 2.x is installed."""
    import importlib.util
    import types
    try:
        has_db = importlib.util.find_spec("bibtexparser.bibdatabase") is not None
    except Exception:
        has_db = False
    if not has_db:
        mod_db = types.ModuleType("bibtexparser.bibdatabase")
        class _CompatBibDatabase:
            def __init__(self):
                self.entries = []
        mod_db.BibDatabase = _CompatBibDatabase
        sys.modules["bibtexparser.bibdatabase"] = mod_db
    try:
        has_wr = importlib.util.find_spec("bibtexparser.bwriter") is not None
    except Exception:
        has_wr = False
    if not has_wr:
        mod_wr = types.ModuleType("bibtexparser.bwriter")
        class _CompatBibTexWriter:
            def write(self, db):
                return ""
        mod_wr.BibTexWriter = _CompatBibTexWriter
        sys.modules["bibtexparser.bwriter"] = mod_wr


def _fetch_gs_via_scholarly(gs_queries, max_results):
    _ensure_scholarly_bibtex_compat()
    try:
        from scholarly import scholarly, ProxyGenerator
    except ImportError as exc:
        print(f"WARNING: Could not import 'scholarly' in {sys.executable}: {exc}")
        return []

    def _collect(use_proxy=False, label="direct"):
        collected = []
        try:
            if use_proxy:
                print("Trying Google Scholar with FreeProxies...")
                pg = ProxyGenerator()
                if not pg.FreeProxies():
                    return []
                scholarly.use_proxy(pg)
            search_iter = scholarly.search_pubs(gs_queries[0], year_low=2023, year_high=2026)
            for idx, pub in enumerate(search_iter, start=1):
                collected.append(pub)
                if idx % 10 == 0 or idx == max_results:
                    print(f"Google Scholar ({label}) fetched: {idx} / {max_results}")
                if idx >= max_results:
                    break
                time.sleep(random.uniform(2.0, 4.0))
        except Exception as exc:
            print(f"Google Scholar ({label}) interrupted after {len(collected)} records: {exc}")
        return collected

    res = _collect(use_proxy=False, label="direct")
    if res:
        return res
    return _collect(use_proxy=True, label="proxy")


def _fetch_gs_via_browser(gs_queries, max_results):
    """
    Opens Chrome via Selenium so if Google Scholar shows a CAPTCHA, the user
    solves it once in the browser window and retrieval continues automatically.
    """
    from urllib.parse import quote_plus
    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
    except ImportError:
        print("WARNING: 'selenium' is not installed. Run: python3 -m pip install selenium")
        return []

    print("Launching Chrome for Google Scholar (solve CAPTCHA in the browser if prompted)...")
    driver = webdriver.Chrome()
    results = []
    seen_titles = set()
    q_limits = [140, 60]

    try:
        for q_idx, (gs_query, q_cap) in enumerate(zip(gs_queries, q_limits), start=1):
            for start in range(0, q_cap, 10):
                url = (
                    f"https://scholar.google.com/scholar?start={start}&q={quote_plus(gs_query)}"
                    f"&hl=en&as_sdt=0,5&as_ylo=2023&as_yhi=2026"
                )
                driver.get(url)
                time.sleep(2.4)

                wait_elapsed = 0
                while ("sorry/index" in driver.current_url or "captcha" in driver.page_source.lower()) and wait_elapsed < 120:
                    if wait_elapsed == 0:
                        print("CAPTCHA detected in Chrome! Please complete it in the browser window...")
                    time.sleep(3.0)
                    wait_elapsed += 3

                cards = driver.find_elements(By.CSS_SELECTOR, "div.gs_r.gs_or.gs_scl")
                if not cards:
                    break

                for card in cards:
                    try:
                        title_el = card.find_element(By.CSS_SELECTOR, "h3.gs_rt")
                        title = re.sub(r"^\[[^\]]+\]\s*", "", title_el.text).strip()
                        links = title_el.find_elements(By.TAG_NAME, "a")
                        article_url = links[0].get_attribute("href") if links else ""
                    except Exception:
                        continue

                    tnorm = normalize_title(title)
                    if not tnorm or tnorm in seen_titles:
                        continue
                    seen_titles.add(tnorm)

                    meta_text = ""
                    try:
                        meta_text = card.find_element(By.CSS_SELECTOR, "div.gs_a").text
                    except Exception:
                        pass

                    snippet = ""
                    try:
                        snippet = card.find_element(By.CSS_SELECTOR, "div.gs_rs").text
                    except Exception:
                        pass

                    pdf_url = ""
                    try:
                        pdf_url = card.find_element(By.CSS_SELECTOR, "div.gs_or_ggsm a").get_attribute("href")
                    except Exception:
                        pass

                    year_m = re.search(r"\b(202[3-6])\b", meta_text)
                    results.append({
                        "Title": title,
                        "Abstract": snippet,
                        "Year": year_m.group(1) if year_m else "",
                        "Source": meta_text,
                        "ArticleURL": article_url,
                        "FullTextURL": pdf_url,
                    })

                print(f"Google Scholar (Chrome Q{q_idx}/2) pool: {len(results)} / {max_results}")
                if len(cards) < 10 or len(results) >= max_results:
                    break
                time.sleep(random.uniform(2.0, 3.2))
    finally:
        driver.quit()

    return results[:max_results]


def fetch_google_scholar(output_file="gs_results.json", max_results=GS_MAX_RESULTS):
    print("\n--- [1/3] Querying Google Scholar (Title, Abstract & Keywords) ---")
    gs_queries = build_gs_queries()
    use_browser = "--gs-browser" in sys.argv
    use_cached = "--use-cached-gs" in sys.argv

    if use_cached and os.path.exists(output_file):
        with open(output_file, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached:
            print(f"Reusing cached '{output_file}' ({len(cached)} records) due to --use-cached-gs.")
            return cached

    if os.path.exists("gs_pop.json"):
        print("Local 'gs_pop.json' (Publish or Perish JSON) detected; loading...")
        with open("gs_pop.json", "r", encoding="utf-8") as f:
            all_gs = json.load(f)
    elif os.path.exists("gs_pop.csv"):
        print("Local 'gs_pop.csv' (Publish or Perish CSV) detected; loading...")
        all_gs = _load_pop_csv("gs_pop.csv")
    elif os.environ.get("SERPAPI_API_KEY"):
        all_gs = _fetch_gs_via_serpapi(gs_queries, os.environ["SERPAPI_API_KEY"], max_results)
    elif use_browser:
        all_gs = _fetch_gs_via_browser(gs_queries, max_results)
    else:
        all_gs = _fetch_gs_via_scholarly(gs_queries, max_results)
        if not all_gs:
            print("Headless Google Scholar returned 0 records (CAPTCHA block); launching Chrome...")
            all_gs = _fetch_gs_via_browser(gs_queries, max_results)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_gs, f, ensure_ascii=False, indent=2)
    print(f"-> Saved {len(all_gs)} Google Scholar records to {output_file}")
    return all_gs


# ==============================================================================
# 4. [2/3] SEMANTIC SCHOLAR BULK API RETRIEVAL
# ==============================================================================
def fetch_semantic_scholar(output_file="s2_results.json"):
    print("\n--- [2/3] Querying Semantic Scholar Bulk API (Title, Abstract & Keywords) ---")
    url = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
    fields = "paperId,title,abstract,year,publicationDate,venue,publicationVenue,externalIds,openAccessPdf,fieldsOfStudy,s2FieldsOfStudy"

    all_papers = []
    seen_ids = set()
    queries = build_s2_queries()

    for q_idx, s2_query in enumerate(queries, start=1):
        params = {
            "query": s2_query,
            "fields": fields,
            "publicationDateOrYear": f"{DATE_FROM}:{DATE_TO}",
        }
        sub_fetched = 0
        while True:
            try:
                res = requests.get(url, params=params, headers=HEADERS, timeout=25)
            except requests.exceptions.RequestException as exc:
                print(f"Semantic Scholar [Q{q_idx}] connection error ({exc}); retrying in 5s...")
                time.sleep(5)
                continue

            if res.status_code == 429:
                print(f"Semantic Scholar [Q{q_idx}] rate-limited (429); waiting 10s...")
                time.sleep(10)
                continue
            if res.status_code != 200:
                print(f"Semantic Scholar [Q{q_idx}] HTTP {res.status_code}: {res.text[:300]}")
                break

            payload = res.json()
            batch = payload.get("data") or []
            if not batch:
                break

            for paper in batch:
                sub_fetched += 1
                pid = paper.get("paperId") or paper.get("title")
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    all_papers.append(paper)

            total = payload.get("total", "?")
            print(f"Semantic Scholar [Q{q_idx}/{len(queries)}] fetched: {sub_fetched} / {total} (unique S2 pool: {len(all_papers)})")

            next_token = payload.get("token")
            if next_token:
                params["token"] = next_token
                time.sleep(1.5)
            else:
                break
        time.sleep(1.5)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_papers, f, ensure_ascii=False, indent=2)
    print(f"-> Saved {len(all_papers)} Semantic Scholar records to {output_file}")
    return all_papers


# ==============================================================================
# 5. [3/3] OPENALEX WORKS API RETRIEVAL (Strictly Title & Abstract + Keywords)
# ==============================================================================
def reconstruct_abstract(inverted_index):
    if not inverted_index:
        return ""
    word_positions = []
    for word, positions in inverted_index.items():
        for pos in positions:
            word_positions.append((pos, word))
    word_positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in word_positions)


def extract_oa_keywords(work):
    kws = []
    for kw in work.get("keywords") or []:
        name = kw.get("display_name") if isinstance(kw, dict) else str(kw)
        if name and name not in kws:
            kws.append(name)
    for topic in work.get("topics") or []:
        name = topic.get("display_name") if isinstance(topic, dict) else ""
        if name and name not in kws:
            kws.append(name)
    for concept in work.get("concepts") or []:
        if isinstance(concept, dict) and (concept.get("score") or 0) >= 0.4:
            name = concept.get("display_name") or ""
            if name and name not in kws:
                kws.append(name)
    return kws


def fetch_openalex(output_file="openalex_results.json"):
    """Queries OpenAlex strictly on title_and_abstract.search via page-based pagination."""
    print("\n--- [3/3] Querying OpenAlex Works API (Strictly Title, Abstract & Keywords) ---")
    url = "https://api.openalex.org/works"
    oa_q = build_oa_query()
    oa_filter = f"title_and_abstract.search:{oa_q},from_publication_date:{DATE_FROM},to_publication_date:{DATE_TO}"

    works = []
    seen_oa_ids = set()
    page = 1
    retries = 0

    while page <= 25:
        params = {
            "filter": oa_filter,
            "per-page": 200,
            "page": page,
            "mailto": CONTACT_EMAIL,
        }
        if OPENALEX_API_KEY:
            params["api_key"] = OPENALEX_API_KEY

        try:
            res = requests.get(url, params=params, headers=HEADERS, timeout=30)
        except requests.exceptions.RequestException as exc:
            retries += 1
            if retries > 5:
                print(f"OpenAlex aborted after 5 connection retries: {exc}")
                break
            print(f"OpenAlex connection error ({exc}); retrying in 5s...")
            time.sleep(5)
            continue

        if res.status_code == 429:
            print("OpenAlex rate-limited (429); waiting 5s...")
            time.sleep(5)
            continue
        if res.status_code != 200:
            print(f"OpenAlex HTTP {res.status_code}: {res.text[:300]}")
            break

        retries = 0
        payload = res.json()
        results = payload.get("results") or []
        meta = payload.get("meta") or {}
        total = meta.get("count", "?")

        if not results:
            break

        for work in results:
            oid = work.get("id") or work.get("title")
            if oid not in seen_oa_ids:
                seen_oa_ids.add(oid)
                work["abstract_text"] = reconstruct_abstract(work.get("abstract_inverted_index"))
                work["extracted_keywords"] = extract_oa_keywords(work)
                works.append(work)

        print(f"OpenAlex page {page} fetched: {len(works)} / {total}")

        if isinstance(total, int) and len(works) >= total:
            break
        if len(results) < 200:
            break
        page += 1
        time.sleep(0.35)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(works, f, ensure_ascii=False, indent=2)
    print(f"-> Saved {len(works)} OpenAlex records to {output_file}")
    return works


# ==============================================================================
# 6. STANDARDIZATION, CANONICALIZATION & DEDUPLICATION
# ==============================================================================
def normalize_doi(doi_str):
    if not doi_str:
        return ""
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi_str.lower().strip())
    return CANONICAL_PREPRINT_MAP.get(cleaned, cleaned)


def extract_doi_from_url(url_str):
    if not url_str:
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", url_str)
    if not match:
        return ""
    return normalize_doi(match.group(1).rstrip("."))


def normalize_title(title_str):
    if not title_str:
        return ""
    return re.sub(r"[^a-z0-9]", "", title_str.lower())


def classify_venue(doi, publisher, venue, arxiv_id, indexed_in_list, url=""):
    """Maps each record to the 11 publisher/repository buckets in Table 1."""
    doi = (doi or "").lower()
    meta = f"{publisher or ''} {venue or ''} {url or ''}".lower()

    if doi.startswith("10.1109/") or "ieee" in meta:
        return "IEEE Xplore"
    if doi.startswith("10.1145/") or "acm" in meta or "association for computing machinery" in meta:
        return "ACM Digital Library"
    if doi.startswith(("10.1007/", "10.1038/", "10.1186/")) or "springer" in meta or "nature" in meta:
        return "Springer"
    if doi.startswith("10.1016/") or "elsevier" in meta or "sciencedirect" in meta:
        return "Elsevier / ScienceDirect"
    if doi.startswith(("10.1002/", "10.1111/")) or "wiley" in meta:
        return "Wiley"
    if doi.startswith("10.3390/") or "mdpi" in meta:
        return "MDPI"
    if doi.startswith("10.48550/") or arxiv_id or "arxiv" in meta or "arxiv" in (indexed_in_list or []):
        return "arXiv"
    if doi.startswith("10.5281/zenodo") or "zenodo" in meta:
        return "Zenodo"
    if doi.startswith("10.21203/rs.") or "research square" in meta:
        return "Research Square"
    if doi:
        return "Other Publishers (with DOI)"
    return "Other Publishers (no DOI)"


def standardize_gs(entry):
    bib = entry.get("bib") or entry
    title = (bib.get("title") or entry.get("Title") or "").strip()
    abstract = (bib.get("abstract") or entry.get("Abstract") or "").strip()
    raw_year = str(bib.get("pub_year") or entry.get("Year") or "")
    year = int(raw_year) if raw_year.isdigit() else None
    venue = (bib.get("venue") or entry.get("Source") or "").strip()
    pub_url = entry.get("pub_url") or entry.get("eprint_url") or entry.get("ArticleURL") or entry.get("FullTextURL") or ""
    doi = normalize_doi(entry.get("DOI")) or extract_doi_from_url(pub_url)
    arxiv_id = pub_url if "arxiv.org" in pub_url.lower() else ""
    raw_kw = bib.get("keywords") or entry.get("Keywords") or []
    kws = [k.strip() for k in raw_kw.split(";") if k.strip()] if isinstance(raw_kw, str) else list(raw_kw)

    return {
        "title": title,
        "abstract": abstract,
        "keywords": kws,
        "year": year,
        "publication_date": "",
        "doi": doi,
        "arxiv_id": arxiv_id,
        "venue": venue,
        "publisher": "",
        "table1_bucket": classify_venue(doi, "", venue, arxiv_id, [], pub_url),
        "oa_url": entry.get("eprint_url") or entry.get("FullTextURL") or pub_url,
        "sources": ["Google Scholar"],
    }


def standardize_s2(record):
    ext = record.get("externalIds") or {}
    pub_venue = record.get("publicationVenue") or {}
    oa_pdf = record.get("openAccessPdf") or {}
    doi = normalize_doi(ext.get("DOI"))
    arxiv_id = ext.get("ArXiv") or ""
    venue = pub_venue.get("name") or record.get("venue") or ""
    publisher = pub_venue.get("publisher") or ""
    oa_url = oa_pdf.get("url") or ""

    kws = list(record.get("fieldsOfStudy") or [])
    for item in record.get("s2FieldsOfStudy") or []:
        cat = item.get("category") if isinstance(item, dict) else ""
        if cat and cat not in kws:
            kws.append(cat)

    return {
        "title": (record.get("title") or "").strip(),
        "abstract": (record.get("abstract") or "").strip(),
        "keywords": kws,
        "year": record.get("year"),
        "publication_date": record.get("publicationDate") or "",
        "doi": doi,
        "arxiv_id": arxiv_id,
        "venue": venue,
        "publisher": publisher,
        "table1_bucket": classify_venue(doi, publisher, venue, arxiv_id, [], oa_url),
        "oa_url": oa_url,
        "sources": ["Semantic Scholar"],
    }


def standardize_oa(work):
    doi = normalize_doi(work.get("doi"))
    ids = work.get("ids") or {}
    arxiv_id = ids.get("arxiv") or ""
    loc = work.get("primary_location") or {}
    src = loc.get("source") or {}
    oa = work.get("open_access") or {}
    venue = src.get("display_name") or ""
    publisher = src.get("host_organization_name") or ""
    indexed_in = work.get("indexed_in") or []
    oa_url = oa.get("oa_url") or loc.get("pdf_url") or ""
    kws = work.get("extracted_keywords") or extract_oa_keywords(work)

    return {
        "title": (work.get("title") or "").strip(),
        "abstract": (work.get("abstract_text") or "").strip(),
        "keywords": kws,
        "year": work.get("publication_year"),
        "publication_date": work.get("publication_date") or "",
        "doi": doi,
        "arxiv_id": arxiv_id,
        "venue": venue,
        "publisher": publisher,
        "table1_bucket": classify_venue(doi, publisher, venue, arxiv_id, indexed_in, oa_url),
        "oa_url": oa_url,
        "sources": ["OpenAlex"],
    }


def merge_and_deduplicate(
    gs_raw, s2_raw, oa_raw,
    corpus_file="prisma_deduplicated_corpus.json",
    meta_file="prisma_retrieval_metadata.json",
):
    print("\n--- Merging, Canonicalizing, and Deduplicating Across All 3 Sources ---")
    gs_std = [standardize_gs(g) for g in gs_raw if (g.get("bib", g).get("title") or g.get("Title") or "").strip()]
    s2_std = [standardize_s2(p) for p in s2_raw if (p.get("title") or "").strip()]
    oa_std = [standardize_oa(w) for w in oa_raw if (w.get("title") or "").strip()]

    all_raw = gs_std + s2_std + oa_std
    raw_bucket_counts = Counter(r["table1_bucket"] for r in all_raw)

    merged = {}
    title_to_key = {}

    for rec in all_raw:
        doi_key = f"doi:{rec['doi']}" if rec["doi"] else ""
        t_norm = normalize_title(rec["title"])
        title_key = f"title:{t_norm}" if t_norm else ""

        existing_key = None
        if doi_key and doi_key in merged:
            existing_key = doi_key
        elif title_key and title_key in title_to_key:
            existing_key = title_to_key[title_key]

        if existing_key:
            target = merged[existing_key]
            for src in rec["sources"]:
                if src not in target["sources"]:
                    target["sources"].append(src)
            for kw in rec.get("keywords") or []:
                if kw not in target["keywords"]:
                    target["keywords"].append(kw)
            if len(rec["abstract"]) > len(target["abstract"]):
                target["abstract"] = rec["abstract"]
            if not target["doi"] and rec["doi"]:
                target["doi"] = rec["doi"]
            if not target["oa_url"] and rec["oa_url"]:
                target["oa_url"] = rec["oa_url"]
            if not target["publisher"] and rec["publisher"]:
                target["publisher"] = rec["publisher"]
            if target["table1_bucket"] in PREPRINT_BUCKETS and rec["table1_bucket"] not in PREPRINT_BUCKETS:
                target["table1_bucket"] = rec["table1_bucket"]
                target["venue"] = rec["venue"] or target["venue"]
                if rec["doi"]:
                    target["doi"] = rec["doi"]
        else:
            primary_key = doi_key or title_key or f"anon:{len(merged)}"
            merged[primary_key] = rec
            if title_key:
                title_to_key[title_key] = primary_key

    deduped_list = list(merged.values())
    with open(corpus_file, "w", encoding="utf-8") as f:
        json.dump(deduped_list, f, ensure_ascii=False, indent=2)

    retrieval_meta = {
        "date_from": DATE_FROM,
        "date_to": DATE_TO,
        "source_raw_counts": {
            "Google Scholar": len(gs_std),
            "Semantic Scholar": len(s2_std),
            "OpenAlex": len(oa_std),
        },
        "total_identified_raw": len(all_raw),
        "duplicates_removed": len(all_raw) - len(deduped_list),
        "unique_after_dedup": len(deduped_list),
        "raw_bucket_counts": {b: raw_bucket_counts.get(b, 0) for b in TABLE1_BUCKETS},
    }
    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump(retrieval_meta, f, ensure_ascii=False, indent=2)

    print(f"-> Saved {len(deduped_list)} deduplicated records to {corpus_file}")
    print(f"-> Saved retrieval accounting metadata to {meta_file}")
    print("Next step: run  python3 02_audit_canonical_corpus.py")
    return deduped_list, retrieval_meta


def _load_json_or_exit(path):
    if not os.path.exists(path):
        print(f"ERROR: '{path}' not found for --merge-only mode.")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    if "--merge-only" in sys.argv:
        print("Running in --merge-only mode using cached gs_results.json, s2_results.json, and openalex_results.json...")
        gs_records = _load_json_or_exit("gs_results.json")
        s2_records = _load_json_or_exit("s2_results.json")
        oa_records = _load_json_or_exit("openalex_results.json")
    else:
        gs_records = fetch_google_scholar("gs_results.json", max_results=GS_MAX_RESULTS)
        s2_records = fetch_semantic_scholar("s2_results.json")
        oa_records = fetch_openalex("openalex_results.json")
    merge_and_deduplicate(gs_records, s2_records, oa_records)
