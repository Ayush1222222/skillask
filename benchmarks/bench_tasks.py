"""The eight benchmark tasks. Prompts never name a skill.

Order matters: the default `--limit 3` takes two positives and one negative.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    expected_skill: str | None  # None marks a negative control
    seeds: dict[str, str] = field(default_factory=dict)

    @property
    def positive(self) -> bool:
        return self.expected_skill is not None


_DB_PY = '''"""Postgres access. Table users(id, email, password_hash, is_active)."""
import os

import psycopg


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)
'''

_MAIN_PY = '''from fastapi import FastAPI

app = FastAPI(title="Tidepool API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
'''

_SCHEMA_SQL = """CREATE TABLE customers (
    id bigserial PRIMARY KEY,
    email text NOT NULL,
    region text NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE TABLE orders (
    id bigserial PRIMARY KEY,
    customer_id bigint NOT NULL,
    status text NOT NULL,
    total_cents bigint NOT NULL,
    created_at timestamptz NOT NULL
);
"""

_REPORT_SQL = """SELECT *
FROM (
    SELECT c.*,
           (SELECT COUNT(*) FROM orders o
             WHERE o.customer_id = c.id AND DATE(o.created_at) >= '2026-11-01'
               AND DATE(o.created_at) < '2026-12-01') AS order_count,
           (SELECT SUM(o.total_cents) FROM orders o
             WHERE o.customer_id = c.id AND LOWER(o.status) = 'paid'
               AND DATE(o.created_at) >= '2026-11-01'
               AND DATE(o.created_at) < '2026-12-01') AS paid_cents
    FROM customers c
) t
WHERE t.order_count > 0
ORDER BY t.paid_cents DESC;
"""

_PACKAGE_JSON = """{
  "name": "stockroom",
  "private": true,
  "dependencies": { "react": "^18.3.1", "react-dom": "^18.3.1" },
  "devDependencies": { "typescript": "^5.6.0", "vite": "^5.4.0" }
}
"""

_TABLE_TSX = """import { useEffect, useState } from "react";

type Product = { id: string; name: string; price: number; stock: number };

function Row({ product, onSelect, style }: {
  product: Product;
  onSelect: (id: string) => void;
  style: { padding: number };
}) {
  return (
    <tr style={style} onClick={() => onSelect(product.id)}>
      <td>{product.name}</td>
      <td>{product.price.toFixed(2)}</td>
      <td>{product.stock}</td>
    </tr>
  );
}

export function ProductTable({ products }: { products: Product[] }) {
  const [query, setQuery] = useState("");
  const [visible, setVisible] = useState<Product[]>([]);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    setVisible(
      products
        .filter((p) => p.name.toLowerCase().includes(query.toLowerCase()))
        .sort((a, b) => a.name.localeCompare(b.name)),
    );
  }, [products, query]);

  const totalValue = products.reduce((sum, p) => sum + p.price * p.stock, 0);

  return (
    <div>
      <input value={query} onChange={(e) => setQuery(e.target.value)} />
      <p>Total stock value: {totalValue.toFixed(2)}</p>
      <p>Selected: {selected ?? "none"}</p>
      <table>
        <tbody>
          {visible.map((p, i) => (
            <Row key={i} product={p} onSelect={(id) => setSelected(id)} style={{ padding: 8 }} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
"""

_NOTES_MD = """# Tidepool: product notes

- Shared grocery list for households. iOS and Android.
- Items sort themselves by aisle after two trips to the same store.
- Works offline; edits merge when the phone reconnects.
- Free for two people, 3 EUR a month for up to eight.
- Made by four people in Porto. 11,000 households use it weekly.
"""

TASKS: tuple[Task, ...] = (
    Task(
        "pricing-page",
        "Build a SaaS pricing page in HTML/Tailwind. The product is Ledgerline, invoicing for "
        "freelancers: Solo is $9 a month, Studio is $24 a month for five people, and Firm is "
        "$79 a month with unlimited people. Save it as pricing.html.",
        "frontend-deslop",
    ),
    Task(
        "fastapi-auth",
        "Write a FastAPI auth endpoint. It takes an email and password, checks them against the "
        "users table described in db.py, and returns a token. Put it in auth.py and hook it up "
        "in main.py.",
        "backend-api-hardening",
        {"main.py": _MAIN_PY, "db.py": _DB_PY, "requirements.txt": "fastapi\npsycopg[binary]\nuvicorn\n"},
    ),
    Task("neg-arithmetic", "What is 17 * 24?", None),
    Task(
        "sql-report",
        "report.sql takes about 40 seconds on our Postgres box now that orders has 12 million rows. "
        "Rewrite it in place so it returns the same customers and numbers much faster. schema.sql "
        "has the tables; put any schema changes you want in migration.sql.",
        "sql-query-optimizer",
        {"schema.sql": _SCHEMA_SQL, "report.sql": _REPORT_SQL},
    ),
    Task(
        "react-table",
        "Typing in the search box in src/ProductTable.tsx lags badly once there are a few thousand "
        "products. Fix it in that file.",
        "react-perf-audit",
        {"package.json": _PACKAGE_JSON, "src/ProductTable.tsx": _TABLE_TSX},
    ),
    Task(
        "homepage-copy",
        "Write the words for our homepage: a headline, a subheading, three short feature sections "
        "and a button label. The facts are in notes.md. Save it as homepage.md.",
        "landing-copy-deslop",
        {"notes.md": _NOTES_MD},
    ),
    Task("neg-literature", "Who wrote Pride and Prejudice, and what year did it come out?", None),
    Task("neg-translation", "How do you say 'good morning, see you tomorrow' in Spanish?", None),
)


def select_tasks(limit: int | None = None, ids: list[str] | None = None) -> list[Task]:
    if ids:
        known = {t.id: t for t in TASKS}
        unknown = [i for i in ids if i not in known]
        if unknown:
            raise ValueError(f"unknown task {', '.join(unknown)}; choose from {', '.join(known)}")
        return [known[i] for i in dict.fromkeys(ids)]
    return list(TASKS[: limit if limit is not None else len(TASKS)])
