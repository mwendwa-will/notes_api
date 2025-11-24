from celery import Celery
import os
from .database import SessionLocal
from .models import Note, User
from weasyprint import HTML
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery(
    "worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND
)

@celery_app.task
def export_notes_to_pdf(user_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        notes = db.query(Note).filter(Note.user_id == user_id, Note.is_deleted == False).all()
        
        html_content = f"<h1>Notes for {user.email}</h1>"
        for note in notes:
            html_content += f"<h2>{note.title}</h2><p>{note.content}</p><hr>"
        
        pdf_filename = f"notes_{user_id}.pdf"
        pdf_path = f"/app/generated_pdfs/{pdf_filename}"
        
        HTML(string=html_content).write_pdf(pdf_path)
        
        return {"status": "completed", "file_path": pdf_path}
    finally:
        db.close()
