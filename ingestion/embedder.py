import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from langchain_openai import OpenAIEmbeddings

EMBEDDING_MODEL = "text-embedding-3-large"
VECTOR_DIM = 3072


def embed_and_store(chunks: list, collection_name: str, qdrant_url: str = "http://localhost:6333",
                    force_recreate: bool = False):
    client = QdrantClient(url=qdrant_url, check_compatibility=False)
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)

    existing = [c.name for c in client.get_collections().collections]
    if force_recreate and collection_name in existing:
        client.delete_collection(collection_name)
        existing = []

    if collection_name not in existing:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
        )

    batch_size = 64
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        texts = [c.page_content for c in batch]
        vectors = embeddings.embed_documents(texts)
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vec,
                payload={**chunk.metadata, "text": chunk.page_content},
            )
            for chunk, vec in zip(batch, vectors)
        ]
        client.upsert(collection_name=collection_name, points=points)
