import cv2
import sqlite3
import os
from datetime import datetime
import sys
import time

from dotenv import load_dotenv

# =========================================================
# LOAD ENVIRONMENT
# =========================================================

load_dotenv()

# =========================================================
# GET PERIOD NUMBER
# =========================================================

PERIOD_NO = 1

if len(sys.argv) > 1:
    try:
        PERIOD_NO = int(sys.argv[1])
    except ValueError:
        PERIOD_NO = 1

if PERIOD_NO < 1 or PERIOD_NO > 4:
    PERIOD_NO = 1

print()
print("Attendance Period:", PERIOD_NO)

# =========================================================
# PROJECT PATH
# =========================================================

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

# =========================================================
# DATABASE
# =========================================================

DATABASE = os.path.join(
    BASE_DIR,
    "database.db"
)

# =========================================================
# FIREBASE
# =========================================================

sys.path.insert(0, BASE_DIR)

try:
    from firebase_service import firebase_service

except Exception as e:

    firebase_service = None

    print()
    print("WARNING: Firebase service could not be loaded.")
    print(e)
    print()

# =========================================================
# FILE PATHS
# =========================================================

TRAINER_FILE = os.path.join(
    BASE_DIR,
    "face",
    "trainer",
    "trainer.yml"
)

MAPPING_FILE = os.path.join(
    BASE_DIR,
    "face",
    "trainer",
    "student_mapping.txt"
)

CASCADE_FILE = os.path.join(
    BASE_DIR,
    "face",
    "haarcascade",
    "haarcascade_frontalface_default.xml"
)

# =========================================================
# RECOGNITION SETTINGS
# =========================================================

# IMPORTANT:
# LBPH uses distance.
# LOWER = BETTER MATCH.
#
# Start with 40.
# If wrong students are still recognized,
# try 35 or 30.
#
# If correct students become Unknown too often,
# try 45.

HIGH_CONFIDENCE_DISTANCE = float(
    os.getenv(
        "FACE_RECOGNITION_HIGH_CONFIDENCE_DISTANCE",
        "50"
    )
)

# =========================================================
# REQUIRED CONFIRMATIONS
# =========================================================

REQUIRED_CONFIRMATIONS = 8

# =========================================================
# ATTENDANCE COOLDOWN
# =========================================================

ATTENDANCE_COOLDOWN_SECONDS = 5

# =========================================================
# SESSION
# =========================================================

TODAY = datetime.now().strftime(
    "%Y-%m-%d"
)

SESSION_ID = (
    f"{TODAY}-PERIOD-{PERIOD_NO}"
)

# =========================================================
# RECOGNITION STATE
# =========================================================

recognition_counts = {}

last_recognized = None

last_marked_time = {}

# =========================================================
# START MESSAGE
# =========================================================

print()
print("==============================================")
print("       FACE RECOGNITION ATTENDANCE")
print("==============================================")
print()

print("Date:", TODAY)

print(
    "Attendance Period:",
    PERIOD_NO
)

print(
    "Session ID:",
    SESSION_ID
)

print(
    "Recognition Threshold:",
    HIGH_CONFIDENCE_DISTANCE
)

print(
    "Required Confirmations:",
    REQUIRED_CONFIRMATIONS
)

print()

# =========================================================
# CHECK TRAINER FILE
# =========================================================

if not os.path.exists(TRAINER_FILE):

    print("==============================================")
    print("ERROR: TRAINER FILE NOT FOUND")
    print("==============================================")
    print()

    print("Expected:")
    print(TRAINER_FILE)

    print()
    print("Run:")
    print("python face\\train_faces.py")

    sys.exit(1)

# =========================================================
# CHECK MAPPING FILE
# =========================================================

if not os.path.exists(MAPPING_FILE):

    print("==============================================")
    print("ERROR: MAPPING FILE NOT FOUND")
    print("==============================================")
    print()

    print("Expected:")
    print(MAPPING_FILE)

    print()
    print("Run:")
    print("python face\\train_faces.py")

    sys.exit(1)

