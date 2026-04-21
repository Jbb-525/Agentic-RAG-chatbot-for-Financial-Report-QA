from pathlib import Path
from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_documents(text_chunks: list[dict], chunk_size=512, overlap=64) -> list:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
    )
    results = []
    for chunk in text_chunks:
        if not chunk["text"].strip():
            continue
        splits = splitter.create_documents(
            [chunk["text"]],
            metadatas=[{
                "source": chunk["source"],
                "page": chunk["page"],
                "company": _extract_company(chunk["source"]),
                "year": _extract_year(chunk["source"]),
            }]
        )
        results.extend(splits)
    return results


def _extract_company(source: str) -> str:
    name = Path(source).stem  # e.g. "google_2024"
    return name.split("_")[0] if "_" in name else name


def _extract_year(source: str) -> int:
    name = Path(source).stem
    parts = name.split("_")
    try:
        return int(parts[-1])
    except (ValueError, IndexError):
        return 0
