# Financial Agentic RAG

A **LangGraph**-based Q&A stack over financial reports: classify (and optionally decompose) the user question, combine **Qdrant** vector search with **SQLite** financial rows, apply a **CRAG-style** relevance check and query rewrite, and stream progress to a **Vite + React** UI via **FastAPI** and **SSE**.

## Features

| Area | Description |
|------|-------------|
| **Agent** | `classify` → optional `decompose` → `retrieve` → `evaluate` → optional `rewrite` → `generate` |
| **Retrieval** | Per sub-question `mode`: `sql` / `vector` / `both`; SQL-only with no rows falls back to vector |
| **Data** | PDFs → chunked text embedded in Qdrant; company key triggers `yfinance` (etc.) into `data/financials.db` |
| **Frontend** | Chat, PDF upload, sidebar preview, reasoning steps from SSE events |

## Tech stack

Python 3.13+ (example env), LangChain / LangGraph, OpenAI (chat + `text-embedding-3-large`), Qdrant, SQLAlchemy, FastAPI, Docling (PDF), yfinance, RAGAS (optional eval), React + Vite.

## Repository layout

```
RAG/
├── agent/
│   ├── graph.py      # LangGraph state machine and conditional edges
│   ├── nodes.py      # Nodes: classify, decompose, retrieve, evaluate, rewrite, generate
│   └── prompts.py
├── api/
│   └── main.py       # FastAPI: /query (SSE), /files, /upload, /pdf/{filename}
├── ingestion/
│   ├── pdf_parser.py
│   ├── text_chunker.py
│   ├── embedder.py
│   ├── financial_data_fetcher.py
│   └── run_ingestion.py
├── retrieval/
│   ├── vector_retriever.py
│   ├── sql_retriever.py
│   └── hybrid_retriever.py
├── frontend/         # npm run dev → http://localhost:5173 by default
├── data/
│   ├── raw/          # Uploaded PDFs; naming: {company}_{year}.pdf recommended
│   └── financials.db
├── docker-compose.yml   # Qdrant only
├── requirements.txt
└── .env
```

## Environment

Create `.env` at the repo root:

```env
OPENAI_API_KEY=sk-...
```

Qdrant defaults to `http://localhost:6333`. Collection name is `financial_reports` in `api/main.py` and `retrieval/vector_retriever.py` (aligned with embedding size 3072).

## Quick start

### 1. Qdrant

```bash
docker compose up -d
```

### 2. Python API

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend && npm install && npm run dev
```

Open `http://localhost:5173` in the browser. CORS allows that origin on the API.

### 4. Data

- Drop PDFs into `data/raw/`, or upload from the UI (triggers parse, chunk, Qdrant upsert, and financial fetch into SQLite).
- Suggested filename: `google_2024.pdf` (`api/main.py` groups listings by `{company}_{year}` from the stem).

## API

| Method | Path | Notes |
|--------|------|--------|
| POST | `/query` | Body: `{"question":"..."}`. SSE: `classify`, `decompose`, `retrieve`, `evaluate`, `rewrite`, `answer`, `error` |
| GET | `/files` | PDFs grouped by company |
| POST | `/upload` | `multipart/form-data` PDF; ingestion runs in a background thread |
| GET | `/pdf/{filename}` | Raw PDF bytes |

## Platform architecture (pipeline style)

High-level layout inspired by a left-to-right “sources → understanding → agent → outputs” platform diagram, with a **specialization / config** band underneath. This is the **system** view; the next section is the **LangGraph node-level** router.

