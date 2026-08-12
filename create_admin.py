import sqlite3
from werkzeug.security import generate_password_hash

DATABASE = "database.db"

username = input("Enter admin username: ").strip()
password = input("Enter admin password: ").strip()

if not username or not password:
    print("Username and password cannot be empty.")
    exit()

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Create admins table if it does not exist
cursor.execute("""
CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL
)
""")

# Create password hash
password_hash = generate_password_hash(password)

# Check whether username already exists
existing = cursor.execute(
    "SELECT id FROM admins WHERE username = ?",
    (username,)
).fetchone()

if existing:

    cursor.execute("""
        UPDATE admins
        SET password = ?
        WHERE username = ?
    """, (password_hash, username))

    print()
    print("Admin password updated successfully.")

else:

    cursor.execute("""
        INSERT INTO admins (username, password)
        VALUES (?, ?)
    """, (username, password_hash))

    print()
    print("Admin account created successfully.")

conn.commit()
conn.close()

print()
print("Username:", username)
print("You can now run: python app.py")