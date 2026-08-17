from flask import (
    Flask,
    render_template,
    request,
    redirect,
    session,
    send_file,
    flash,
    jsonify
)

from werkzeug.security import check_password_hash
from openpyxl import Workbook

import sqlite3
import subprocess
import sys
import os
import cv2
import numpy as np

from datetime import datetime

from firebase_service import firebase_service
from face.recognize_faces import recognize_frame


# =========================================================
# FLASK APPLICATION
# =========================================================

app = Flask(__name__)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "faceattendance_secret_key"
)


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


# =========================================================
# FOUR ATTENDANCE PERIODS
# =========================================================

TOTAL_BREAKS = 4

BREAK_NAMES = {
    1: "Period 1",
    2: "Period 2",
    3: "Period 3",
    4: "Period 4"
}


# =========================================================
# DEPARTMENTS
# =========================================================

DEPARTMENTS = [
    item.strip()
    for item in os.getenv(
        "DEPARTMENTS",
        "CSBS,AI&DS,AERO"
    ).split(",")
    if item.strip()
]


# =========================================================
# DATABASE CONNECTION
# =========================================================

def get_connection():

    conn = sqlite3.connect(
        DATABASE
    )

    conn.row_factory = sqlite3.Row

    return conn


# =========================================================
# LOGIN CHECK
# =========================================================

def login_required():

    return "admin" in session


# =========================================================
# CREATE / UPDATE DATABASE
# =========================================================

