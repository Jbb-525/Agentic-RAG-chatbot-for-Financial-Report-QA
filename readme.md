# Financial Agentic RAG

基于 **LangGraph** 的财报问答：对用户问题做分类与（可选）分解，结合 **Qdrant 向量检索** 与 **SQLite 财务数据**，带 **CRAG 式** 检索评估与查询改写，通过 **FastAPI + SSE** 推流到 **Vite + React** 前端。

## 功能概览

| 模块 | 说明 |
|------|------|
| **Agent** | `classify` → `decompose`（可选）→ `retrieve` → `evaluate` → `rewrite`（可选）→ `generate` |
| **检索** | 子问题级 `mode`: `sql` / `vector` / `both`；SQL 无结果时仅 SQL 会回退向量 |
| **数据** | PDF → 文本分块嵌入 Qdrant；公司名触发 `yfinance` 等写入 `data/financials.db` |
| **前端** | 聊天、上传 PDF、侧栏预览与推理步骤（SSE 事件） |

## 技术栈

Python 3.13+（示例环境）、LangChain / LangGraph、OpenAI（chat + `text-embedding-3-large`）、Qdrant、SQLAlchemy、FastAPI、Docling（PDF）、yfinance、RAGAS（可选评估）、React + Vite。

## 仓库结构

```
RAG/
├── agent/
│   ├── graph.py      # LangGraph 状态机与路由边
│   ├── nodes.py      # 各节点：分类、分解、检索、评估、改写、生成
│   └── prompts.py
├── api/
│   └── main.py       # FastAPI：/query (SSE)、/files、/upload、/pdf/{filename}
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
├── frontend/         # npm run dev → 默认 http://localhost:5173
├── data/
│   ├── raw/          # 上传的 PDF：建议 {company}_{year}.pdf
│   └── financials.db
├── docker-compose.yml   # 仅 Qdrant
├── requirements.txt
└── .env
```

## 环境变量

在项目根目录创建 `.env`（示例）：

```env
OPENAI_API_KEY=sk-...
```

向量库默认连接 `http://localhost:6333`，集合名在 `api/main.py` 与 `retrieval/vector_retriever.py` 中为 `financial_reports`（与嵌入维度 3072 一致）。

## 快速开始

### 1. Qdrant

```bash
docker compose up -d
```

### 2. Python 后端

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8000
```

### 3. 前端

```bash
cd frontend && npm install && npm run dev
```

浏览器打开 `http://localhost:5173`。后端 CORS 已允许该来源。

### 4. 数据

- 将 PDF 放入 `data/raw/`，或通过前端上传（会触发解析、分块、写入 Qdrant，并拉取该公司财务数据写入 SQLite）。
- 文件名建议：`google_2024.pdf`（`api/main.py` 按 `{company}_{year}` 解析展示）。

## API 摘要

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/query` | Body: `{"question":"..."}`，SSE：`classify`、`decompose`、`retrieve`、`evaluate`、`rewrite`、`answer`、`error` |
| GET | `/files` | 按公司分组的已上传 PDF 列表 |
| POST | `/upload` | `multipart/form-data` 上传 PDF 并后台入库 |
| GET | `/pdf/{filename}` | 返回原始 PDF 文件 |

## Agent 与「Router」流程图

图上的路由对应 `agent/graph.py` 中的 **条件边**：`classify` 后按 `query_type` 分支；`evaluate` 后按子问题集合里是否仍存在 `rewriting` 状态决定走改写还是生成。

```mermaid
flowchart TD
    subgraph entry["入口"]
        Q[用户问题]
    end

    Q --> C[classify<br/>LLM: query_type + mode<br/>simple 时预填 1 条 sub_question]

    C --> R1{query_type == simple?}
    R1 -->|是| RET[retrieve<br/>按子问题 mode: vector / sql / both]
    R1 -->|否 multihop / cross_document| D[decompose<br/>LLM 拆成多条 sub_questions]
    D --> RET

    RET --> E[evaluate<br/>SQL 校验或向量均分 vs 阈值<br/>更新 status: done / rewriting / best_effort]

    E --> R2{任一子问题<br/>status == rewriting?}
    R2 -->|是| RW[rewrite<br/>LLM 改写 search_query<br/>retry_count++]
    R2 -->|否| G[generate<br/>汇总上下文 → 最终答案 + sources]

    RW --> RET
    G --> END([END])

    style C fill:#e8f4fc
    style D fill:#e8f4fc
    style RET fill:#fff4e6
    style E fill:#fce8e8
    style RW fill:#e8f4fc
    style G fill:#e8fce8
```

**与代码的对应关系**

- `query_type == "simple"` → 直接进入 `retrieve`（`graph.py` 中 `_route_after_classify`）。
- 否则先 `decompose`，再 `retrieve`。
- `should_continue`：若存在 `rewriting` → `rewrite` → 再次 `retrieve`；否则 → `generate` → `END`。
- 阈值与重试：`agent/nodes.py` 中 `RELEVANCE_THRESHOLD = 0.55`，`MAX_RETRIES = 1`。

## 离线 / 批处理入库

如需不通过 API 单独跑入库，可使用 `ingestion/run_ingestion.py`（按该脚本内说明调用）。

## 关于流程图出图

- **本仓库 README 已含 Mermaid**：在 GitHub、GitLab、多数支持 Mermaid 的 Markdown 预览中会直接渲染成图。
- 需要 **PNG/SVG 文件** 时：把上面代码块复制到 [Mermaid Live Editor](https://mermaid.live) 导出即可；或在本地安装 Mermaid CLI 从 `.md` 生成图片。
- 本助手**不会**用「文生图」模型画架构图（不准确）；技术流程用 **Mermaid / draw.io** 更合适。

## 许可

按项目需要自行补充 LICENSE。
