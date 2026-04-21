from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
from langchain_openai import OpenAIEmbeddings

client = QdrantClient(url="http://localhost:6333", check_compatibility=False)
embeddings = OpenAIEmbeddings(model="text-embedding-3-large")

COLLECTION = "financial_reports"


def vector_search(
    query: str,
    company: str = None,
    year: int = None,
    top_k: int = 5,
) -> list[dict]:
    conditions = []
    if company:
        conditions.append(FieldCondition(key="company", match=MatchValue(value=company.lower())))
    if year:
        conditions.append(FieldCondition(key="year", match=MatchValue(value=year)))

    vector = embeddings.embed_query(query)
    response = client.query_points(
        collection_name=COLLECTION,
        query=vector,
        limit=top_k,
        query_filter=Filter(must=conditions) if conditions else None,
        with_payload=True,
    )

    return [
        {
            "text": r.payload.get("text", ""),
            "score": r.score,
            "company": r.payload.get("company"),
            "year": r.payload.get("year"),
            "page": r.payload.get("page"),
            "source": r.payload.get("source"),
        }
        for r in response.points
    ]
