import json
import os
from datetime import datetime


class FirebaseService:
    def __init__(self):
        self.enabled = os.getenv("FIREBASE_ENABLED", "false").lower() == "true"
        self.db = None
        self.bucket = None
        self.error = None

        if not self.enabled:
            return

        try:
            import firebase_admin
            from firebase_admin import credentials, firestore, storage

            if firebase_admin._apps:
                self.db = firestore.client()
                return

            project_id = os.getenv("FIREBASE_PROJECT_ID")
            storage_bucket = os.getenv("FIREBASE_STORAGE_BUCKET")
            service_account_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")
            service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")

            if service_account_json:
                credential_data = json.loads(service_account_json)
                cred = credentials.Certificate(credential_data)
            elif service_account_path:
                cred = credentials.Certificate(service_account_path)
            else:
                raise RuntimeError("Set FIREBASE_SERVICE_ACCOUNT_PATH or FIREBASE_SERVICE_ACCOUNT_JSON.")

            options = {}
            if project_id:
                options["projectId"] = project_id
            if storage_bucket:
                options["storageBucket"] = storage_bucket

            firebase_admin.initialize_app(cred, options)
            self.db = firestore.client()

            if storage_bucket:
                self.bucket = storage.bucket()

        except Exception as exc:
            self.enabled = False
            self.error = str(exc)

    def is_ready(self):
        return self.enabled and self.db is not None

    def sync_student(self, student):
        if not self.is_ready():
            return False

        doc_id = str(student["register_no"])
        self.db.collection("students").document(doc_id).set(
            {
                "name": student["name"],
                "register_no": student["register_no"],
                "college_id": student["college_id"],
                "department": student["department"],
                "year": student["year"],
                "face_registered": bool(student["photo_folder"]),
                "photo_folder": student["photo_folder"],
                "updated_at": datetime.utcnow(),
            },
            merge=True,
        )
        return True

    def sync_attendance(self, attendance):
        if not self.is_ready():
            return False

        doc_id = str(attendance["id"])
        self.db.collection("attendance").document(doc_id).set(dict(attendance), merge=True)
        return True

    def sync_audit(self, audit):
        if not self.is_ready():
            return False

        self.db.collection("attendance_audit").add(dict(audit))
        return True


firebase_service = FirebaseService()
