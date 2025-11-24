from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc
from typing import List, Optional
from .. import models, schemas, dependencies, tasks
from ..database import get_db
from ..utils.rate_limiter import rate_limiter, r
import json

router = APIRouter(
    prefix="/notes",
    tags=["notes"],
    dependencies=[Depends(rate_limiter)]
)

@router.post(
    "/", 
    response_model=schemas.NoteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new note",
    description="Create a new note with title, content, tags, and visibility settings"
)
async def create_note(
    note: schemas.NoteCreate, 
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(dependencies.get_current_user)
):
    """
    Create a new note with the following information:
    
    - **title**: Note title (1-100 characters)
    - **content**: Note content (1-5000 characters)
    - **tags**: List of tags (max 10 tags, each max 30 characters)
    - **is_pinned**: Whether the note is pinned
    - **is_public**: Whether the note is publicly visible
    """
    # Validation: Tags max 30 chars
    for tag in note.tags:
        if len(tag) > 30:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="Tag length exceeds 30 characters"
            )

    db_note = models.Note(
        title=note.title,
        content=note.content,
        tags=json.dumps(note.tags),
        is_pinned=note.is_pinned,
        is_public=note.is_public,
        user_id=current_user.id
    )
    db.add(db_note)
    db.commit()
    db.refresh(db_note)
    
    # Parse tags back to list for response
    if db_note.tags:
        db_note.tags = json.loads(db_note.tags)
    
    return db_note

@router.get(
    "/", 
    response_model=List[schemas.NoteResponse],
    summary="Get all notes",
    description="Retrieve all notes with optional search and pagination"
)
async def read_notes(
    q: Optional[str] = Query(None, description="Search query for title or content"),
    skip: int = Query(0, ge=0, description="Number of records to skip"), 
    limit: int = Query(100, ge=1, le=100, description="Maximum number of records to return"), 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    """
    Retrieve notes with optional filtering:
    
    - **q**: Search term to filter by title or content
    - **skip**: Number of records to skip (for pagination)
    - **limit**: Maximum number of records to return (max 100)
    
    Returns notes that are either public or owned by the current user.
    Results are sorted by pinned status and creation date.
    """
    query = db.query(models.Note).filter(
        models.Note.is_deleted == False,
        or_(models.Note.is_public == True, models.Note.user_id == current_user.id)
    )
    
    if q:
        # Simple search implementation. 
        # For full TSVector, we'd use: query = query.filter(models.Note.search_vector.match(q))
        # But sticking to simple ILIKE for portability if TSVector isn't set up in DB migration
        query = query.filter(or_(models.Note.title.ilike(f"%{q}%"), models.Note.content.ilike(f"%{q}%")))
    
    # Sort by pinned desc, then created_at desc
    notes = query.order_by(desc(models.Note.is_pinned), desc(models.Note.created_at)).offset(skip).limit(limit).all()
    
    # Parse tags
    for note in notes:
        if note.tags:
            note.tags = json.loads(note.tags)
            
    return notes

@router.get("/{note_id}", response_model=schemas.NoteResponse)
def read_note(
    note_id: int, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    note = db.query(models.Note).filter(models.Note.id == note_id, models.Note.is_deleted == False).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    if not note.is_public and note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this note")
        
    # Recently Viewed (Redis)
    # Store list of IDs for user
    key = f"recently_viewed:{current_user.id}"
    r.lpush(key, note_id)
    r.ltrim(key, 0, 4) # Keep last 5
    
    if note.tags:
        note.tags = json.loads(note.tags)
    return note

@router.put("/{note_id}", response_model=schemas.NoteResponse)
def update_note(
    note_id: int, 
    note_update: schemas.NoteUpdate, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    db_note = db.query(models.Note).filter(models.Note.id == note_id, models.Note.is_deleted == False).first()
    if not db_note:
        raise HTTPException(status_code=404, detail="Note not found")
    if db_note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to update this note")
        
    # Create Version
    version = models.NoteVersion(
        note_id=db_note.id,
        title=db_note.title,
        content=db_note.content,
        tags=db_note.tags
    )
    db.add(version)
    
    # Update Note
    if note_update.title:
        db_note.title = note_update.title
    if note_update.content:
        db_note.content = note_update.content
    if note_update.tags is not None:
        for tag in note_update.tags:
            if len(tag) > 30:
                raise HTTPException(status_code=400, detail="Tag length exceeds 30 characters")
        db_note.tags = json.dumps(note_update.tags)
    if note_update.is_pinned is not None:
        db_note.is_pinned = note_update.is_pinned
    if note_update.is_public is not None:
        db_note.is_public = note_update.is_public
        
    db.commit()
    db.refresh(db_note)
    if db_note.tags:
        db_note.tags = json.loads(db_note.tags)
    return db_note

@router.delete(
    "/{note_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a note",
    description="Soft delete a note (marks as deleted)"
)
async def delete_note(
    note_id: int, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    """Soft delete a note by marking it as deleted"""
    db_note = db.query(models.Note).filter(models.Note.id == note_id).first()
    if not db_note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if db_note.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this note")
        
    db_note.is_deleted = True
    db.commit()
    return {"detail": "Note deleted"}

@router.get("/{note_id}/history", response_model=List[schemas.NoteVersionResponse])
def get_note_history(
    note_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    db_note = db.query(models.Note).filter(models.Note.id == note_id).first()
    if not db_note:
        raise HTTPException(status_code=404, detail="Note not found")
    if db_note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    versions = db.query(models.NoteVersion).filter(models.NoteVersion.note_id == note_id).order_by(desc(models.NoteVersion.created_at)).all()
    return versions

@router.post("/{note_id}/revert/{version_id}", response_model=schemas.NoteResponse)
def revert_note(
    note_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(dependencies.get_current_user)
):
    db_note = db.query(models.Note).filter(models.Note.id == note_id).first()
    if not db_note:
        raise HTTPException(status_code=404, detail="Note not found")
    if db_note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    version = db.query(models.NoteVersion).filter(models.NoteVersion.id == version_id, models.NoteVersion.note_id == note_id).first()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
        
    # Save current state as version before reverting? Yes, usually good practice.
    current_version = models.NoteVersion(
        note_id=db_note.id,
        title=db_note.title,
        content=db_note.content,
        tags=db_note.tags
    )
    db.add(current_version)
    
    # Revert
    db_note.title = version.title
    db_note.content = version.content
    db_note.tags = version.tags
    
    db.commit()
    db.refresh(db_note)
    if db_note.tags:
        db_note.tags = json.loads(db_note.tags)
    return db_note

@router.post("/export")
def export_notes(current_user: models.User = Depends(dependencies.get_current_user)):
    task = tasks.export_notes_to_pdf.delay(current_user.id)
    return {"task_id": task.id}

@router.get("/export/{task_id}")
def get_export_status(task_id: str):
    result = tasks.celery_app.AsyncResult(task_id)
    if result.state == 'SUCCESS':
        return {"status": result.state, "result": result.result}
    return {"status": result.state}
