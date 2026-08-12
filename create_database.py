import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()
# Create students table
cursor.execute("""
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    register_no TEXT UNIQUE NOT NULL,
    college_id TEXT NOT NULL,
    department TEXT NOT NULL,
    year TEXT NOT NULL,
    photo_folder TEXT,
    face_registered INTEGER DEFAULT 0
)
""")
# Create attendance table
cursor.execute("""
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    register_no TEXT NOT NULL,
    attendance_date TEXT NOT NULL,
    attendance_time TEXT NOT NULL
)
""")

conn.commit()
conn.close()

print("Students table created successfully!")