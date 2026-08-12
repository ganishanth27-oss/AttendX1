import cv2
import os
import sys
import time


def capture_faces(register_no):

    folder = os.path.join(
        "face",
        "student_faces",
        register_no
    )

    os.makedirs(folder, exist_ok=True)

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Camera not opened")
        return

    # Haar Cascade
    cascade_path = os.path.join(
        "face",
        "haarcascade",
        "haarcascade_frontalface_default.xml"
    )

    face_detector = cv2.CascadeClassifier(cascade_path)

    if face_detector.empty():
        print("ERROR: Haar Cascade not loaded")
        return

    directions = [
        "FRONT",
        "LEFT",
        "RIGHT",
        "UP",
        "DOWN"
    ]

    photos_per_direction = 6
    photo_number = 0

    for direction in directions:

        captured = 0

        print()
        print("==============================")
        print("LOOK:", direction)
        print("Press SPACE once")
        print("==============================")

        while captured < photos_per_direction:

            ret, frame = camera.read()

            if not ret:
                print("Camera error")
                break

            gray = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2GRAY
            )

            faces = face_detector.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=6,
                minSize=(100, 100)
            )

            # Draw face
            for (x, y, w, h) in faces:

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    (0, 255, 0),
                    2
                )

            # Direction
            cv2.putText(
                frame,
                "LOOK: " + direction,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2
            )

            # Status
            cv2.putText(
                frame,
                "Press SPACE once = 6 photos",
                (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2
            )

            cv2.putText(
                frame,
                "Press Q = Exit",
                (20, 115),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2
            )

            cv2.imshow(
                "Face Capture",
                frame
            )

            key = cv2.waitKey(1) & 0xFF

            # ==================================
            # SPACE
            # ==================================

            if key == 32:

                if len(faces) != 1:

                    print(
                        "Please keep exactly ONE face "
                        "in front of camera."
                    )

                    continue

                # Get face
                x, y, w, h = faces[0]

                face_image = gray[
                    y:y + h,
                    x:x + w
                ]

                print()
                print(
                    "Capturing 6 photos..."
                )

                # ==================================
                # AUTOMATICALLY TAKE 6 PHOTOS
                # ==================================

                for i in range(6):

                    photo_number += 1

                    filename = os.path.join(
                        folder,
                        f"{photo_number}.jpg"
                    )

                    cv2.imwrite(
                        filename,
                        face_image
                    )

                    captured += 1

                    print(
                        f"{direction}: "
                        f"{captured}/6 saved"
                    )

                    # Small delay
                    time.sleep(0.4)

                print()
                print(
                    direction,
                    "completed!"
                )

            # ==================================
            # Q
            # ==================================

            elif key == ord("q"):

                camera.release()
                cv2.destroyAllWindows()
                return

        print(
            "Next posture:",
            direction
        )

    camera.release()
    cv2.destroyAllWindows()

    print()
    print("==============================")
    print("FACE CAPTURE COMPLETED")
    print("==============================")
    print(
        "Total photos:",
        photo_number
    )
    print("==============================")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    if len(sys.argv) < 2:

        print(
            "Usage:"
        )

        print(
            "python face\\capture_faces.py REGISTER_NO"
        )

        sys.exit()

    register_no = sys.argv[1]

    capture_faces(register_no)