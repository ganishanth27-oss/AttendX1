import cv2
import sqlite3
import os
from datetime import datetime
import sys
import time
import numpy as np

from dotenv import load_dotenv

# =========================================================
# LOAD ENVIRONMENT
# =========================================================

load_dotenv()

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
# DEFAULT PERIOD
# =========================================================

PERIOD_NO = 1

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
# GLOBAL OBJECTS
# =========================================================

detector = None

recognizer = None

student_mapping = {}

student_names = {}

initialized = False


# =========================================================
# INITIALIZE FACE RECOGNITION
# =========================================================

def initialize_face_recognition(period_no=1):

    global PERIOD_NO
    global TODAY
    global SESSION_ID
    global detector
    global recognizer
    global student_mapping
    global student_names
    global initialized

    PERIOD_NO = period_no

    if PERIOD_NO < 1 or PERIOD_NO > 4:
        PERIOD_NO = 1

    TODAY = datetime.now().strftime(
        "%Y-%m-%d"
    )

    SESSION_ID = (
        f"{TODAY}-PERIOD-{PERIOD_NO}"
    )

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

    # =====================================================
    # CHECK TRAINER
    # =====================================================

    if not os.path.exists(TRAINER_FILE):

        print("==============================================")
        print("ERROR: TRAINER FILE NOT FOUND")
        print("==============================================")
        print()

        print("Expected:")
        print(TRAINER_FILE)

        print()

        return False

    # =====================================================
    # CHECK MAPPING
    # =====================================================

    if not os.path.exists(MAPPING_FILE):

        print("==============================================")
        print("ERROR: MAPPING FILE NOT FOUND")
        print("==============================================")
        print()

        print("Expected:")
        print(MAPPING_FILE)

        print()

        return False

    # =====================================================
    # CHECK CASCADE
    # =====================================================

    if not os.path.exists(CASCADE_FILE):

        print("==============================================")
        print("ERROR: HAAR CASCADE NOT FOUND")
        print("==============================================")
        print()

        print(CASCADE_FILE)

        return False

    # =====================================================
    # LOAD HAAR CASCADE
    # =====================================================

    detector = cv2.CascadeClassifier(
        CASCADE_FILE
    )

    if detector.empty():

        print(
            "ERROR: Haar Cascade could not be loaded."
        )

        return False

    print(
        "Haar Cascade loaded successfully."
    )

    # =====================================================
    # LOAD LBPH
    # =====================================================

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

        return False

    # =====================================================
    # LOAD TRAINER
    # =====================================================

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

        return False

    print(
        "Trainer loaded successfully."
    )

    # =====================================================
    # LOAD STUDENT MAPPING
    # =====================================================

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

        return False

    # =====================================================
    # CHECK MAPPING
    # =====================================================

    if len(student_mapping) == 0:

        print(
            "ERROR: No student mapping found."
        )

        return False

    # =====================================================
    # DISPLAY MAPPING
    # =====================================================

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

    # =====================================================
    # LOAD STUDENTS FROM DATABASE
    # =====================================================

    try:

        conn = sqlite3.connect(
            DATABASE
        )

        conn.row_factory = sqlite3.Row

        students = conn.execute(
            """
            SELECT
                register_no,
                name
            FROM students
            """
        ).fetchall()

        conn.close()

    except Exception as e:

        print(
            "ERROR: Could not load students."
        )

        print(e)

        return False

    # =====================================================
    # CREATE STUDENT NAME DICTIONARY
    # =====================================================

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

    initialized = True

    return True


# =========================================================
# VALID STUDENT CHECK
# =========================================================

def is_valid_student(register_no):

    if not register_no:
        return False

    if register_no not in student_names:
        return False

    return True


# =========================================================
# MARK ATTENDANCE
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
    # VALID STUDENT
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
    # DATABASE CONNECTION
    # =====================================================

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

        return False

    # =====================================================
    # DUPLICATE CHECK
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

        conn.close()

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

        conn.close()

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

        conn.close()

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
    # SAVE TIME
    # =====================================================

    last_marked_time[
        register_no
    ] = time.time()

    conn.close()

    return True


# =========================================================
# RECOGNIZE ONE FRAME
# =========================================================

