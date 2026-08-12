# AI-Assisted Face Recognition Attendance System with Firebase Cloud Integration and Human-in-the-Loop Verification

This version keeps the existing Flask, OpenCV, SQLite, Bootstrap, and Excel reporting flow. Firebase is added as a safe optional cloud sync layer, so the local project still runs even when Firebase is not configured or temporarily unavailable.

## What Changed

1. `firebase_service.py` initializes Firebase Admin SDK from environment variables.
2. `.env.example` shows safe placeholder configuration.
3. `.gitignore` protects `.env`, service-account JSON files, private credentials, caches, and virtual environments.
4. SQLite now stores AI status, recognition distance, human status, final status, review status, sessions, and audit history.
5. Attendance modification routes require an authenticated admin/faculty session.
6. Manual corrections require a reason and create an immutable audit row.
7. Firebase sync is best-effort. If Firestore is unavailable, the local attendance record is preserved and the app continues.

## Firebase Setup

1. Create a Firebase project.
2. Enable Firebase Authentication for admin/faculty accounts.
3. Create a Cloud Firestore database.
4. Generate a Firebase Admin service-account JSON file.
5. Store the JSON outside the project folder.
6. Copy `.env.example` to `.env` and update the placeholders.
7. Install dependencies with `pip install -r requirements.txt`.
8. Run the Flask app.

## Firestore Collections

- `students/{register_no}`
- `attendance/{local_attendance_id}`
- `attendance_audit/{auto_id}`
- `attendance_sessions/{session_id}`
- `departments/{department_id}`
- `users/{uid}`

## HITL Workflow

1. Camera detects a face.
2. OpenCV LBPH returns a model id and distance score.
3. Lower LBPH distance means a better match.
4. If distance is at or below `FACE_RECOGNITION_HIGH_CONFIDENCE_DISTANCE`, final status becomes `Present`.
5. If distance is higher, the record is saved as `Needs Verification`.
6. Admin/faculty confirms present, marks absent, or clears the record.
7. Every human change writes to `attendance_audit`.

## Test Scenarios

1. AI correctly recognizes student: AI `Present`, final `Present`.
2. AI incorrectly recognizes student: faculty marks `Absent`, final `Absent`, audit created.
3. Student present but AI fails: faculty manually marks `Present`, reason saved.
4. Wrong attendance needs removal: faculty clears, final `Cleared`, audit retained.
5. Low confidence: record enters `Needs Verification`, faculty decides final status.
6. Duplicate attendance: one active record per student/date/session is reused.
7. Firebase unavailable: local SQLite remains saved; sync failure does not crash Flask.
8. Unauthorized user: modification routes redirect to login.

## Storage Decision

Face images remain local by default because the OpenCV recognition pipeline reads folders from disk for training and prediction. Firebase Storage can be added later for backup, but moving images directly to Storage would require a download/cache step before training.
