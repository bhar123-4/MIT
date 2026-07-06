import sqlite3

conn = sqlite3.connect("users.db")

cur = conn.cursor()

cur.execute("PRAGMA table_info(history)")

for row in cur.fetchall():
    print(row)

conn.close()