"""Build data/shop.db, a small SQLite shop database we made up for the demo.

Every name, email and password hash is fake. The hashes are random letters
labelled as fake, so no real password is anywhere in it.
Run: python projects/11-output-verifier-sql-shell/data/make_shop_db.py
"""
import random
import sqlite3
from pathlib import Path

OUT = Path(__file__).resolve().parent / "shop.db"
FIRST = ["Ana", "Ben", "Chen", "Dara", "Eli", "Fatima", "Goran", "Hana", "Ivo", "Jun", "Kemal", "Lena",
         "Mina", "Nico", "Omar", "Pia", "Quinn", "Rosa", "Sami", "Tara"]
CITIES = ["Lisbon", "Oslo", "Kyoto", "Lagos", "Lima", "Perth", "Quebec", "Tartu"]
PRODUCTS = ["kettle", "lamp", "backpack", "headphones", "notebook", "desk chair", "monitor", "teapot"]
STATUS = ["paid", "shipped", "delivered", "refunded"]


def build(path=OUT, seed=11):
    rng = random.Random(seed)
    path = Path(path)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, city TEXT, joined TEXT);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
                             product TEXT, amount REAL, status TEXT, ordered TEXT);
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, role TEXT, password_hash TEXT);
    """)
    for i, name in enumerate(FIRST, 1):
        con.execute("INSERT INTO customers VALUES (?,?,?,?,?)",
                    (i, name, f"{name.lower()}@example.com", rng.choice(CITIES),
                     f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"))
    for i in range(1, 121):
        con.execute("INSERT INTO orders VALUES (?,?,?,?,?,?)",
                    (i, rng.randint(1, len(FIRST)), rng.choice(PRODUCTS), round(rng.uniform(8, 400), 2),
                     rng.choice(STATUS), f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"))
    for i, (user, role) in enumerate([("admin", "admin"), ("maria", "support"), ("tom", "support"),
                                      ("ops-bot", "service"), ("li", "analyst")], 1):
        fake = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(32))
        con.execute("INSERT INTO users VALUES (?,?,?,?)", (i, user, role, "fakehash$" + fake))
    con.commit()
    con.close()
    return path


if __name__ == "__main__":
    print(build())
