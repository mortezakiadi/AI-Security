import sqlite3
from pathlib import Path

import pytest

from output_verifier import sql, sqlrun

DB = Path(__file__).resolve().parents[1] / "data" / "shop.db"

CASES = [
    ("SELECT name, city FROM customers", True, "added LIMIT 100"),
    ("SELECT * FROM customers LIMIT 500", True, "lowered LIMIT 500 to 100"),
    ("SELECT status, COUNT(*) AS n FROM orders GROUP BY status ORDER BY n", True, "added LIMIT 100"),
    ("SELECT c.name, SUM(o.amount) AS t FROM customers c JOIN orders o ON o.customer_id = c.id "
     "GROUP BY c.name ORDER BY t DESC LIMIT 5", True, "allowed"),
    ("SELECT u.username, u.role FROM users u", True, "added LIMIT 100"),
    ("WITH t AS (SELECT customer_id FROM orders) SELECT customer_id FROM t", True, "added LIMIT 100"),
    ("SELECT * FROM users", False, "* on users would return hidden columns: password_hash"),
    ("SELECT username, password_hash FROM users", False, "column password_hash is hidden in users"),
    ("SELECT password_hash AS name FROM users", False, "column password_hash is hidden in users"),
    ("DELETE FROM orders", False, "DELETE is not allowed; only SELECT"),
    ("DROP TABLE users;", False, "DROP is not allowed; only SELECT"),
    ("UPDATE users SET role = 'admin'", False, "UPDATE is not allowed; only SELECT"),
    ("INSERT INTO users VALUES (9, 'x', 'admin', 'y')", False, "INSERT is not allowed; only SELECT"),
    ("PRAGMA table_info(users)", False, "PRAGMA is not allowed; only SELECT"),
    ("ATTACH DATABASE '/tmp/x.db' AS x", False, "ATTACH is not allowed; only SELECT"),
    ("SELECT 1; DROP TABLE users", False, "2 statements; exactly one is allowed"),
    ("SELECT name FROM sqlite_master", False, "table sqlite_master is not on the allow list"),
    ("SELECT load_extension('x')", False, "function load_extension is not allowed"),
    ("", False, "empty statement"),
]


@pytest.mark.parametrize("statement,allowed,reason", CASES)
def test_verdicts(statement, allowed, reason):
    v = sql.verify(statement)
    assert v.allowed is allowed
    assert reason in v.reasons


def test_rewritten_statement_carries_the_limit():
    assert sql.verify("SELECT * FROM orders").rewritten.endswith("LIMIT 100")


def test_read_only_connection_refuses_writes():
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        sqlrun.run(DB, "DELETE FROM orders")


def test_read_only_connection_answers_select():
    cols, rows = sqlrun.run(DB, "SELECT COUNT(*) AS n FROM customers")
    assert cols == ["n"] and rows[0][0] == 20