def ensure_hitl_schema():

    conn = get_connection()

    cursor = conn.cursor()

    # =====================================================
    # STUDENTS TABLE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            register_no TEXT UNIQUE NOT NULL,

            college_id TEXT,

            department TEXT,

            year TEXT,

            photo_folder TEXT
        )
    """)

    # =====================================================
    # ADMINS TABLE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            username TEXT UNIQUE NOT NULL,

            password TEXT NOT NULL
        )
    """)

    # =====================================================
    # ATTENDANCE TABLE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            register_no TEXT NOT NULL,

            attendance_date TEXT NOT NULL,

            attendance_time TEXT NOT NULL,

            session_id TEXT,

            break_no INTEGER,

            ai_status TEXT DEFAULT 'Present',

            ai_confidence REAL,

            human_status TEXT,

            final_status TEXT DEFAULT 'Present',

            review_status TEXT DEFAULT 'Auto Approved',

            reviewed_by TEXT,

            reviewed_at TEXT,

            correction_reason TEXT,

            updated_at TEXT
        )
    """)

    # =====================================================
    # CHECK ATTENDANCE COLUMNS
    # =====================================================

    cursor.execute(
        "PRAGMA table_info(attendance)"
    )

    existing_columns = {
        row["name"]
        for row in cursor.fetchall()
    }

    columns = {

        "session_id": "TEXT",

        "break_no": "INTEGER",

        "ai_status":
            "TEXT DEFAULT 'Present'",

        "ai_confidence":
            "REAL",

        "human_status":
            "TEXT",

        "final_status":
            "TEXT DEFAULT 'Present'",

        "review_status":
            "TEXT DEFAULT 'Auto Approved'",

        "reviewed_by":
            "TEXT",

        "reviewed_at":
            "TEXT",

        "correction_reason":
            "TEXT",

        "updated_at":
            "TEXT"
    }

    for column, definition in columns.items():

        if column not in existing_columns:

            cursor.execute(
                f"""
                ALTER TABLE attendance
                ADD COLUMN {column} {definition}
                """
            )

    # =====================================================
    # AUDIT TABLE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance_audit (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            attendance_id INTEGER,

            register_no TEXT,

            student_name TEXT,

            previous_status TEXT,

            new_status TEXT,

            ai_status TEXT,

            ai_confidence REAL,

            action TEXT,

            reason TEXT,

            changed_by TEXT,

            changed_at TEXT
        )
    """)

    # =====================================================
    # ATTENDANCE SESSIONS
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance_sessions (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            session_id TEXT UNIQUE,

            date TEXT,

            start_time TEXT,

            end_time TEXT,

            department TEXT,

            year TEXT,

            break_no INTEGER,

            taken_by TEXT,

            status TEXT
        )
    """)

    # =====================================================
    # DEFAULT ATTENDANCE VALUES
    # =====================================================

    cursor.execute("""
        UPDATE attendance

        SET

            ai_status =
                COALESCE(
                    ai_status,
                    'Present'
                ),

            final_status =
                COALESCE(
                    final_status,
                    'Present'
                ),

            review_status =
                COALESCE(
                    review_status,
                    'Auto Approved'
                )
    """)

    conn.commit()

    conn.close()


# =========================================================
# RUN DATABASE SETUP
# =========================================================

ensure_hitl_schema()


# =========================================================
# AUDIT FUNCTION
# =========================================================
# =========================================================
# AUDIT FUNCTION
# =========================================================

# =========================================================
# WRITE ATTENDANCE AUDIT
# =========================================================

def write_audit(
    conn,
    attendance_row,
    new_status,
    action,
    reason,
    changed_by
):

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # -----------------------------------------------------
    # OLD STATUS
    # -----------------------------------------------------

    previous_status = (
        attendance_row["final_status"]
        if attendance_row["final_status"]
        else "Present"
    )

    # -----------------------------------------------------
    # STUDENT NAME
    # -----------------------------------------------------

    try:

        student_name = attendance_row["name"]

    except Exception:

        student_name = None


    if not student_name:

        student_name = "Unknown Student"


    # -----------------------------------------------------
    # AI VALUES
    # -----------------------------------------------------

    ai_status = None
    ai_confidence = None

    try:
        ai_status = attendance_row["ai_status"]
    except Exception:
        pass

    try:
        ai_confidence = attendance_row["ai_confidence"]
    except Exception:
        pass


    # -----------------------------------------------------
    # INSERT AUDIT RECORD
    # -----------------------------------------------------

    conn.execute(
        """
        INSERT INTO attendance_audit
        (
            attendance_id,
            register_no,
            student_name,
            previous_status,
            new_status,
            ai_status,
            ai_confidence,
            action,
            reason,
            changed_by,
            changed_at
        )

        VALUES
        (
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?
        )
        """,

        (
            attendance_row["id"],
            attendance_row["register_no"],
            student_name,
            previous_status,
            new_status,
            ai_status,
            ai_confidence,
            action,
            reason,
            changed_by,
            now
        )
    )
    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # Get previous attendance status
    previous_status = (
        attendance_row["final_status"]
        or "Present"
    )

    # Get student name
    if (
        "name" in attendance_row.keys()
        and attendance_row["name"]
    ):
        student_name = attendance_row["name"]
    else:
        student_name = "Unknown Student"

    # =====================================================
    # INSERT AUDIT RECORD
    # =====================================================

    conn.execute(
        """
        INSERT INTO attendance_audit
        (
            attendance_id,
            register_no,
            student_name,
            previous_status,
            new_status,
            ai_status,
            ai_confidence,
            action,
            reason,
            changed_by,
            changed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            attendance_row["id"],
            attendance_row["register_no"],
            student_name,
            previous_status,
            new_status,
            attendance_row["ai_status"],
            attendance_row["ai_confidence"],
            action,
            reason,
            changed_by,
            now
        )
    )

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    previous_status = (
        attendance_row["final_status"]
        or "Present"
    )

    if (
        "name" in attendance_row.keys()
        and attendance_row["name"]
    ):

        student_name = attendance_row["name"]

    else:

        student_name = "Unknown Student"

    conn.execute(
        """
        INSERT INTO attendance_audit
        (
            attendance_id,
            register_no,
            student_name,
            previous_status,
            new_status,
            ai_status,
            ai_confidence,
            action,
            reason,
            changed_by,
            changed_at
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,

        (
            attendance_row["id"],
            attendance_row["register_no"],
            student_name,
            previous_status,
            new_status,
            attendance_row["ai_status"],
            attendance_row["ai_confidence"],
            action,
            reason,
            changed_by,
            now
        )
    )


# =========================================================
# HOME
# =========================================================

@app.route("/")
def index():

    return redirect("/login")


# =========================================================
# LOGIN
# =========================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if request.method == "POST":

        username = request.form.get(
            "username",
            ""
        ).strip()

        password = request.form.get(
            "password",
            ""
        )

        conn = get_connection()

        admin = conn.execute(
            """
            SELECT *
            FROM admins
            WHERE username = ?
            """,

            (username,)
        ).fetchone()

        conn.close()

        if admin:

            try:

                password_correct = check_password_hash(
                    admin["password"],
                    password
                )

            except Exception:

                password_correct = False

            if password_correct:

                session["admin"] = username

                return redirect(
                    "/dashboard"
                )

        return render_template(
            "login.html",
            error="Invalid Username or Password"
        )

    return render_template(
        "login.html"
    )


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
def dashboard():

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    today = datetime.now().strftime(
        "%Y-%m-%d"
    )

    total_students = conn.execute(
        """
        SELECT COUNT(*)
        FROM students
        """
    ).fetchone()[0]

    # =====================================================
    # PERIOD COUNTS
    # =====================================================

    break_counts = {}

    for break_no in range(
        1,
        TOTAL_BREAKS + 1
    ):

        count = conn.execute(
            """
            SELECT COUNT(
                DISTINCT register_no
            )

            FROM attendance

            WHERE attendance_date = ?

            AND break_no = ?

            AND final_status = 'Present'
            """,

            (
                today,
                break_no
            )
        ).fetchone()[0]

        break_counts[break_no] = count

    # =====================================================
    # STUDENTS + 4 PERIOD STATUS
    # =====================================================

    student_rows = conn.execute(
        """
        SELECT

            students.register_no,

            students.name,

            students.college_id,

            students.department,

            students.year,

            CASE
                WHEN MAX(
                    CASE
                        WHEN attendance.break_no = 1
                        AND attendance.final_status = 'Present'
                        THEN 1
                        ELSE 0
                    END
                ) = 1
                THEN 1
                ELSE 0
            END AS p1,

            CASE
                WHEN MAX(
                    CASE
                        WHEN attendance.break_no = 2
                        AND attendance.final_status = 'Present'
                        THEN 1
                        ELSE 0
                    END
                ) = 1
                THEN 1
                ELSE 0
            END AS p2,

            CASE
                WHEN MAX(
                    CASE
                        WHEN attendance.break_no = 3
                        AND attendance.final_status = 'Present'
                        THEN 1
                        ELSE 0
                    END
                ) = 1
                THEN 1
                ELSE 0
            END AS p3,

            CASE
                WHEN MAX(
                    CASE
                        WHEN attendance.break_no = 4
                        AND attendance.final_status = 'Present'
                        THEN 1
                        ELSE 0
                    END
                ) = 1
                THEN 1
                ELSE 0
            END AS p4

        FROM students

        LEFT JOIN attendance

        ON students.register_no =
           attendance.register_no

        AND attendance.attendance_date = ?

        GROUP BY

            students.register_no,
            students.name,
            students.college_id,
            students.department,
            students.year

        ORDER BY students.register_no
        """,

        (today,)
    ).fetchall()

    student_attendance = []

    today_present = 0

    for student in student_rows:

        p1 = student["p1"] or 0
        p2 = student["p2"] or 0
        p3 = student["p3"] or 0
        p4 = student["p4"] or 0

        count = p1 + p2 + p3 + p4

        if count == 4:

            status = "Present"

            today_present += 1

        else:

            status = "Absent"

        student_attendance.append(
            {
                "register_no":
                    student["register_no"],

                "name":
                    student["name"],

                "college_id":
                    student["college_id"],

                "department":
                    student["department"],

                "year":
                    student["year"],

                "p1": p1,
                "p2": p2,
                "p3": p3,
                "p4": p4,

                "count": count,

                "status": status
            }
        )

    today_absent = (
        total_students -
        today_present
    )

    today_partial = 0

    if total_students > 0:

        attendance_percentage = (
            today_present /
            total_students
        ) * 100

    else:

        attendance_percentage = 0

    attendance_percentage = min(
        attendance_percentage,
        100
    )

    # =====================================================
    # DEPARTMENTS
    # =====================================================

    total_departments = conn.execute(
        """
        SELECT COUNT(
            DISTINCT department
        )

        FROM students

        WHERE department IS NOT NULL

        AND department != ''
        """
    ).fetchone()[0]

    rows = conn.execute(
        """
        SELECT

            department,

            COUNT(*) AS total

        FROM students

        WHERE department IS NOT NULL

        AND department != ''

        GROUP BY department

        ORDER BY department
        """
    ).fetchall()

    department_data = []

    for row in rows:

        department_data.append(
            {
                "department":
                    row["department"],

                "total":
                    row["total"]
            }
        )

    conn.close()

    return render_template(
        "dashboard.html",

        total_students=total_students,

        today_attendance=today_present,

        today_present=today_present,

        today_partial=today_partial,

        today_absent=today_absent,

        attendance_percentage=round(
            attendance_percentage,
            2
        ),

        total_departments=total_departments,

        department_data=department_data,

        break_counts=break_counts,

        period_counts=break_counts,

        student_attendance=student_attendance,

        students=student_attendance,

        total_breaks=TOTAL_BREAKS,

        break_names=BREAK_NAMES,

        today=today
    )


# =========================================================
# REAL-TIME DASHBOARD API
# =========================================================

@app.route("/api/dashboard")
def dashboard_api():

    if not login_required():

        return {
            "error": "Unauthorized"
        }, 401

    conn = get_connection()

    today = datetime.now().strftime(
        "%Y-%m-%d"
    )

    total_students = conn.execute(
        """
        SELECT COUNT(*)
        FROM students
        """
    ).fetchone()[0]

    break_counts = {}

    for break_no in range(1, 5):

        count = conn.execute(
            """
            SELECT COUNT(
                DISTINCT register_no
            )

            FROM attendance

            WHERE attendance_date = ?

            AND break_no = ?

            AND final_status = 'Present'
            """,

            (
                today,
                break_no
            )
        ).fetchone()[0]

        break_counts[
            str(break_no)
        ] = count

    rows = conn.execute(
        """
        SELECT

            students.register_no,

            students.name,

            MAX(
                CASE
                    WHEN attendance.break_no = 1
                    AND attendance.final_status = 'Present'
                    THEN 1
                    ELSE 0
                END
            ) AS p1,

            MAX(
                CASE
                    WHEN attendance.break_no = 2
                    AND attendance.final_status = 'Present'
                    THEN 1
                    ELSE 0
                END
            ) AS p2,

            MAX(
                CASE
                    WHEN attendance.break_no = 3
                    AND attendance.final_status = 'Present'
                    THEN 1
                    ELSE 0
                END
            ) AS p3,

            MAX(
                CASE
                    WHEN attendance.break_no = 4
                    AND attendance.final_status = 'Present'
                    THEN 1
                    ELSE 0
                END
            ) AS p4

        FROM students

        LEFT JOIN attendance

        ON students.register_no =
           attendance.register_no

        AND attendance.attendance_date = ?

        GROUP BY

            students.register_no,
            students.name

        ORDER BY students.register_no
        """,

        (today,)
    ).fetchall()

    student_data = []

    today_present = 0

    for row in rows:

        p1 = row["p1"] or 0
        p2 = row["p2"] or 0
        p3 = row["p3"] or 0
        p4 = row["p4"] or 0

        count = p1 + p2 + p3 + p4

        if count == 4:

            status = "Present"

            today_present += 1

        else:

            status = "Absent"

        student_data.append(
            {
                "name": row["name"],
                "register_no": row["register_no"],
                "p1": p1,
                "p2": p2,
                "p3": p3,
                "p4": p4,
                "count": count,
                "status": status
            }
        )

    today_absent = (
        total_students -
        today_present
    )

    if total_students > 0:

        percentage = (
            today_present /
            total_students
        ) * 100

    else:

        percentage = 0

    percentage = min(
        percentage,
        100
    )

    conn.close()

    return {

        "date": today,

        "total_students":
            total_students,

        "present":
            today_present,

        "full_present":
            today_present,

        "partial": 0,

        "absent":
            today_absent,

        "percentage":
            round(
                percentage,
                2
            ),

        "period1":
            break_counts.get("1", 0),

        "period2":
            break_counts.get("2", 0),

        "period3":
            break_counts.get("3", 0),

        "period4":
            break_counts.get("4", 0),

        "breaks":
            break_counts,

        "students":
            student_data
    }


# =========================================================
# ADMIN PROFILE
# =========================================================

@app.route("/admin_profile")
def admin_profile():

    if not login_required():

        return redirect("/login")

    username = session.get(
        "admin",
        "Admin"
    )

    return render_template(
        "admin_profile.html",
        username=username
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =========================================================
# ATTENDANCE PAGE
# =========================================================

@app.route("/attendance")
def attendance():

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    attendance = conn.execute(
        """
        SELECT

            attendance.id,

            attendance.register_no,

            students.name,

            students.college_id,

            students.department,

            students.year,

            attendance.attendance_date,

            attendance.attendance_time,

            attendance.session_id,

            attendance.break_no,

            attendance.ai_status,

            attendance.ai_confidence,

            attendance.human_status,

            attendance.final_status,

            attendance.review_status,

            attendance.reviewed_by,

            attendance.correction_reason

        FROM attendance

        LEFT JOIN students

        ON attendance.register_no =
           students.register_no

        ORDER BY

            attendance.attendance_date DESC,

            attendance.attendance_time DESC
        """
    ).fetchall()

    conn.close()

    return render_template(
        "attendance.html",

        attendance=attendance,

        departments=DEPARTMENTS,

        total_breaks=TOTAL_BREAKS,

        break_names=BREAK_NAMES
    )


# =========================================================
# REVIEW ATTENDANCE
# =========================================================

@app.route(
    "/attendance/<int:attendance_id>/review",
    methods=["POST"]
)
def review_attendance(
    attendance_id
):

    if not login_required():

        return redirect("/login")

    action = request.form.get(
        "action",
        ""
    ).strip()

    reason = request.form.get(
        "reason",
        ""
    ).strip()

    action_map = {

        "confirm_present":
            (
                "Present",
                "HUMAN_CONFIRMED"
            ),

        "mark_present":
            (
                "Present",
                "MANUAL_PRESENT"
            ),

        "mark_absent":
            (
                "Absent",
                "MANUAL_ABSENT"
            ),

        "clear":
            (
                "Cleared",
                "CLEARED"
            )
    }

    if action not in action_map:

        flash(
            "Invalid attendance action.",
            "danger"
        )

        return redirect(
            "/attendance"
        )

    if not reason:

        flash(
            "A correction reason is required.",
            "danger"
        )

        return redirect(
            "/attendance"
        )

    new_status, audit_action = (
        action_map[action]
    )

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    conn = get_connection()

    attendance_row = conn.execute(
        """
        SELECT

            attendance.*,

            students.name

        FROM attendance

        LEFT JOIN students

        ON attendance.register_no =
           students.register_no

        WHERE attendance.id = ?
        """,

        (attendance_id,)
    ).fetchone()

    if attendance_row is None:

        conn.close()

        flash(
            "Attendance record not found.",
            "danger"
        )

        return redirect(
            "/attendance"
        )

    write_audit(
        conn,

        attendance_row,

        new_status,

        audit_action,

        reason,

        session.get(
            "admin",
            "admin"
        )
    )

    conn.execute(
        """
        UPDATE attendance

        SET

            human_status = ?,

            final_status = ?,

            review_status =
                'Human Verified',

            reviewed_by = ?,

            reviewed_at = ?,

            correction_reason = ?,

            updated_at = ?

        WHERE id = ?
        """,

        (
            new_status,

            new_status,

            session.get(
                "admin",
                "admin"
            ),

            now,

            reason,

            now,

            attendance_id
        )
    )

    conn.commit()

    updated = conn.execute(
        """
        SELECT *
        FROM attendance
        WHERE id = ?
        """,

        (attendance_id,)
    ).fetchone()

    conn.close()

    try:

        firebase_service.sync_attendance(
            updated
        )

    except Exception:

        pass

    flash(
        "Attendance updated.",
        "success"
    )

    return redirect(
        "/attendance"
    )

# =========================================================
# MANUAL ATTENDANCE
# =========================================================

@app.route(
    "/attendance/manual",
    methods=["POST"]
)
def manual_attendance():

    if not login_required():
        return redirect("/login")


    # -----------------------------------------------------
    # GET FORM DATA
    # -----------------------------------------------------

    register_no = request.form.get(
        "register_no",
        ""
    ).strip()

    final_status = request.form.get(
        "final_status",
        ""
    ).strip()

    reason = request.form.get(
        "reason",
        ""
    ).strip()

    break_no = request.form.get(
        "break_no",
        "1"
    ).strip()


    # -----------------------------------------------------
    # BREAK NUMBER
    # -----------------------------------------------------

    try:

        break_no = int(break_no)

    except ValueError:

        break_no = 1


    if break_no < 1 or break_no > 4:

        break_no = 1


    # -----------------------------------------------------
    # VALIDATION
    # -----------------------------------------------------

    if not register_no:

        flash(
            "Register number is required.",
            "danger"
        )

        return redirect("/attendance")


    if final_status not in [
        "Present",
        "Absent",
        "Cleared"
    ]:

        flash(
            "Invalid attendance status.",
            "danger"
        )

        return redirect("/attendance")


    if not reason:

        flash(
            "Reason is required.",
            "danger"
        )

        return redirect("/attendance")


    # -----------------------------------------------------
    # DATE/TIME
    # -----------------------------------------------------

    now = datetime.now()

    today = now.strftime(
        "%Y-%m-%d"
    )

    current_time = now.strftime(
        "%H:%M:%S"
    )

    stamp = now.strftime(
        "%Y-%m-%d %H:%M:%S"
    )


    session_id = (
        today
        + "-BREAK-"
        + str(break_no)
    )


    # -----------------------------------------------------
    # DATABASE
    # -----------------------------------------------------

    conn = get_connection()

    try:

        # -------------------------------------------------
        # FIND STUDENT
        # -------------------------------------------------

        student = conn.execute(
            """
            SELECT *
            FROM students
            WHERE register_no = ?
            """,

            (register_no,)
        ).fetchone()


        if student is None:

            flash(
                "Student register number not found.",
                "danger"
            )

            return redirect("/attendance")


        # -------------------------------------------------
        # CHECK EXISTING ATTENDANCE
        # -------------------------------------------------

        existing = conn.execute(
            """
            SELECT *
            FROM attendance

            WHERE register_no = ?

            AND attendance_date = ?

            AND break_no = ?
            """,

            (
                register_no,
                today,
                break_no
            )
        ).fetchone()


        if existing:

            # ---------------------------------------------
            # IMPORTANT:
            # UPDATE EXISTING RECORD INSTEAD OF IGNORING IT
            # ---------------------------------------------

            old_status = (
                existing["final_status"]
                or "Present"
            )


            attendance_id = existing["id"]


            # ---------------------------------------------
            # GET STUDENT NAME
            # ---------------------------------------------

            row = conn.execute(
                """
                SELECT
                    attendance.*,
                    students.name

                FROM attendance

                LEFT JOIN students
                ON attendance.register_no =
                   students.register_no

                WHERE attendance.id = ?
                """,

                (attendance_id,)
            ).fetchone()


            # ---------------------------------------------
            # WRITE AUDIT FIRST
            # ---------------------------------------------

            write_audit(
                conn,
                row,
                final_status,
                "MANUAL_" + final_status.upper(),
                reason,
                session.get(
                    "admin",
                    "Admin"
                )
            )


            # ---------------------------------------------
            # UPDATE ATTENDANCE
            # ---------------------------------------------

            conn.execute(
                """
                UPDATE attendance

                SET
                    human_status = ?,
                    final_status = ?,
                    review_status = 'Human Verified',
                    reviewed_by = ?,
                    reviewed_at = ?,
                    correction_reason = ?,
                    updated_at = ?

                WHERE id = ?
                """,

                (
                    final_status,
                    final_status,
                    session.get(
                        "admin",
                        "Admin"
                    ),
                    stamp,
                    reason,
                    stamp,
                    attendance_id
                )
            )


            conn.commit()


            flash(
                "Attendance updated and audit history saved.",
                "success"
            )


            return redirect(
                "/attendance"
            )


        # -------------------------------------------------
        # CREATE NEW ATTENDANCE
        # -------------------------------------------------

        conn.execute(
            """
            INSERT INTO attendance
            (
                register_no,
                attendance_date,
                attendance_time,
                session_id,
                break_no,
                ai_status,
                human_status,
                final_status,
                review_status,
                reviewed_by,
                reviewed_at,
                correction_reason,
                updated_at
            )

            VALUES
            (
                ?,
                ?,
                ?,
                ?,
                ?,
                'Not Recognized',
                ?,
                ?,
                'Human Verified',
                ?,
                ?,
                ?,
                ?
            )
            """,

            (
                register_no,
                today,
                current_time,
                session_id,
                break_no,
                final_status,
                final_status,
                session.get(
                    "admin",
                    "Admin"
                ),
                stamp,
                reason,
                stamp
            )
        )


        # -------------------------------------------------
        # GET NEW ID
        # -------------------------------------------------

        attendance_id = conn.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]


        # -------------------------------------------------
        # GET COMPLETE RECORD
        # -------------------------------------------------

        row = conn.execute(
            """
            SELECT
                attendance.*,
                students.name

            FROM attendance

            LEFT JOIN students
            ON attendance.register_no =
               students.register_no

            WHERE attendance.id = ?
            """,

            (attendance_id,)
        ).fetchone()


        # -------------------------------------------------
        # WRITE AUDIT
        # -------------------------------------------------

        write_audit(
            conn,
            row,
            final_status,
            "MANUAL_" + final_status.upper(),
            reason,
            session.get(
                "admin",
                "Admin"
            )
        )


        # -------------------------------------------------
        # COMMIT
        # -------------------------------------------------

        conn.commit()


        flash(
            "Attendance saved and audit history created.",
            "success"
        )


    except Exception as e:

        conn.rollback()

        print(
            "MANUAL ATTENDANCE ERROR:",
            str(e)
        )

        flash(
            "Attendance error: "
            + str(e),
            "danger"
        )

    finally:

        conn.close()


    return redirect(
        "/attendance"
    )

# =========================================================
# ATTENDANCE AUDIT HISTORY
# =========================================================

@app.route("/attendance_history")
def attendance_history():

    if not login_required():
        return redirect("/login")

    conn = get_connection()

    try:

        audit = conn.execute(
            """
            SELECT
                id,
                attendance_id,
                register_no,
                student_name,
                previous_status,
                new_status,
                ai_status,
                ai_confidence,
                action,
                reason,
                changed_by,
                changed_at

            FROM attendance_audit

            ORDER BY
                changed_at DESC,
                id DESC
            """
        ).fetchall()

        print(
            "AUDIT RECORDS:",
            len(audit)
        )

    except Exception as e:

        print(
            "AUDIT HISTORY ERROR:",
            str(e)
        )

        audit = []

        flash(
            "Could not load audit history: "
            + str(e),
            "danger"
        )

    finally:

        conn.close()


    return render_template(
        "attendance_history.html",
        audit=audit
    )


# =========================================================
# REPORTS
# =========================================================
# =========================================================
# ATTENDANCE REPORTS
# =========================================================

@app.route("/reports", methods=["GET"])
def reports():

    if not login_required():
        return redirect("/login")

    # -----------------------------------------------------
    # GET FILTER VALUES
    # -----------------------------------------------------

    search = request.args.get(
        "search",
        ""
    ).strip()

    from_date = request.args.get(
        "from_date",
        ""
    ).strip()

    to_date = request.args.get(
        "to_date",
        ""
    ).strip()

    conn = get_connection()

    try:

        # -------------------------------------------------
        # MAIN REPORT QUERY
        # -------------------------------------------------

        query = """
            SELECT

                attendance.id AS id,

                attendance.register_no AS register_no,

                COALESCE(
                    students.name,
                    'Unknown Student'
                ) AS name,

                COALESCE(
                    students.college_id,
                    '-'
                ) AS college_id,

                COALESCE(
                    students.department,
                    '-'
                ) AS department,

                COALESCE(
                    students.year,
                    '-'
                ) AS year,

                attendance.attendance_date
                    AS attendance_date,

                attendance.attendance_time
                    AS attendance_time,

                attendance.session_id
                    AS session_id,

                attendance.break_no
                    AS break_no,

                COALESCE(
                    attendance.ai_status,
                    'Not Recognized'
                ) AS ai_status,

                attendance.ai_confidence
                    AS ai_confidence,

                COALESCE(
                    attendance.human_status,
                    ''
                ) AS human_status,

                COALESCE(
                    attendance.final_status,
                    'Present'
                ) AS final_status,

                COALESCE(
                    attendance.review_status,
                    'Auto Approved'
                ) AS review_status,

                attendance.reviewed_by
                    AS reviewed_by,

                attendance.reviewed_at
                    AS reviewed_at,

                attendance.correction_reason
                    AS correction_reason

            FROM attendance

            LEFT JOIN students

            ON attendance.register_no =
               students.register_no

            WHERE 1 = 1
        """

        parameters = []

        # -------------------------------------------------
        # REGISTER NUMBER FILTER
        # -------------------------------------------------

        if search:

            query += """
                AND attendance.register_no LIKE ?
            """

            parameters.append(
                "%" + search + "%"
            )

        # -------------------------------------------------
        # FROM DATE FILTER
        # -------------------------------------------------

        if from_date:

            query += """
                AND attendance.attendance_date >= ?
            """

            parameters.append(
                from_date
            )

        # -------------------------------------------------
        # TO DATE FILTER
        # -------------------------------------------------

        if to_date:

            query += """
                AND attendance.attendance_date <= ?
            """

            parameters.append(
                to_date
            )

        # -------------------------------------------------
        # ORDER
        # -------------------------------------------------

        query += """
            ORDER BY

                attendance.attendance_date DESC,

                attendance.attendance_time DESC,

                attendance.id DESC
        """

        # -------------------------------------------------
        # EXECUTE QUERY
        # -------------------------------------------------

        attendance = conn.execute(
            query,
            parameters
        ).fetchall()

        # -------------------------------------------------
        # TOTAL RECORDS
        # -------------------------------------------------

        total_records = len(
            attendance
        )

        # -------------------------------------------------
        # PRESENT COUNT
        # -------------------------------------------------

        present_count = conn.execute(
            """
            SELECT COUNT(*)

            FROM attendance

            WHERE COALESCE(
                final_status,
                'Present'
            ) = 'Present'
            """
        ).fetchone()[0]

        # -------------------------------------------------
        # ABSENT COUNT
        # -------------------------------------------------

        absent_count = conn.execute(
            """
            SELECT COUNT(*)

            FROM attendance

            WHERE final_status = 'Absent'
            """
        ).fetchone()[0]

        # -------------------------------------------------
        # CLEARED COUNT
        # -------------------------------------------------

        cleared_count = conn.execute(
            """
            SELECT COUNT(*)

            FROM attendance

            WHERE final_status = 'Cleared'
            """
        ).fetchone()[0]

    except Exception as e:

        print(
            "========================================"
        )

        print(
            "REPORT DATABASE ERROR"
        )

        print(
            type(e).__name__,
            ":",
            str(e)
        )

        print(
            "DATABASE:",
            DATABASE
        )

        print(
            "========================================"
        )

        conn.close()

        flash(
            "Unable to load attendance reports.",
            "danger"
        )

        return render_template(
            "reports.html",
            attendance=[],
            total_records=0,
            present_count=0,
            absent_count=0,
            cleared_count=0,
            search=search,
            from_date=from_date,
            to_date=to_date
        )

    finally:

        try:
            conn.close()
        except:
            pass

    # -----------------------------------------------------
    # SEND DATA TO HTML
    # -----------------------------------------------------

    return render_template(
        "reports.html",

        attendance=attendance,

        total_records=total_records,

        present_count=present_count,

        absent_count=absent_count,

        cleared_count=cleared_count,

        search=search,

        from_date=from_date,

        to_date=to_date
    )

    if not login_required():

        return redirect("/login")

    # =====================================================
    # GET FILTER VALUES
    # =====================================================

    search = request.args.get(
        "search",
        ""
    ).strip()

    from_date = request.args.get(
        "from_date",
        ""
    ).strip()

    to_date = request.args.get(
        "to_date",
        ""
    ).strip()

    conn = get_connection()

    query = """
        SELECT

            attendance.id,

            attendance.register_no,

            students.name,

            students.college_id,

            students.department,

            students.year,

            attendance.attendance_date,

            attendance.attendance_time,

            attendance.break_no,

            attendance.final_status

        FROM attendance

        LEFT JOIN students

        ON attendance.register_no =
           students.register_no

        WHERE 1=1
    """

    parameters = []

    # =====================================================
    # REGISTER NUMBER SEARCH
    # =====================================================

    if search != "":

        query += """
            AND attendance.register_no LIKE ?
        """

        parameters.append(
            "%" + search + "%"
        )

    # =====================================================
    # FROM DATE
    # =====================================================

    if from_date != "":

        query += """
            AND attendance.attendance_date >= ?
        """

        parameters.append(
            from_date
        )

    # =====================================================
    # TO DATE
    # =====================================================

    if to_date != "":

        query += """
            AND attendance.attendance_date <= ?
        """

        parameters.append(
            to_date
        )

    # =====================================================
    # ORDER
    #
    # Oldest date first
    # Register number next
    # Period next
    # Time last
    # =====================================================

    query += """
        ORDER BY

            attendance.attendance_date ASC,

            attendance.register_no ASC,

            CASE
                WHEN attendance.break_no IS NULL
                THEN 999
                ELSE attendance.break_no
            END ASC,

            attendance.attendance_time ASC
    """

    attendance = conn.execute(
        query,
        parameters
    ).fetchall()

    conn.close()

    return render_template(
        "reports.html",

        attendance=attendance,

        from_date=from_date,

        to_date=to_date,

        selected_date="",

        search=search
    )


# =========================================================
# REGISTER STUDENT
# =========================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    if not login_required():

        return redirect("/login")

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        register_no = request.form.get(
            "register_no",
            ""
        ).strip()

        college_id = request.form.get(
            "college_id",
            ""
        ).strip()

        department = request.form.get(
            "department",
            ""
        ).strip()

        year = request.form.get(
            "year",
            ""
        ).strip()

        if not name or not register_no:

            flash(
                "Name and Register Number are required.",
                "danger"
            )

            return redirect(
                "/register"
            )

        conn = get_connection()

        try:

            conn.execute(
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
                    ""
                )
            )

            conn.commit()

        except sqlite3.IntegrityError:

            conn.close()

            flash(
                "Register Number already exists.",
                "danger"
            )

            return redirect(
                "/register"
            )

        conn.close()

        return redirect(
            "/students"
        )

    return render_template(
        "register.html"
    )


# =========================================================
# STUDENTS
# =========================================================

@app.route("/students")
def students():

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    students = conn.execute(
        """
        SELECT *

        FROM students

        ORDER BY id DESC
        """
    ).fetchall()

    conn.close()

    student_list = []

    for student in students:

        register_no = str(
            student["register_no"]
        )

        photo_folder = os.path.join(
            BASE_DIR,
            "face",
            "student_faces",
            register_no
        )

        face_captured = False

        if os.path.exists(
            photo_folder
        ):

            image_files = [

                file

                for file in os.listdir(
                    photo_folder
                )

                if file.lower().endswith(
                    (
                        ".jpg",
                        ".jpeg",
                        ".png"
                    )
                )
            ]

            if len(image_files) > 0:

                face_captured = True

        student_list.append(
            {
                "id":
                    student["id"],

                "name":
                    student["name"],

                "register_no":
                    student["register_no"],

                "college_id":
                    student["college_id"],

                "department":
                    student["department"],

                "year":
                    student["year"],

                "face_captured":
                    face_captured
            }
        )

    return render_template(
        "students.html",
        students=student_list
    )


# =========================================================
# EDIT STUDENT
# =========================================================

@app.route(
    "/edit_student/<int:student_id>",
    methods=["GET", "POST"]
)
def edit_student(
    student_id
):

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    student = conn.execute(
        """
        SELECT *

        FROM students

        WHERE id = ?
        """,

        (student_id,)
    ).fetchone()

    if student is None:

        conn.close()

        return "Student not found"

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        register_no = request.form.get(
            "register_no",
            ""
        ).strip()

        college_id = request.form.get(
            "college_id",
            ""
        ).strip()

        department = request.form.get(
            "department",
            ""
        ).strip()

        year = request.form.get(
            "year",
            ""
        ).strip()

        try:

            conn.execute(
                """
                UPDATE students

                SET

                    name = ?,

                    register_no = ?,

                    college_id = ?,

                    department = ?,

                    year = ?

                WHERE id = ?
                """,

                (
                    name,
                    register_no,
                    college_id,
                    department,
                    year,
                    student_id
                )
            )

            conn.commit()

        except sqlite3.IntegrityError:

            conn.close()

            flash(
                "Register Number already exists.",
                "danger"
            )

            return redirect(
                "/students"
            )

        conn.close()

        return redirect(
            "/students"
        )

    conn.close()

    return render_template(
        "edit_student.html",
        student=student
    )


# =========================================================
# DELETE STUDENT
# =========================================================

@app.route(
    "/delete_student/<int:student_id>",
    methods=["POST"]
)
def delete_student(
    student_id
):

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    student = conn.execute(
        """
        SELECT *

        FROM students

        WHERE id = ?
        """,

        (student_id,)
    ).fetchone()

    if student is None:

        conn.close()

        return "Student not found"

    conn.execute(
        """
        DELETE FROM attendance

        WHERE register_no = ?
        """,

        (
            student["register_no"],
        )
    )

    conn.execute(
        """
        DELETE FROM students

        WHERE id = ?
        """,

        (student_id,)
    )

    conn.commit()

    conn.close()

    return redirect(
        "/students"
    )


# =========================================================
# CAPTURE FACE
# =========================================================

@app.route(
    "/capture_face/<register_no>"
)
def capture_face(
    register_no
):

    if not login_required():

        return redirect("/login")

    script_path = os.path.join(
        BASE_DIR,
        "face",
        "capture_faces.py"
    )

    if not os.path.exists(
        script_path
    ):

        return """
            <h3>Error</h3>

            <p>
            capture_faces.py not found.
            </p>
        """

    try:

        subprocess.Popen(
            [
                sys.executable,
                script_path,
                register_no
            ]
        )

    except Exception as e:

        return f"""
            <h3>Error starting face capture</h3>

            <p>
            {e}
            </p>
        """

    return redirect(
        "/students"
    )


# =========================================================
# TRAIN FACES
# =========================================================

@app.route("/train_faces")
def train_faces():

    if not login_required():

        return redirect("/login")

    script_path = os.path.join(
        BASE_DIR,
        "face",
        "train_faces.py"
    )

    if not os.path.exists(
        script_path
    ):

        return """
            <h3>Error</h3>

            <p>
            train_faces.py not found.
            </p>
        """

    try:

        subprocess.Popen(
            [
                sys.executable,
                script_path
            ]
        )

    except Exception as e:

        return f"""
            <h3>Error starting training</h3>

            <p>
            {e}
            </p>
        """

    return redirect(
        "/dashboard"
    )


# =========================================================
# START ATTENDANCE
# =========================================================

@app.route("/start_attendance")
def start_attendance():

    if not login_required():

        return redirect("/login")

    break_no = request.args.get(
        "break_no",
        "1"
    )

    if "period" in request.args:

        break_no = request.args.get(
            "period",
            "1"
        )

    try:

        break_no = int(
            break_no
        )

    except ValueError:

        break_no = 1

    if break_no < 1 or break_no > 4:

        break_no = 1

    script_path = os.path.join(
        BASE_DIR,
        "face",
        "recognize_faces.py"
    )

    if not os.path.exists(
        script_path
    ):

        return """
            <h3>Error</h3>

            <p>
            recognize_faces.py was not found.
            </p>
        """

    try:

        subprocess.Popen(
            [
                sys.executable,
                script_path,
                str(break_no)
            ]
        )

    except Exception as e:

        return f"""
            <h3>Error starting attendance</h3>

            <p>
            {e}
            </p>
        """

    return redirect(
        "/attendance"
    )


# =========================================================
# EXPORT EXCEL
# =========================================================

@app.route("/export_excel")
def export_excel():

    if not login_required():

        return redirect("/login")

    # =====================================================
    # GET FILTER VALUES FROM REPORTS PAGE
    # =====================================================

    search = request.args.get(
        "search",
        ""
    ).strip()

    from_date = request.args.get(
        "from_date",
        ""
    ).strip()

    to_date = request.args.get(
        "to_date",
        ""
    ).strip()

    conn = get_connection()

    query = """
        SELECT

            attendance.id,

            attendance.register_no,

            students.name,

            students.college_id,

            students.department,

            students.year,

            attendance.attendance_date,

            attendance.attendance_time,

            attendance.break_no,

            attendance.final_status

        FROM attendance

        LEFT JOIN students

        ON attendance.register_no =
           students.register_no

        WHERE 1=1
    """

    parameters = []

    # =====================================================
    # REGISTER SEARCH
    # =====================================================

    if search != "":

        query += """
            AND attendance.register_no LIKE ?
        """

        parameters.append(
            "%" + search + "%"
        )

    # =====================================================
    # FROM DATE
    # =====================================================

    if from_date != "":

        query += """
            AND attendance.attendance_date >= ?
        """

        parameters.append(
            from_date
        )

    # =====================================================
    # TO DATE
    # =====================================================

    if to_date != "":

        query += """
            AND attendance.attendance_date <= ?
        """

        parameters.append(
            to_date
        )

    # =====================================================
    # EXCEL ORDER
    #
    # DATE
    # REGISTER NUMBER
    # PERIOD
    # TIME
    # =====================================================

    query += """
        ORDER BY

            attendance.attendance_date ASC,

            attendance.register_no ASC,

            CASE
                WHEN attendance.break_no IS NULL
                THEN 999
                ELSE attendance.break_no
            END ASC,

            attendance.attendance_time ASC
    """

    attendance = conn.execute(
        query,
        parameters
    ).fetchall()

    conn.close()

    # =====================================================
    # CREATE EXCEL
    # =====================================================

    workbook = Workbook()

    worksheet = workbook.active

    worksheet.title = "Attendance"

    # =====================================================
    # TITLE
    # =====================================================

    worksheet.append(
        [
            "ID",
            "Student Name",
            "Register Number",
            "College ID",
            "Department",
            "Year",
            "Date",
            "Time",
            "Period",
            "Status"
        ]
    )

    # =====================================================
    # ADD DATA
    # =====================================================

    for row in attendance:

        worksheet.append(
            [

                row["id"],

                row["name"]
                or "Unknown Student",

                row["register_no"],

                row["college_id"]
                or "-",

                row["department"]
                or "-",

                row["year"]
                or "-",

                row["attendance_date"],

                row["attendance_time"],

                (
                    BREAK_NAMES.get(
                        row["break_no"],
                        "-"
                    )
                    if row["break_no"]
                    else "-"
                ),

                row["final_status"]
                or "Present"
            ]
        )

    # =====================================================
    # COLUMN WIDTH
    # =====================================================

    worksheet.column_dimensions[
        "A"
    ].width = 10

    worksheet.column_dimensions[
        "B"
    ].width = 25

    worksheet.column_dimensions[
        "C"
    ].width = 20

    worksheet.column_dimensions[
        "D"
    ].width = 18

    worksheet.column_dimensions[
        "E"
    ].width = 18

    worksheet.column_dimensions[
        "F"
    ].width = 12

    worksheet.column_dimensions[
        "G"
    ].width = 15

    worksheet.column_dimensions[
        "H"
    ].width = 15

    worksheet.column_dimensions[
        "I"
    ].width = 15

    worksheet.column_dimensions[
        "J"
    ].width = 15

    # =====================================================
    # FREEZE HEADER
    # =====================================================

    worksheet.freeze_panes = "A2"

    # =====================================================
    # SAVE FILE
    # =====================================================

    filename = os.path.join(
        BASE_DIR,
        "attendance_report.xlsx"
    )

    workbook.save(
        filename
    )

    # =====================================================
    # DOWNLOAD NAME
    # =====================================================

    if from_date and to_date:

        download_name = (
            "attendance_"
            + from_date
            + "_to_"
            + to_date
            + ".xlsx"
        )

    elif from_date:

        download_name = (
            "attendance_from_"
            + from_date
            + ".xlsx"
        )

    elif to_date:

        download_name = (
            "attendance_until_"
            + to_date
            + ".xlsx"
        )

    else:

        download_name = (
            "attendance_report.xlsx"
        )

    return send_file(
        filename,

        as_attachment=True,

        download_name=download_name
    )

# =========================================================
# WEB CAMERA FACE RECOGNITION API
# =========================================================

@app.route("/api/recognize", methods=["POST"])
def api_recognize():

    try:

        # -------------------------------------------------
        # CHECK FRAME
        # -------------------------------------------------

        if "frame" not in request.files:

            return jsonify({
                "success": False,
                "status": "error",
                "message": "No camera frame received."
            }), 400

        file = request.files["frame"]

        if file.filename == "":

            return jsonify({
                "success": False,
                "status": "error",
                "message": "Empty camera frame."
            }), 400

        # -------------------------------------------------
        # READ IMAGE
        # -------------------------------------------------

        image_bytes = file.read()

        if not image_bytes:

            return jsonify({
                "success": False,
                "status": "error",
                "message": "Empty image data."
            }), 400

        # -------------------------------------------------
        # CONVERT TO NUMPY
        # -------------------------------------------------

        image_array = np.frombuffer(
            image_bytes,
            dtype=np.uint8
        )

        # -------------------------------------------------
        # DECODE JPEG
        # -------------------------------------------------

        frame = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR
        )

        if frame is None:

            return jsonify({
                "success": False,
                "status": "error",
                "message": "Could not decode camera image."
            }), 400

        print()
        print("------------------------------------------")
        print("WEB CAMERA FRAME")
        print("Original size:", frame.shape)

        # -------------------------------------------------
        # SAME PROCESSING AS LOCAL CAMERA
        # -------------------------------------------------

        # Flip horizontally
        frame = cv2.flip(
            frame,
            1
        )

        # Resize to standard camera size
        frame = cv2.resize(
            frame,
            (640, 480)
        )

        print(
            "Processed size:",
            frame.shape
        )

        # -------------------------------------------------
        # RUN SAME FACE RECOGNITION
        # -------------------------------------------------

        result = recognize_frame(
            frame
        )

        # -------------------------------------------------
        # PRINT RESULT
        # -------------------------------------------------

        print(
            "Web recognition result:",
            result
        )

        print("------------------------------------------")
        print()

        # -------------------------------------------------
        # RETURN JSON
        # -------------------------------------------------

        return jsonify(result)

    except Exception as e:

        print()
        print("==========================================")
        print("WEB CAMERA RECOGNITION ERROR")
        print("==========================================")
        print(
            type(e).__name__,
            ":",
            str(e)
        )
        print("==========================================")
        print()

        return jsonify({
            "success": False,
            "status": "error",
            "message": str(e)
        }), 500

# =========================================================
# DATABASE DEBUG
# =========================================================

@app.route("/debug/database")
def debug_database():

    if not login_required():

        return redirect("/login")

    conn = get_connection()

    try:

        # Total attendance records

        total = conn.execute(
            """
            SELECT COUNT(*)
            FROM attendance
            """
        ).fetchone()[0]


        # Last 10 records

        rows = conn.execute(
            """
            SELECT

                id,
                register_no,
                attendance_date,
                attendance_time,
                break_no,
                final_status

            FROM attendance

            ORDER BY id DESC

            LIMIT 10
            """
        ).fetchall()


        result = []

        for row in rows:

            result.append({
                "id": row["id"],
                "register_no": row["register_no"],
                "date": row["attendance_date"],
                "time": row["attendance_time"],
                "period": row["break_no"],
                "status": row["final_status"]
            })


        return jsonify({

            "database_path": DATABASE,

            "database_exists":
                os.path.exists(DATABASE),

            "total_attendance_records":
                total,

            "latest_records":
                result

        })

    except Exception as e:

        return jsonify({

            "error":
                str(e),

            "database_path":
                DATABASE

        }), 500

    finally:

        conn.close()

# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)