```mermaid
flowchart TB
  subgraph row_top[" "]
    direction LR

    subgraph DS["DATA SOURCES"]
      direction TB
      U[Unstructured data<br/>Annual report PDFs]
      S[Structured data<br/>SQLite · yfinance pipeline]
      P[Remote services<br/>OpenAI · Qdrant]
    end

    subgraph DIP["DATA UNDERSTANDING PIPELINE"]
      direction TB
      CI(["Continuous ingestion"])
      DU[Document understanding<br/>Docling parse · chunk · embed]
      DB[(Datastore<br/>Qdrant collection)]
      CI --> DU --> DB
    end

    subgraph AG["AGENTIC RAG"]
      direction TB
      JO(["Graph + hybrid retrieval"])
      MR[Mixture of retrievers<br/>vector · SQL · fallback]
      RK[Relevance · CRAG evaluate]
      GLM[Grounded answer<br/>generate node]
      JO --> MR --> RK --> GLM
    end

    subgraph OUT["OUTPUTS"]
      direction TB
      GUI[Platform GUI<br/>Vite · React]
      API[REST · SSE]
      PDFV[PDF preview · /files · /pdf]
    end

    DS --> DIP
    DIP --> AG
    AG --> OUT
  end

  subgraph SE["SPECIALIZATION ENGINE"]
    direction LR
    PR[System prompts<br/>agent/prompts.py]
    HY[Hyperparameters<br/>threshold · retries · top_k]
    FB[Feedback channel<br/>SSE reasoning events]
    EV[Evaluation<br/>RAGAS optional]
  end

  row_top --- SE

  style DS fill:#ffffff,stroke:#2563eb,stroke-width:2px
  style DIP fill:#ffffff,stroke:#2563eb,stroke-width:2px
  style AG fill:#ffffff,stroke:#2563eb,stroke-width:2px
  style OUT fill:#ffffff,stroke:#2563eb,stroke-width:2px
  style SE fill:#f8fafc,stroke:#64748b,stroke-width:2px
  style CI fill:#dbeafe,stroke:#2563eb,stroke-width:1px
  style JO fill:#dbeafe,stroke:#2563eb,stroke-width:1px
```

**How this maps to the repo**

| Diagram block | This project |
|---------------|----------------|
| Data sources | `data/raw/*.pdf`, `data/financials.db`, OpenAI + Qdrant + yfinance |
| Understanding pipeline | `ingestion/*` on upload or `run_ingestion.py`; vectors land in Qdrant |
| Agentic RAG | LangGraph in `agent/graph.py` — classify / decompose live *above* retrieve in the detailed graph |
| Outputs | `frontend/`, `api/main.py` routes |
| Specialization engine | Prompts, `RELEVANCE_THRESHOLD` / `MAX_RETRIES`, SSE telemetry, optional RAGAS |

For a **pixel-perfect** match to a vendor-style deck (exact chevrons, icons, pill headers), export from [draw.io](https://app.diagrams.net) or Figma using this section order; Mermaid is best for keeping the diagram **in sync with the repo** in GitHub.

## Agent / router flow

Routing matches **conditional edges** in `agent/graph.py`: after `classify`, branch on `query_type`; after `evaluate`, branch on whether any sub-question is still in `rewriting` state.

```mermaid
flowchart TD
    subgraph entry["Entry"]
        Q[User question]
    end

    Q --> C[classify<br/>LLM: query_type + mode<br/>simple → one prefilled sub_question]

    C --> R1{query_type == simple?}
    R1 -->|yes| RET[retrieve<br/>per sub-question mode: vector / sql / both]
    R1 -->|no multihop / cross_document| D[decompose<br/>LLM → multiple sub_questions]
    D --> RET

    RET --> E[evaluate<br/>SQL validation or vector score vs threshold<br/>status: done / rewriting / best_effort]

    E --> R2{any sub_question<br/>status == rewriting?}
    R2 -->|yes| RW[rewrite<br/>LLM new search_query<br/>retry_count++]
    R2 -->|no| G[generate<br/>aggregate context → answer + sources]

    RW --> RET
    G --> END([END])

    style C fill:#e8f4fc
    style D fill:#e8f4fc
    style RET fill:#fff4e6
    style E fill:#fce8e8
    style RW fill:#e8f4fc
    style G fill:#e8fce8
```

**Code mapping**

- `query_type == "simple"` → `retrieve` immediately (`_route_after_classify` in `graph.py`).
- Otherwise → `decompose`, then `retrieve`.
- `should_continue`: if any status is `rewriting` → `rewrite` → `retrieve` again; else → `generate` → `END`.
- Thresholds: `RELEVANCE_THRESHOLD = 0.55`, `MAX_RETRIES = 1` in `agent/nodes.py`.

## Batch ingestion

To ingest without the HTTP API, use `ingestion/run_ingestion.py` (see comments inside the script).

## Exporting the diagram as an image

- Mermaid in this README renders on GitHub, GitLab, and many Markdown previews.
- For **PNG/SVG**, paste the diagram into [Mermaid Live Editor](https://mermaid.live) or use the Mermaid CLI on this file.

## License

Add a LICENSE file as needed for your project.
