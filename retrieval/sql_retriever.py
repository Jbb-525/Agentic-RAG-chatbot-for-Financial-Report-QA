import sqlite3
import os
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

DB_PATH = os.getenv("SQLITE_PATH", "data/financials.db")

# Exact metric names as stored by yfinance — LLM must use these verbatim
KNOWN_METRICS = """
income_statement:
  total revenue, gross profit, operating income, pretax income, tax provision,
  net income, normalized ebitda, total expenses, total operating income as reported,
  research and development, selling and marketing expense,
  selling general and administration, reconciled cost of revenue,
  reconciled depreciation, ebitda, ebit, basic eps, diluted eps,
  net income from continuing operation net minority interest,
  total unusual items, write off, special income charges

balance_sheet:
  total assets, total liabilities net minority interest, total equity gross minority interest,
  total debt, net debt, cash and cash equivalents, working capital,
  tangible book value, invested capital, ordinary shares number

cash_flow:
  free cash flow, operating cash flow, capital expenditure,
  repurchase of capital stock, issuance of debt, repayment of debt,
  end cash position, income tax paid supplemental data
"""

SCHEMA = """
Table: financials
Columns:
  company     TEXT    -- e.g. 'google', 'apple', 'microsoft'
  ticker      TEXT    -- e.g. 'GOOGL', 'AAPL', 'MSFT'
  data_year   INTEGER -- fiscal year, e.g. 2024
  metric      TEXT    -- see KNOWN_METRICS list above
  value       REAL    -- raw USD value (e.g. 350000000000 = $350B)
  section     TEXT    -- 'income_statement', 'balance_sheet', 'cash_flow'
  period      TEXT    -- always 'annual'
  currency    TEXT    -- always 'USD'
"""

SYSTEM_PROMPT = f"""You are a SQL expert for a financial database.

{SCHEMA}

Available metrics (use exact spelling, all lowercase):
{KNOWN_METRICS}

Rules:
- Always filter by company using lowercase (e.g. WHERE company = 'google')
- metric names must match KNOWN_METRICS exactly
- values are raw USD; to display in billions divide by 1e9
- Return only valid SQLite SQL, no explanation, no markdown
"""


def sql_search(question: str, db_path: str = DB_PATH) -> dict:
    sql = _generate_sql(question)
    return _execute(sql, db_path)


def _generate_sql(question: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    return llm.invoke(messages).content.strip().strip("```sql").strip("```").strip()


def _execute(sql: str, db_path: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.execute(sql)
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        return {
            "sql": sql,
            "results": [dict(zip(columns, row)) for row in rows],
            "error": None,
        }
    except Exception as e:
        return {"sql": sql, "results": [], "error": str(e)}
    finally:
        conn.close()