def recognize_frame(frame):

    global recognition_counts
    global last_recognized

    # =====================================================
    # INITIALIZATION CHECK
    # =====================================================

    if not initialized:

        success = initialize_face_recognition(
            PERIOD_NO
        )

        if not success:

            return {
                "success": False,
                "status": "error",
                "message": "Face recognition could not be initialized."
            }

    # =====================================================
    # CHECK FRAME
    # =====================================================

    if frame is None:

        return {
            "success": False,
            "status": "error",
            "message": "No camera frame received."
        }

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

        return {
            "success": True,
            "status": "no_face",
            "message": "No face detected.",
            "face_count": 0
        }

    # =====================================================
    # MULTIPLE FACES
    # =====================================================

    if len(faces) > 1:

        recognition_counts = {}

        last_recognized = None

        return {
            "success": True,
            "status": "multiple_faces",
            "message": "Multiple faces detected. Attendance not marked.",
            "face_count": len(faces)
        }

    # =====================================================
    # EXACTLY ONE FACE
    # =====================================================

    x, y, w, h = faces[0]

    face_image = gray[
        y:y + h,
        x:x + w
    ]

    # =====================================================
    # PREDICT
    # =====================================================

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

        return {
            "success": False,
            "status": "error",
            "message": str(e)
        }

    # =====================================================
    # DEFAULT
    # =====================================================

    display_text = "Unknown"

    recognized_student = False

    register_no = None

    name = "Unknown"

    # =====================================================
    # MODEL ID CHECK
    # =====================================================

    if model_id in student_mapping:

        possible_register_no = (
            student_mapping[
                model_id
            ]
        )

        # =================================================
        # DATABASE STUDENT CHECK
        # =================================================

        if is_valid_student(
            possible_register_no
        ):

            # =============================================
            # DISTANCE CHECK
            # =============================================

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

    # =====================================================
    # UNKNOWN
    # =====================================================

    if not recognized_student:

        recognition_counts = {}

        last_recognized = None

        print(
            "UNKNOWN FACE",
            "| Model ID:",
            model_id,
            "| Score:",
            round(
                confidence,
                2
            )
        )

        return {
            "success": True,
            "status": "unknown",
            "message": "Face not recognized.",
            "model_id": int(model_id),
            "confidence": round(
                float(confidence),
                2
            ),
            "face_count": 1
        }

    # =====================================================
    # VALID STUDENT
    # =====================================================

    display_text = (
        name
        + " - "
        + register_no
    )

    # =====================================================
    # SAME STUDENT
    # =====================================================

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

    # =====================================================
    # DIFFERENT STUDENT
    # =====================================================

    else:

        last_recognized = (
            register_no
        )

        recognition_counts = {
            register_no: 1
        }

    # =====================================================
    # CONFIRMATION COUNT
    # =====================================================

    confirmation_count = (
        recognition_counts.get(
            register_no,
            0
        )
    )

    confirmation_count = min(
        confirmation_count,
        REQUIRED_CONFIRMATIONS
    )

    # =====================================================
    # PRINT
    # =====================================================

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

    # =====================================================
    # ATTENDANCE MARKING
    # =====================================================

    marked = False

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

            # Reset confirmation after attendance

            recognition_counts = {}

            last_recognized = None

    # =====================================================
    # RETURN RESULT
    # =====================================================

    return {
        "success": True,
        "status": "recognized",
        "message": "Face recognized.",
        "name": name,
        "register_no": register_no,
        "model_id": int(model_id),
        "confidence": round(
            float(confidence),
            2
        ),
        "confirmation_count": confirmation_count,
        "required_confirmations": REQUIRED_CONFIRMATIONS,
        "attendance_marked": marked,
        "face_count": 1,
        "display_text": display_text
    }


# =========================================================
# LOCAL CAMERA TEST
# =========================================================

def run_local_camera():

    global PERIOD_NO

    print()
    print(
        "Starting LOCAL camera..."
    )

    print(
        "This mode is only for testing on your own computer."
    )

    print()

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():

        print()
        print(
            "ERROR: Camera could not be opened."
        )

        return

    print(
        "Camera started successfully."
    )

    print()

    print(
        "LOCAL FACE RECOGNITION RUNNING"
    )

    print(
        "Only ONE face should be visible."
    )

    print(
        "Press Q to stop."
    )

    print()

    while True:

        ret, frame = camera.read()

        if not ret:

            print(
                "ERROR: Could not read camera."
            )

            break

        # Flip camera

        frame = cv2.flip(
            frame,
            1
        )

        # =================================================
        # RUN RECOGNITION
        # =================================================

        result = recognize_frame(
            frame
        )

        # =================================================
        # DRAW RESULT
        # =================================================

        status = result.get(
            "status",
            "unknown"
        )

        if status == "recognized":

            text = (
                result.get(
                    "name",
                    "Unknown"
                )
                + " | "
                +
                result.get(
                    "register_no",
                    ""
                )
            )

            confidence = result.get(
                "confidence",
                0
            )

            confirmations = result.get(
                "confirmation_count",
                0
            )

            color = (
                0,
                255,
                0
            )

            cv2.putText(
                frame,
                text,
                (10, 150),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                color,
                2
            )

            cv2.putText(
                frame,
                "Score: "
                + str(confidence),
                (10, 180),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2
            )

            cv2.putText(
                frame,
                "Confirmations: "
                + str(confirmations)
                + "/"
                + str(REQUIRED_CONFIRMATIONS),
                (10, 210),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2
            )

            if result.get(
                "attendance_marked",
                False
            ):

                cv2.putText(
                    frame,
                    "ATTENDANCE MARKED",
                    (10, 245),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2
                )

        elif status == "no_face":

            cv2.putText(
                frame,
                "NO FACE",
                (10, 150),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2
            )

        elif status == "multiple_faces":

            cv2.putText(
                frame,
                "MULTIPLE FACES - NO ATTENDANCE",
                (10, 150),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2
            )

        elif status == "unknown":

            cv2.putText(
                frame,
                "UNKNOWN",
                (10, 150),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2
            )

        # =================================================
        # INFORMATION
        # =================================================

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
            "Q = STOP",
            (10, 135),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            2
        )

        # =================================================
        # SHOW
        # =================================================

        cv2.imshow(
            "Face Recognition Attendance",
            frame
        )

        # =================================================
        # KEY
        # =================================================

        key = (
            cv2.waitKey(1)
            & 0xFF
        )

        if key == ord("q"):

            print()
            print(
                "Stopping local camera..."
            )

            break

    # =====================================================
    # CLEANUP
    # =====================================================

    camera.release()

    cv2.destroyAllWindows()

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


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    # Get period from command line

    PERIOD_NO = 1

    if len(sys.argv) > 1:

        try:

            PERIOD_NO = int(
                sys.argv[1]
            )

        except ValueError:

            PERIOD_NO = 1

    if PERIOD_NO < 1 or PERIOD_NO > 4:

        PERIOD_NO = 1

    # Initialize recognition

    success = initialize_face_recognition(
        PERIOD_NO
    )

    if not success:

        print()
        print(
            "Face recognition initialization failed."
        )

        sys.exit(1)

    # Run local camera

    run_local_camera()