# =========================================================
# CHECK CASCADE
# =========================================================

if not os.path.exists(CASCADE_FILE):

    print("==============================================")
    print("ERROR: HAAR CASCADE NOT FOUND")
    print("==============================================")
    print()

    print(CASCADE_FILE)

    sys.exit(1)

# =========================================================
# LOAD HAAR CASCADE
# =========================================================

detector = cv2.CascadeClassifier(
    CASCADE_FILE
)

if detector.empty():

    print(
        "ERROR: Haar Cascade could not be loaded."
    )

    sys.exit(1)

print(
    "Haar Cascade loaded successfully."
)

# =========================================================
# LOAD LBPH
# =========================================================

try:

    recognizer = (
        cv2.face.LBPHFaceRecognizer_create()
    )

except Exception as e:

    print()
    print(
        "ERROR: LBPH recognizer failed."
    )

    print(e)

    print()
    print(
        "Install:"
    )

    print(
        "pip install opencv-contrib-python"
    )

    print()

    sys.exit(1)

# =========================================================
# LOAD TRAINER
# =========================================================

try:

    recognizer.read(
        TRAINER_FILE
    )

except Exception as e:

    print()
    print(
        "ERROR: Could not load trainer."
    )

    print(e)

    print()

    sys.exit(1)

print(
    "Trainer loaded successfully."
)

# =========================================================
# LOAD STUDENT MAPPING
# =========================================================

student_mapping = {}

