import sqlite3
import csv
import os

# =====================================================
# PROJECT PATH
# =====================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE = os.path.join(
    BASE_DIR,
    "database.db"
)

CSV_FILE = os.path.join(
    BASE_DIR,
    "students.csv"
)

# =====================================================
# CHECK CSV
# =====================================================

if not os.path.exists(CSV_FILE):

    print()
    print("ERROR: students.csv not found!")
    print()
    print("Create this file:")
    print(CSV_FILE)
    print()

    exit()

# =====================================================
# DATABASE
# =====================================================

conn = sqlite3.connect(DATABASE)

cursor = conn.cursor()

# =====================================================
# CHECK STUDENTS TABLE
# =====================================================

cursor.execute("""
    CREATE TABLE IF NOT EXISTS students
    (
        register_no TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        college_id TEXT,
        department TEXT,
        year INTEGER
    )
""")

conn.commit()

# =====================================================
# READ CSV
# =====================================================

count = 0

with open(
    CSV_FILE,
    "r",
    encoding="utf-8-sig",
    newline=""
) as file:

    reader = csv.DictReader(file)

    print()
    print("==============================================")
    print("IMPORTING STUDENTS")
    print("==============================================")
    print()

    for row in reader:

        register_no = row["register_no"].strip()
        name = row["name"].strip()
        college_id = row["college_id"].strip()
        department = row["department"].strip()
        year = row["year"].strip()

        if not register_no:
            continue

        # =================================================
        # INSERT / UPDATE
        # =================================================

        cursor.execute(
            """
            INSERT INTO students
            (
                register_no,
                name,
                college_id,
                department,
                year
            )
            VALUES
            (
                ?,
                ?,
                ?,
                ?,
                ?
            )

            ON CONFLICT(register_no)
            DO UPDATE SET

                name = excluded.name,

                college_id = excluded.college_id,

                department = excluded.department,

                year = excluded.year
            """,
            (
                register_no,
                name,
                college_id,
                department,
                int(year)
            )
        )

        count += 1

        print(
            "Imported:",
            register_no,
            "|",
            name
        )

# =====================================================
# SAVE
# =====================================================

conn.commit()

# =====================================================
# VERIFY
# =====================================================

rows = cursor.execute(
    """
    SELECT
        register_no,
        name,
        college_id,
        department,
        year
    FROM students
    ORDER BY register_no
    """
).fetchall()

print()
print("==============================================")
print("IMPORT COMPLETED")
print("==============================================")

print(
    "Students imported:",
    count
)

print(
    "Students in database:",
    len(rows)
)

print()

# =====================================================
# DISPLAY
# =====================================================

for row in rows:

    print(
        row[0],
        "|",
        row[1],
        "|",
        row[2],
        "|",
        row[3],
        "| Year",
        row[4]
    )

print()

conn.close()

print("Database closed.")
print()