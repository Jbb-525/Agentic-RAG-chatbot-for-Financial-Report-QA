"""
Ingestion pipeline — two tracks:

  Text track:  PDF → Docling → text chunks → Qdrant (semantic search)
  Data track:  company name → yfinance → financial metrics → SQLite (exact lookup)

Usage:
    python ingestion/run_ingestion.py
"""
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")
sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.pdf_parser import parse_pdf
from ingestion.text_chunker import chunk_documents
from ingestion.embedder import embed_and_store
from ingestion.financial_data_fetcher import fetch_and_store

RAW_DIR = Path("data/raw")
DB_PATH = "data/financials.db"
COLLECTION = "financial_reports"


def main():
    pdfs = sorted(RAW_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {RAW_DIR}")
        return

    seen_companies = set()

    for i, pdf in enumerate(pdfs):
        company = pdf.stem.split("_")[0]
        print(f"\n[Text track] {pdf.name}")
        parsed = parse_pdf(str(pdf))
        chunks = chunk_documents(parsed["text_chunks"])
        print(f"  {len(chunks)} chunks → Qdrant")
        embed_and_store(chunks, collection_name=COLLECTION, force_recreate=(i == 0))
        seen_companies.add(company)

    print("\n[Data track] yfinance → SQLite")
    for company in sorted(seen_companies):
        fetch_and_store(company, db_path=DB_PATH)

    print("\nDone.")


if __name__ == "__main__":
    main()