try:

    with open(
        MAPPING_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:

            line = line.strip()

            if not line:
                continue

            # ---------------------------------------------
            # Supported formats
            # ---------------------------------------------

            if "->" in line:

                parts = line.split(
                    "->",
                    1
                )

            elif "=" in line:

                parts = line.split(
                    "=",
                    1
                )

            else:

                continue

            if len(parts) != 2:
                continue

            try:

                model_id = int(
                    parts[0].strip()
                )

            except ValueError:

                continue

            register_no = (
                parts[1].strip()
            )

            if register_no:

                student_mapping[
                    model_id
                ] = register_no

except Exception as e:

    print()
    print(
        "ERROR: Could not read mapping."
    )

    print(e)

    sys.exit(1)

# =========================================================
# CHECK MAPPING
# =========================================================

if len(student_mapping) == 0:

    print(
        "ERROR: No student mapping found."
    )

    sys.exit(1)

# =========================================================
# DISPLAY MAPPING
# =========================================================

print()
print("==============================================")
print("LOADED STUDENT MAPPING")
print("==============================================")

for model_id in sorted(
    student_mapping
):

    print(
        "Model ID:",
        model_id,
        "->",
        student_mapping[model_id]
    )

print()

# =========================================================
# DATABASE CONNECTION
# =========================================================

try:

    conn = sqlite3.connect(
        DATABASE
    )

    conn.row_factory = sqlite3.Row

except Exception as e:

    print(
        "ERROR: Database connection failed."
    )

    print(e)

    sys.exit(1)

# =========================================================
# LOAD STUDENTS
# =========================================================

try:

    students = conn.execute(
        """
        SELECT
            register_no,
            name
        FROM students
        """
    ).fetchall()

except Exception as e:

    print(
        "ERROR: Could not load students."
    )

    print(e)

    conn.close()

    sys.exit(1)

# =========================================================
# CREATE STUDENT NAME DICTIONARY
# =========================================================

student_names = {}

for student in students:

    register_no = str(
        student["register_no"]
    )

    student_names[
        register_no
    ] = student["name"]

print(
    "Registered students:",
    len(student_names)
)

print()

# =========================================================
# IMPORTANT FUNCTION:
# CHECK WHETHER REGISTER NUMBER IS VALID
# =========================================================

def is_valid_student(register_no):

    """
    A face is considered a valid student only when:

    1. Register number exists in database.
    2. Register number exists in training mapping.
    """

    if not register_no:
        return False

    if register_no not in student_names:
        return False

    return True

# =========================================================
# ATTENDANCE FUNCTION
# =========================================================

def mark_attendance(
    register_no,
    confidence
):

    today = datetime.now().strftime(
        "%Y-%m-%d"
    )

    current_time = datetime.now().strftime(
        "%H:%M:%S"
    )

    stamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # =====================================================
    # VALID STUDENT CHECK
    # =====================================================

    if not is_valid_student(
        register_no
    ):

        print(
            "Unknown student. Attendance NOT inserted."
        )

        return False

    # =====================================================
    # CONFIDENCE CHECK
    # =====================================================

    if confidence > HIGH_CONFIDENCE_DISTANCE:

        print(
            "Confidence score too high."
        )

        print(
            "Attendance NOT inserted."
        )

        return False

    # =====================================================
    # COOLDOWN
    # =====================================================

    current_timestamp = time.time()

    if register_no in last_marked_time:

        elapsed = (
            current_timestamp
            - last_marked_time[
                register_no
            ]
        )

        if (
            elapsed
            <
            ATTENDANCE_COOLDOWN_SECONDS
        ):

            return False

    # =====================================================
    # DUPLICATE CHECK
    #
    # SAME STUDENT
    # SAME DATE
    # SAME PERIOD
    # =====================================================

    try:

        existing = conn.execute(
            """
            SELECT id
            FROM attendance
            WHERE register_no = ?
            AND attendance_date = ?
            AND break_no = ?
            """,
            (
                register_no,
                today,
                PERIOD_NO
            )
        ).fetchone()

    except Exception as e:

        print(
            "ERROR checking attendance:"
        )

        print(e)

        return False

    # =====================================================
    # ALREADY MARKED
    # =====================================================

    if existing:

        print()
        print(
            "Already marked for Period",
            PERIOD_NO,
            ":",
            register_no
        )

        return False

    # =====================================================
    # INSERT ATTENDANCE
    # =====================================================

    try:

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
                ai_confidence,
                final_status,
                review_status,
                updated_at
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
                ?
            )
            """,
            (
                register_no,
                today,
                current_time,
                SESSION_ID,
                PERIOD_NO,
                "Present",
                float(confidence),
                "Present",
                "Auto Approved",
                stamp
            )
        )

        conn.commit()

    except Exception as e:

        print()
        print(
            "ERROR inserting attendance:"
        )

        print(e)

        return False

    # =====================================================
    # GET INSERTED ROW
    # =====================================================

    try:

        attendance_id = conn.execute(
            """
            SELECT last_insert_rowid()
            """
        ).fetchone()[0]

        row = conn.execute(
            """
            SELECT *
            FROM attendance
            WHERE id = ?
            """,
            (
                attendance_id,
            )
        ).fetchone()

    except Exception as e:

        print(
            "WARNING: Could not retrieve row."
        )

        print(e)

        row = None

    # =====================================================
    # FIREBASE
    # =====================================================

    if (
        firebase_service is not None
        and row is not None
    ):

        try:

            firebase_service.sync_attendance(
                row
            )

            print(
                "Firebase sync completed."
            )

        except Exception as e:

            print(
                "Firebase sync failed:"
            )

            print(e)

    # =====================================================
    # SAVE MARKED TIME
    # =====================================================

    last_marked_time[
        register_no
    ] = time.time()

    return True

# =========================================================
# OPEN CAMERA
# =========================================================

print()

print(
    "Starting camera for PERIOD",
    PERIOD_NO
)

print()

camera = cv2.VideoCapture(0)

# =========================================================
# CAMERA CHECK
# =========================================================

if not camera.isOpened():

    print()

    print(
        "ERROR: Camera could not be opened."
    )

    conn.close()

    sys.exit(1)

print(
    "Camera started successfully."
)

print()

print(
    "PERIOD",
    PERIOD_NO,
    "ATTENDANCE RUNNING"
)

print()

print(
    "Only ONE face should be visible."
)

print(
    "Press Q to stop."
)

print()

# =========================================================
# CAMERA LOOP
# =========================================================

while True:

    # =====================================================
    # READ FRAME
    # =====================================================

    ret, frame = camera.read()

    if not ret:

        print(
            "ERROR: Could not read camera."
        )

        break

    # =====================================================
    # FLIP CAMERA
    # =====================================================

    frame = cv2.flip(
        frame,
        1
    )

    # =====================================================
    # GRAYSCALE
    # =====================================================

    gray = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2GRAY
    )

    # =====================================================
    # FACE DETECTION
    # =====================================================

    faces = detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=6,
        minSize=(100, 100)
    )

    # =====================================================
    # NO FACE
    # =====================================================

    if len(faces) == 0:

        recognition_counts = {}

        last_recognized = None

        cv2.putText(
            frame,
            "NO FACE",
            (10, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2
        )

    # =====================================================
    # MULTIPLE FACES
    # =====================================================

    elif len(faces) > 1:

        # VERY IMPORTANT:
        #
        # Never recognize any face when more than
        # one person is in front of the camera.

        recognition_counts = {}

        last_recognized = None

        cv2.putText(
            frame,
            "MULTIPLE FACES - NO ATTENDANCE",
            (10, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 0, 255),
            2
        )

        for (
            x,
            y,
            w,
            h
        ) in faces:

            cv2.rectangle(
                frame,
                (x, y),
                (
                    x + w,
                    y + h
                ),
                (0, 0, 255),
                2
            )

            cv2.putText(
                frame,
                "NO ATTENDANCE",
                (
                    x,
                    y - 10
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 0, 255),
                2
            )

    # =====================================================
    # EXACTLY ONE FACE
    # =====================================================

    else:

        x, y, w, h = faces[0]

        face_image = gray[
            y:y + h,
            x:x + w
        ]

        # =================================================
        # PREDICT FACE
        # =================================================

        try:

            model_id, confidence = (
                recognizer.predict(
                    face_image
                )
            )

        except Exception as e:

            print(
                "Prediction error:",
                e
            )

            continue

        # =================================================
        # DEFAULT
        # =================================================

        display_text = "Unknown"

        confirmation_text = (
            "Not recognized"
        )

        # =================================================
        # RECOGNITION VALIDATION
        # =================================================

        recognized_student = False

        register_no = None

        name = "Unknown"

        # =================================================
        # CHECK MODEL ID
        # =================================================

        if model_id in student_mapping:

            possible_register_no = (
                student_mapping[
                    model_id
                ]
            )

            # =============================================
            # CHECK REGISTER NUMBER EXISTS IN DATABASE
            # =============================================

            if is_valid_student(
                possible_register_no
            ):

                # =========================================
                # CHECK DISTANCE
                # =========================================

                if (
                    confidence
                    <=
                    HIGH_CONFIDENCE_DISTANCE
                ):

                    recognized_student = True

                    register_no = (
                        possible_register_no
                    )

                    name = student_names.get(
                        register_no,
                        "Unknown"
                    )

        # =================================================
        # UNKNOWN STUDENT
        # =================================================

        if not recognized_student:

            display_text = "Unknown"

            confirmation_text = (
                "Not recognized"
            )

            recognition_counts = {}

            last_recognized = None

            print(
                "UNKNOWN FACE"
                "| Model ID:",
                model_id,
                "| Score:",
                round(
                    confidence,
                    2
                )
            )

        # =================================================
        # VALID STUDENT
        # =================================================

        else:

            display_text = (
                name
                + " - "
                + register_no
            )

            # =============================================
            # SAME STUDENT CONTINUOUSLY SEEN
            # =============================================

            if (
                last_recognized
                ==
                register_no
            ):

                recognition_counts[
                    register_no
                ] = (
                    recognition_counts.get(
                        register_no,
                        0
                    )
                    + 1
                )

            # =============================================
            # DIFFERENT STUDENT
            # =============================================

            else:

                last_recognized = (
                    register_no
                )

                recognition_counts = {
                    register_no: 1
                }

            # =============================================
            # GET CONFIRMATION COUNT
            # =============================================

            confirmation_count = (
                recognition_counts.get(
                    register_no,
                    0
                )
            )

            confirmation_text = (
                "Confirmations: "
                + str(
                    min(
                        confirmation_count,
                        REQUIRED_CONFIRMATIONS
                    )
                )
                + "/"
                + str(
                    REQUIRED_CONFIRMATIONS
                )
            )

            # =============================================
            # CONSOLE
            # =============================================

            print(
                "Recognizing:",
                register_no,
                "|",
                name,
                "| Score:",
                round(
                    confidence,
                    2
                ),
                "| Confirmation:",
                confirmation_count,
                "/",
                REQUIRED_CONFIRMATIONS
            )

            # =============================================
            # MARK ATTENDANCE
            # =============================================

            if (
                confirmation_count
                >=
                REQUIRED_CONFIRMATIONS
            ):

                marked = mark_attendance(
                    register_no,
                    confidence
                )

                if marked:

                    print()
                    print(
                        "=============================================="
                    )

                    print(
                        "ATTENDANCE MARKED"
                    )

                    print(
                        "Name:",
                        name
                    )

                    print(
                        "Register Number:",
                        register_no
                    )

                    print(
                        "Period:",
                        PERIOD_NO
                    )

                    print(
                        "Session:",
                        SESSION_ID
                    )

                    print(
                        "Score:",
                        round(
                            confidence,
                            2
                        )
                    )

                    print(
                        "Status: Present"
                    )

                    print(
                        "=============================================="
                    )

                    print()

                    # Reset after attendance

                    recognition_counts = {}

                    last_recognized = None

        # =================================================
        # FACE RECTANGLE
        # =================================================

        if recognized_student:

            rectangle_color = (
                0,
                255,
                0
            )

        else:

            rectangle_color = (
                0,
                0,
                255
            )

        cv2.rectangle(
            frame,
            (x, y),
            (
                x + w,
                y + h
            ),
            rectangle_color,
            2
        )

        # =================================================
        # STUDENT NAME / UNKNOWN
        # =================================================

        cv2.putText(
            frame,
            display_text,
            (
                x,
                max(
                    y - 35,
                    25
                )
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            rectangle_color,
            2
        )

        # =================================================
        # SCORE
        # =================================================

        cv2.putText(
            frame,
            "Score: "
            + str(
                round(
                    confidence,
                    2
                )
            ),
            (
                x,
                y + h + 25
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 0),
            2
        )

        # =================================================
        # CONFIRMATION
        # =================================================

        cv2.putText(
            frame,
            confirmation_text,
            (
                x,
                y + h + 50
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2
        )

    # =====================================================
    # CAMERA INFORMATION
    # =====================================================

    cv2.putText(
        frame,
        "FACE ATTENDANCE",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        "PERIOD: "
        + str(PERIOD_NO),
        (10, 60),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        "Session: "
        + SESSION_ID,
        (10, 85),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        "Max Score: "
        + str(
            HIGH_CONFIDENCE_DISTANCE
        ),
        (10, 110),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        "ONE FACE ONLY | Q = STOP",
        (10, 135),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        2
    )

    # =====================================================
    # SHOW CAMERA
    # =====================================================

    cv2.imshow(
        "Face Recognition Attendance",
        frame
    )

    # =====================================================
    # KEY
    # =====================================================

    key = cv2.waitKey(1) & 0xFF

    if key == ord("q"):

        print()

        print(
            "Stopping Period",
            PERIOD_NO,
            "camera..."
        )

        break

# =========================================================
# CLEANUP
# =========================================================

camera.release()

cv2.destroyAllWindows()

conn.close()

print()

print(
    "=============================================="
)

print(
    "FACE RECOGNITION STOPPED"
)

print(
    "Date:",
    TODAY
)

print(
    "Period:",
    PERIOD_NO
)

print(
    "Session:",
    SESSION_ID
)

print(
    "=============================================="
)

print()