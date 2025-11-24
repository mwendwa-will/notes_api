from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import TSVECTOR
from .database import Base
import datetime

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    
    notes = relationship("Note", back_populates="owner")

class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(100), index=True)
    content = Column(Text)
    tags = Column(String) # Storing as JSON string or comma-separated
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    is_deleted = Column(Boolean, default=False)
    is_pinned = Column(Boolean, default=False)
    is_public = Column(Boolean, default=False)
    user_id = Column(Integer, ForeignKey("users.id"))

    # For Full Text Search (simplified, ideally we use a TSVector column and triggers)
    # But for SQLAlchemy + Postgres, we can define the index.
    # We will handle TSVector updates in the application or migration for simplicity in this assessment.
    
    owner = relationship("User", back_populates="notes")
    versions = relationship("NoteVersion", back_populates="note")

class NoteVersion(Base):
    __tablename__ = "note_versions"

    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(Integer, ForeignKey("notes.id"))
    title = Column(String(100))
    content = Column(Text)
    tags = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    note = relationship("Note", back_populates="versions")
