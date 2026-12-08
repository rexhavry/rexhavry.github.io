import json
import os
from datetime import datetime, timezone
import requests

SCHOLAR_ID = "tAR_1bsAAAAJ"
SCOPUS_ID = "57194332516"
SERPAPI_KEY = os.environ.get("SERPAPI_KEY", "").strip()
SCOPUS_API_KEY = os.environ.get("SCOPUS_API_KEY", "").strip()


def classify_venue(venue: str) -> str:
    v = (venue or "").lower()
    if any(k in v for k in ["preprint", "arxiv", "eartharxiv", "essoar", "research square"]):
        return "Preprint"
    if any(k in v for k in ["conference", "proceedings", "iop", "aip", "symposium", "workshop", "jcs"]):
        return "Prosiding/Konferensi"
    return "Jurnal"


def fetch_google_scholar():
    if not SERPAPI_KEY:
        print("SERPAPI_KEY tidak ditemukan, melewati Google Scholar.")
        return None

    url = "https://serpapi.com/search.json"
    params = {
        "engine": "google_scholar_author",
        "author_id": SCHOLAR_ID,
        "api_key": SERPAPI_KEY,
        "num": 100,
        "sort": "pubdate",
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    raw = resp.json()

    # Ambil metrik (Total Sitasi, h-index, i10-index)
    table = raw.get("cited_by", {}).get("table", [])
    metrics = {"citations": None, "h_index": None, "i10_index": None}
    for row in table:
        if "citations" in row:
            metrics["citations"] = row["citations"].get("all")
        if "h_index" in row:
            metrics["h_index"] = row["h_index"].get("all")
        if "i10_index" in row:
            metrics["i10_index"] = row["i10_index"].get("all")

    # Ambil daftar publikasi
    articles = raw.get("articles", [])
    publications = []
    for idx, art in enumerate(articles, start=1):
        year_str = str(art.get("year") or "").strip()
        year = int(year_str) if year_str.isdigit() else 0
        venue = art.get("publication", "Publikasi Ilmiah")
        cited_val = art.get("cited_by", {}).get("value")
        citations = int(cited_val) if isinstance(cited_val, (int, str)) and str(cited_val).isdigit() else 0

        publications.append({
            "id": idx,
            "title": art.get("title", ""),
            "authors": art.get("authors", ""),
            "venue": venue,
            "year": year,
            "type": classify_venue(venue),
            "citations": citations,
            "link": art.get("link", ""),
        })

    return {
        "metrics": metrics,
        "total_publications": len(publications),
        "publications": publications,
    }


def fetch_scopus():
    if not SCOPUS_API_KEY:
        print("SCOPUS_API_KEY tidak ditemukan, melewati Scopus.")
        return None

    headers = {
        "X-ELS-APIKey": SCOPUS_API_KEY,
        "Accept": "application/json",
    }
    result = {"document_count": None, "citation_count": None, "h_index": None}

    # 1. Scopus Search API (tersedia di free tier)
    try:
        search_url = "https://api.elsevier.com/content/search/scopus"
        r = requests.get(
            search_url,
            headers=headers,
            params={"query": f"AU-ID({SCOPUS_ID})", "count": 1},
            timeout=30,
        )
        if r.ok:
            total = r.json().get("search-results", {}).get("opensearch:totalResults")
            if total and str(total).isdigit():
                result["document_count"] = int(total)
    except Exception as e:
        print(f"Scopus Search API error: {e}")

    # 2. Author Retrieval API (untuk h-index & sitasi jika diizinkan API key)
    try:
        author_url = f"https://api.elsevier.com/content/author/author_id/{SCOPUS_ID}"
        r = requests.get(author_url, headers=headers, timeout=30)
        if r.ok:
            resp_list = r.json().get("author-retrieval-response", [])
            if resp_list:
                core = resp_list[0].get("coredata", {})
                if core.get("citation-count"):
                    result["citation_count"] = int(core["citation-count"])
                if core.get("document-count"):
                    result["document_count"] = int(core["document-count"])
                if resp_list[0].get("h-index"):
                    result["h_index"] = int(resp_list[0]["h-index"])
    except Exception as e:
        print(f"Scopus Author API error: {e}")

    return result


def main():
    scholar_data = fetch_google_scholar()
    scopus_data = fetch_scopus()

    # Muat data.json lama sebagai fallback jika salah satu API gagal
    existing = {}
    if os.path.exists("data.json"):
        with open("data.json", "r", encoding="utf-8") as f:
            existing = json.load(f)

    output = {
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "scholar": scholar_data if scholar_data else existing.get("scholar", {}),
        "scopus": scopus_data if scopus_data else existing.get("scopus", {}),
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print("Berhasil memperbarui data.json")


if __name__ == "__main__":
    main()
