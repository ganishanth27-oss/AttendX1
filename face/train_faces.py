import cv2
import sqlite3
import os
import numpy as np


# =====================================================
# PROJECT PATH
# =====================================================

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)


# =====================================================
# DATABASE
# =====================================================

DATABASE = os.path.join(
    BASE_DIR,
    "database.db"
)


# =====================================================
# FACE FOLDER
# =====================================================

FACES_FOLDER = os.path.join(
    BASE_DIR,
    "face",
    "student_faces"
)


# =====================================================
# TRAINER FOLDER
# =====================================================

TRAINER_FOLDER = os.path.join(
    BASE_DIR,
    "face",
    "trainer"
)

os.makedirs(
    TRAINER_FOLDER,
    exist_ok=True
)


# =====================================================
# TRAINER FILE
# =====================================================

TRAINER_FILE = os.path.join(
    TRAINER_FOLDER,
    "trainer.yml"
)


# =====================================================
# MAPPING FILE
# =====================================================

MAPPING_FILE = os.path.join(
    TRAINER_FOLDER,
    "student_mapping.txt"
)


# =====================================================
# HAAR CASCADE
# =====================================================

CASCADE_FILE = os.path.join(
    BASE_DIR,
    "face",
    "haarcascade",
    "haarcascade_frontalface_default.xml"
)


# =====================================================
# CHECK CASCADE
# =====================================================

print()
print("Checking Haar Cascade...")
print(CASCADE_FILE)
print()

if not os.path.exists(CASCADE_FILE):

    print("ERROR: Haar Cascade file not found.")
    print()
    print("Put the XML file here:")
    print(CASCADE_FILE)
    print()

    exit()


detector = cv2.CascadeClassifier(
    CASCADE_FILE
)


if detector.empty():

    print("ERROR: Haar Cascade could not be loaded.")
    print()

    exit()


print("Haar Cascade loaded successfully.")
print()


# =====================================================
# DATABASE
# =====================================================

conn = sqlite3.connect(
    DATABASE
)

conn.row_factory = sqlite3.Row


# =====================================================
# GET STUDENTS
# =====================================================

students = conn.execute(
    """
    SELECT
        register_no,
        name
    FROM students
    ORDER BY register_no
    """
).fetchall()


conn.close()


# =====================================================
# CHECK STUDENTS
# =====================================================

if len(students) == 0:

    print("ERROR: NO STUDENTS FOUND")
    exit()


# =====================================================
# STORAGE
# =====================================================

face_samples = []
face_ids = []

student_mapping = {}


# =====================================================
# MODEL ID
# =====================================================

model_id = 1


# =====================================================
# LOAD EACH STUDENT
# =====================================================

for student in students:

    register_no = str(
        student["register_no"]
    )

    name = str(
        student["name"]
    )

    student_folder = os.path.join(
        FACES_FOLDER,
        register_no
    )

    # -------------------------------------------------
    # CHECK FOLDER
    # -------------------------------------------------

    if not os.path.exists(student_folder):

        print(
            "Folder not found:",
            register_no
        )

        continue

    print()
    print("====================================")
    print("Training student:", register_no)
    print("Name:", name)
    print("Model ID:", model_id)
    print("====================================")

    # -------------------------------------------------
    # GET IMAGE FILES
    # -------------------------------------------------

    files = os.listdir(
        student_folder
    )

    photo_count = 0

    for filename in files:

        if not filename.lower().endswith(
            (
                ".jpg",
                ".jpeg",
                ".png"
            )
        ):

            continue

        image_path = os.path.join(
            student_folder,
            filename
        )

        image = cv2.imread(
            image_path,
            cv2.IMREAD_GRAYSCALE
        )

        if image is None:

            print(
                "Could not read:",
                filename
            )

            continue

        # -------------------------------------------------
        # FACE DETECTION
        # -------------------------------------------------

        faces = detector.detectMultiScale(
            image,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(80, 80)
        )

        # -------------------------------------------------
        # ADD FACE
        # -------------------------------------------------

        if len(faces) == 0:

            print(
                "No face detected:",
                filename
            )

            continue

        # Only use first face
        x, y, w, h = faces[0]

        face_image = image[
            y:y + h,
            x:x + w
        ]

        face_samples.append(
            face_image
        )

        face_ids.append(
            model_id
        )

        photo_count += 1

    # -------------------------------------------------
    # ONLY ADD MAPPING IF DATA EXISTS
    # -------------------------------------------------

    if photo_count > 0:

        student_mapping[
            model_id
        ] = register_no

    print(
        "Face samples added:",
        photo_count
    )

    model_id += 1


# =====================================================
# CHECK DATA
# =====================================================

if len(face_samples) == 0:

    print()
    print("====================================")
    print("ERROR: NO FACE SAMPLES FOUND")
    print("====================================")
    print()

    exit()


# =====================================================
# CHECK OPENCV FACE MODULE
# =====================================================

if not hasattr(cv2, "face"):

    print()
    print("====================================")
    print("ERROR: OpenCV face module not found")
    print("====================================")
    print()
    print("Install opencv-contrib-python.")
    print()

    exit()


# =====================================================
# TRAIN
# =====================================================

print()
print("====================================")
print("TRAINING STARTED")
print("====================================")
print()


recognizer = cv2.face.LBPHFaceRecognizer_create()


recognizer.train(
    face_samples,
    np.array(face_ids)
)


# =====================================================
# SAVE TRAINER
# =====================================================

recognizer.write(
    TRAINER_FILE
)


# =====================================================
# SAVE MAPPING
# =====================================================

with open(
    MAPPING_FILE,
    "w",
    encoding="utf-8"
) as file:

    for current_id in sorted(
        student_mapping
    ):

        register_no = student_mapping[
            current_id
        ]

        file.write(
            str(current_id)
            + " -> "
            + str(register_no)
            + "\n"
        )


# =====================================================
# RESULT
# =====================================================

print()
print("====================================")
print("TRAINING COMPLETED")
print("====================================")
print()

print(
    "Total face samples:",
    len(face_samples)
)

print(
    "Students trained:",
    len(student_mapping)
)

print()
print("Student mapping:")
print()

for current_id in sorted(
    student_mapping
):

    print(
        current_id,
        "->",
        student_mapping[current_id]
    )

print()
print("Model saved:")
print(TRAINER_FILE)

print()
print("Mapping saved:")
print(MAPPING_FILE)

print()
print("====================================")
print("READY FOR FACE RECOGNITION")
print("====================================")