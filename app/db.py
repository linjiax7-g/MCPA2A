from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional, List

from .config import get_db_path, load_environment

load_environment()
DB_PATH = get_db_path()


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    _ensure_parent(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def init_database(reset: bool = False) -> Path:
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
        print("Removed existing database to start fresh.")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            status TEXT DEFAULT 'active' CHECK(status IN ('active', 'disabled')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            issue TEXT NOT NULL,
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'resolved')),
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_customer_status ON customers(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ticket_customer ON tickets(customer_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ticket_status ON tickets(status)")

    if reset:
        customers = [
            (1, "Alice Johnson", "alice@example.com", "+1-555-0101", "active"),
            (2, "Bob Smith", "bob@example.com", "+1-555-0102", "active"),
            (3, "Carol White", "carol@example.com", "+1-555-0103", "active"),
            (4, "David Brown", "david@example.com", "+1-555-0104", "active"),
            (5, "Eve Davis", "eve@example.com", "+1-555-0105", "disabled"),
            (6, "Frank Miller", "frank@example.com", "+1-555-0106", "active"),
            (7, "Grace Wilson", "grace@example.com", "+1-555-0107", "active"),
            (8, "Henry Moore", "henry@example.com", "+1-555-0108", "disabled"),
            (12345, "Jordan Lee", "jordan@vip.example.com", "+1-555-7777", "active"),
            (12346, "Priya Desai", "priya@vip.example.com", "+1-555-8888", "active"),
        ]
        cursor.executemany(
            "INSERT OR IGNORE INTO customers (id, name, email, phone, status) VALUES (?, ?, ?, ?, ?)",
            customers,
        )

        tickets = [
            (1, "Unable to login to account", "open", "high"),
            (2, "Billing question about last invoice", "in_progress", "medium"),
            (3, "Feature request for dashboard", "open", "low"),
            (1, "Password reset not working", "resolved", "high"),
            (4, "Need help with API integration", "open", "medium"),
            (12345, "Premium onboarding consultation", "in_progress", "high"),
            (12345, "Double charge detected on invoice #4451", "open", "high"),
            (12346, "API rate limit guidance", "open", "medium"),
        ]
        cursor.executemany(
            "INSERT INTO tickets (customer_id, issue, status, priority) VALUES (?, ?, ?, ?)",
            tickets,
        )

    conn.commit()
    conn.close()

    print("Database initialized successfully.")
    return DB_PATH


def get_customer(customer_id: int) -> Dict[str, Any]:
    try:
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
            row = cursor.fetchone()
        if not row:
            return {"success": False, "error": f"Customer {customer_id} not found"}
        return {"success": True, "customer": row_to_dict(row)}
    except Exception as exc:  # pragma: no cover
        return {"success": False, "error": str(exc)}


def list_customers(status: Optional[str] = None, limit: int = 25) -> Dict[str, Any]:
    try:
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM customers"
            params: List[Any] = []
            if status:
                if status not in ("active", "disabled"):
                    return {"success": False, "error": "status must be 'active' or 'disabled'"}
                query += " WHERE status = ?"
                params.append(status)
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(max(1, min(limit, 100)))
            cursor.execute(query, params)
            rows = cursor.fetchall()
        return {"success": True, "customers": [row_to_dict(row) for row in rows]}
    except Exception as exc:  # pragma: no cover
        return {"success": False, "error": str(exc)}


def update_customer(customer_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if not data:
            return {"success": False, "error": "data must include at least one field"}
        allowed_fields = {"name", "email", "phone", "status"}
        updates = []
        params: List[Any] = []
        for field, value in data.items():
            if field not in allowed_fields:
                continue
            if field == "status" and value not in ("active", "disabled"):
                return {"success": False, "error": "status must be 'active' or 'disabled'"}
            updates.append(f"{field} = ?")
            params.append(value)
        if not updates:
            return {"success": False, "error": "No valid fields provided"}

        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            params.append(customer_id)
            cursor.execute(
                f"UPDATE customers SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                params,
            )
            if cursor.rowcount == 0:
                return {"success": False, "error": f"Customer {customer_id} not found"}
            conn.commit()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
            updated = cursor.fetchone()
        return {"success": True, "customer": row_to_dict(updated)}
    except Exception as exc:  # pragma: no cover
        return {"success": False, "error": str(exc)}


def create_ticket(
    customer_id: int, issue: str, priority: str = "medium", status: str = "open"
) -> Dict[str, Any]:
    try:
        if priority not in ("low", "medium", "high"):
            return {"success": False, "error": "priority must be 'low', 'medium', or 'high'"}
        if status not in ("open", "in_progress", "resolved"):
            return {"success": False, "error": "status must be 'open', 'in_progress', or 'resolved'"}

        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,))
            if not cursor.fetchone():
                return {"success": False, "error": f"Customer {customer_id} not found"}
            cursor.execute(
                "INSERT INTO tickets (customer_id, issue, status, priority) VALUES (?, ?, ?, ?)",
                (customer_id, issue, status, priority),
            )
            ticket_id = cursor.lastrowid
            conn.commit()
            cursor.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
            ticket = cursor.fetchone()
        return {"success": True, "ticket": row_to_dict(ticket)}
    except Exception as exc:  # pragma: no cover
        return {"success": False, "error": str(exc)}


def get_customer_history(customer_id: int) -> Dict[str, Any]:
    try:
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
            if not cursor.fetchone():
                return {"success": False, "error": f"Customer {customer_id} not found"}
            cursor.execute(
                "SELECT * FROM tickets WHERE customer_id = ? ORDER BY created_at DESC",
                (customer_id,),
            )
            rows = cursor.fetchall()
        return {"success": True, "tickets": [row_to_dict(row) for row in rows]}
    except Exception as exc:  # pragma: no cover
        return {"success": False, "error": str(exc)}



