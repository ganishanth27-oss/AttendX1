import sqlite3
import os

# =========================================================
# PROJECT PATH
# =========================================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

DATABASE = os.path.join(
    BASE_DIR,
    "database.db"
)

FACE_FOLDER = os.path.join(
    BASE_DIR,
    "face",
    "student_faces"
)

# =========================================================
# CHECK FACE FOLDER
# =========================================================

if not os.path.exists(FACE_FOLDER):

    print()
    print("ERROR: student_faces folder not found")
    print(FACE_FOLDER)
    print()

    exit()

# =========================================================
# GET EXISTING FACE FOLDERS
# =========================================================

register_numbers = []

for folder in os.listdir(FACE_FOLDER):

    folder_path = os.path.join(
        FACE_FOLDER,
        folder
    )

    if os.path.isdir(folder_path):

        register_numbers.append(
            folder
        )

# =========================================================
# SORT
# =========================================================

register_numbers.sort()

# =========================================================
# SHOW
# =========================================================

print()
print("==========================================")
print("EXISTING FACE STUDENTS")
print("==========================================")
print()

for register_no in register_numbers:

    print(register_no)

print()

print(
    "Total face folders:",
    len(register_numbers)
)

# =========================================================
# DATABASE
# =========================================================

conn = sqlite3.connect(
    DATABASE
)

cursor = conn.cursor()

# =========================================================
# IMPORT STUDENTS
# =========================================================

inserted = 0
already_exists = 0

for register_no in register_numbers:

    # -----------------------------------------------------
    # CHECK EXISTING
    # -----------------------------------------------------

    existing = cursor.execute(
        """
        SELECT id
        FROM students
        WHERE register_no = ?
        """,
        (register_no,)
    ).fetchone()

    if existing:

        already_exists += 1

        continue

    # -----------------------------------------------------
    # TEMPORARY STUDENT NAME
    # -----------------------------------------------------

    name = "Student " + register_no

    college_id = register_no

    department = "CSBS"

    year = "2"

    photo_folder = os.path.join(
        "face",
        "student_faces",
        register_no
    )

    # -----------------------------------------------------
    # INSERT
    # -----------------------------------------------------

    cursor.execute(
        """
        INSERT INTO students
        (
            name,
            register_no,
            college_id,
            department,
            year,
            photo_folder
        )

        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            name,
            register_no,
            college_id,
            department,
            year,
            photo_folder
        )
    )

    inserted += 1

# =========================================================
# SAVE
# =========================================================

conn.commit()

conn.close()

# =========================================================
# RESULT
# =========================================================

print()
print("==========================================")
print("IMPORT COMPLETED")
print("==========================================")
print()

print(
    "New students inserted:",
    inserted
)

print(
    "Already existing:",
    already_exists
)

print(
    "Total face folders:",
    len(register_numbers)
)

print()