# Notes API Backend

A production-ready RESTful API for managing notes with authentication, versioning, caching, and background processing.

## 🚀 Quick Start

### Prerequisites
- Docker & Docker Compose
- Ports available: 8000 (API), 5433 (PostgreSQL), 6379 (Redis)

### Run the Application

```bash
# Clone and navigate to the project
cd notes_api

# Start all services
docker-compose up --build

# API will be available at http://localhost:8000
# Interactive API docs at http://localhost:8000/docs
```

### Stop the Application
```bash
docker-compose down

# To remove volumes (deletes all data)
docker-compose down -v
```

---

## 📋 API Endpoints

### Authentication
- `POST /auth/register` - Register new user (email + password ≥8 chars)
- `POST /auth/login` - Login and receive JWT tokens
- `POST /auth/refresh` - Refresh access token

### Notes (All require authentication)
- `POST /notes/` - Create a note
- `GET /notes/` - List notes (with search, pagination)
- `GET /notes/{note_id}` - Get single note
- `PUT /notes/{note_id}` - Update note (creates version)
- `DELETE /notes/{note_id}` - Delete note (soft delete)
- `GET /notes/{note_id}/history` - Get note version history
- `POST /notes/{note_id}/revert/{version_id}` - Revert to previous version
- `POST /notes/export` - Export notes to PDF (async)
- `GET /notes/export/{task_id}` - Check export status

---

## 🧪 Testing the API

### Using cURL

```bash
# Register a user
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# Save the access_token from the response

# Create a note
curl -X POST http://localhost:8000/notes/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -d '{
    "title": "My First Note",
    "content": "This is the content",
    "tags": ["important", "work"],
    "is_pinned": true,
    "is_public": false
  }'

# Get all notes
curl -X GET http://localhost:8000/notes/ \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"

# Search notes
curl -X GET "http://localhost:8000/notes/?q=first" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

### Using PowerShell

```powershell
# Register
$body = @{ email = "test@example.com"; password = "password123" } | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/auth/register" -Method Post -ContentType "application/json" -Body $body

# Login and store token
$response = Invoke-RestMethod -Uri "http://localhost:8000/auth/login" -Method Post -ContentType "application/json" -Body $body
$token = $response.access_token

# Create note
$headers = @{ "Authorization" = "Bearer $token"; "Content-Type" = "application/json" }
$noteBody = @{ 
    title = "Test Note"
    content = "Content here"
    tags = @("test")
    is_pinned = $false
    is_public = $false 
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/notes/" -Method Post -Headers $headers -Body $noteBody

# Get notes
Invoke-RestMethod -Uri "http://localhost:8000/notes/" -Method Get -Headers $headers
```

---

## 🛡️ Rate Limiting

### Implementation Details

**Location**: `app/utils/rate_limiter.py`

**Strategy**: Token Bucket using Redis

```python
LIMIT = 100 requests
WINDOW = 600 seconds (10 minutes)
```

### How It Works

1. **Client Identification**: Uses client IP address from `request.client.host`
2. **Redis Key**: `rate_limit:{client_ip}`
3. **Counter Logic**:
   - First request: Sets key to 1 with 10-minute expiration
   - Subsequent requests: Increments counter
   - If counter ≥ 100: Returns HTTP 429 (Too Many Requests)
4. **Window Reset**: Automatic after 10 minutes (Redis TTL)

### Code Flow
```python
async def rate_limiter(request: Request):
    client_ip = request.client.host
    key = f"rate_limit:{client_ip}"
    
    current = r.get(key)
    
    if current and int(current) >= LIMIT:
        raise HTTPException(status_code=429, detail="Too Many Requests")
    
    pipe = r.pipeline()
    pipe.incr(key)
    if not current:
        pipe.expire(key, WINDOW)
    pipe.execute()
```

### Applied To
- All `/notes/*` endpoints via router-level dependency:
  ```python
  router = APIRouter(
      prefix="/notes",
      dependencies=[Depends(rate_limiter)]
  )
  ```

### Trade-offs
✅ **Pros**:
- Fast O(1) lookups via Redis
- Automatic cleanup via TTL
- Simple implementation
- Distributed-system ready

❌ **Cons**:
- All endpoints share same limit (no per-endpoint quotas)
- IP-based (users behind NAT share quota)
- No user-based fairness
- Lost on Redis restart (acceptable for rate limits)

### Alternative Considered
**Sliding Window**: More accurate but requires storing timestamps
- **Not chosen**: Added complexity for marginal accuracy gain

---

## 🎨 Creative Features

### 1. **Pinned Notes** 
**What**: Flag important notes to appear first in lists

**Implementation**:
- Boolean field `is_pinned` in Note model
- Sorting: `ORDER BY is_pinned DESC, created_at DESC`
- Client controls via create/update

**Use Case**: Keep frequently accessed notes at top

---

### 2. **Soft Delete**
**What**: Mark notes as deleted instead of removing from database

**Implementation**:
```python
# Delete endpoint
db_note.is_deleted = True
db.commit()

# All queries filter
query = db.query(Note).filter(Note.is_deleted == False)
```

**Benefits**:
- Data recovery possible
- Audit trail maintained
- Safer UX (accidental deletes)

**Trade-off**: Database grows over time (needs cleanup job for production)

---

### 3. **Recently Viewed Notes**
**What**: Track last 5 notes each user viewed

**Implementation**:
```python
# GET /notes/{note_id}
key = f"recently_viewed:{current_user.id}"
r.lpush(key, note_id)
r.ltrim(key, 0, 4)  # Keep last 5
```

**Storage**: Redis lists (fast, ephemeral)

**Use Case**: Quick navigation to recently accessed notes

**Trade-off**: Lost on Redis restart (acceptable for ephemeral data)

---

### 4. **Public vs Private Notes**
**What**: Control note visibility to other users

**Implementation**:
```python
# Only return notes that are:
# 1. Public (anyone can see), OR
# 2. Owned by current user
query.filter(
    or_(Note.is_public == True, Note.user_id == current_user.id)
)
```

**Use Case**: Share knowledge base articles while keeping personal notes private

---

## 🏗️ Design Decisions & Trade-offs

### 1. **Tags Storage: JSON String vs Normalized Table**

**Decision**: Store as JSON string in `tags` column

```python
# Stored in DB
tags = '["work", "important"]'

# Converted in response
note.tags = json.loads(note.tags)  # Returns list
```

**Why**:
- ✅ Simpler queries (no JOINs)
- ✅ Tags aren't first-class entities (no tag CRUD)
- ✅ Faster reads for small tag lists

**Trade-off**:
- ❌ Can't efficiently query "all notes with tag X"
- ❌ Can't aggregate tag usage statistics
- ❌ No tag autocomplete from existing tags

**When to Refactor**: If tags become queryable/searchable feature

---

### 2. **Search: ILIKE vs Full-Text Search**

**Decision**: Simple pattern matching with `ILIKE`

```python
query.filter(or_(
    Note.title.ilike(f"%{q}%"), 
    Note.content.ilike(f"%{q}%")
))
```

**Why**:
- ✅ No special database setup required
- ✅ Portable across databases
- ✅ Good enough for <10k notes

**Trade-off**:
- ❌ Slow on large datasets (full table scan)
- ❌ No relevance ranking
- ❌ No stemming/fuzzy matching

**PostgreSQL TSVector Alternative** (commented in code):
```python
# Would require:
# 1. TSVector column: search_vector TSVECTOR
# 2. Trigger to update on content change
# 3. GIN index: CREATE INDEX idx_search ON notes USING GIN(search_vector)

query.filter(Note.search_vector.match(q))
```

**When to Implement**: When users complain about search quality

---

### 3. **Authentication: JWT vs Sessions**

**Decision**: Stateless JWT tokens

**Token Structure**:
```json
{
  "sub": "user@example.com",
  "exp": 1732453200,
  "type": "access"
}
```

**Why**:
- ✅ No server-side session storage
- ✅ Scalable across multiple API instances
- ✅ Works in microservices architecture
- ✅ Mobile-friendly (no cookies)

**Trade-off**:
- ❌ Can't revoke tokens before expiry (30 min)
- ❌ Larger request size (token in header)
- ❌ Refresh token rotation not implemented

**Mitigation**:
- Short expiry (30 min) limits damage window
- Refresh tokens available for long sessions

---

### 4. **Version Control: Full Snapshots vs Diffs**

**Decision**: Store complete note state on each update

```python
# Before updating note
version = NoteVersion(
    note_id=db_note.id,
    title=db_note.title,      # Full copy
    content=db_note.content,  # Full copy
    tags=db_note.tags
)
```

**Why**:
- ✅ Simple revert (just copy version back)
- ✅ Complete audit trail
- ✅ No reconstruction needed

**Trade-off**:
- ❌ Storage grows O(n × updates)
- ❌ Redundant data if only title changed

**Diff-based Alternative** (not implemented):
```json
{
  "changes": {
    "title": {"old": "A", "new": "B"},
    "content": null
  }
}
```
- More storage efficient but complex revert logic

---

### 5. **Async Tasks: Celery vs Background Tasks**

**Decision**: Celery with Redis broker

```python
@celery_app.task
def export_notes_to_pdf(user_id: int):
    # Heavy PDF generation here
```

**Why**:
- ✅ True async (separate worker process)
- ✅ Task survives API restart
- ✅ Scalable (add more workers)
- ✅ Retry/failure handling built-in

**Trade-off**:
- ❌ More infrastructure (Redis, worker container)
- ❌ More complex debugging

**FastAPI BackgroundTasks Alternative** (simpler but limited):
```python
@app.post("/export")
async def export(background_tasks: BackgroundTasks):
    background_tasks.add_task(generate_pdf, user_id)
```
- Lost on server restart, no retry, blocks app thread

---

### 6. **Database Migrations: Alembic vs Auto-Create**

**Decision**: Auto-create tables on startup

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
```

**Why**:
- ✅ Simple for development
- ✅ No migration files to manage
- ✅ Fresh DB on every restart (Docker volume)

**Trade-off**:
- ❌ No migration history
- ❌ Can't rollback schema changes
- ❌ Production would need Alembic

**When to Migrate to Alembic**: When deploying to production

---

### 7. **Pagination: Optional vs Mandatory**

**Decision**: Optional with max 100 limit

```python
limit: int = Query(100, ge=1, le=100)
```

**Why**:
- ✅ Simpler client code for small datasets
- ✅ Max limit prevents abuse

**Trade-off**:
- ❌ Client can request all notes (memory issue at scale)
- ❌ No cursor-based pagination (for large lists)

**Cursor Pagination Alternative** (better for scale):
```python
GET /notes?cursor=eyJpZCI6MTIzfQ==&limit=20
```
- Stable pagination, handles concurrent updates

---

### 8. **Error Handling: Specific vs Generic**

**Decision**: Specific HTTP codes with detailed messages

```python
# 400 - Validation error
raise HTTPException(status_code=400, detail="Tag length exceeds 30 characters")

# 404 - Not found
raise HTTPException(status_code=404, detail="Note not found")

# 403 - Forbidden
raise HTTPException(status_code=403, detail="Not authorized to update this note")
```

**Why**:
- ✅ Client can take appropriate action
- ✅ Better debugging
- ✅ RESTful best practices

**Trade-off**:
- ❌ Can leak information to attackers (e.g., "Note exists but you can't access")
- Mitigation: Same error for 404 vs 403 in sensitive endpoints

---



## 🧪 Testing

```bash
# Run tests
docker-compose exec web pytest

# With coverage
docker-compose exec web pytest --cov=app
```

Test files included:
- `tests/test_auth.py` - Authentication flows
- `tests/test_notes.py` - CRUD operations
- `tests/test_tasks.py` - Celery tasks
- `tests/conftest.py` - Shared fixtures

---

## 🔐 Security Features

1. **Password Hashing**: Bcrypt with salt
2. **JWT Tokens**: HMAC SHA-256 signed
3. **SQL Injection**: Prevented by SQLAlchemy ORM
4. **Rate Limiting**: 100 req/10min per IP
5. **Input Validation**: Pydantic schemas
6. **Authorization**: User can only modify own notes
7. **Soft Delete**: Protects against accidental data loss



---

## 📦 Project Structure

```
notes_api/
├── app/
│   ├── main.py              # FastAPI app initialization
│   ├── database.py          # Database connection
│   ├── models.py            # SQLAlchemy models
│   ├── schemas.py           # Pydantic validators
│   ├── dependencies.py      # Shared dependencies (auth)
│   ├── tasks.py             # Celery background tasks
│   ├── routers/
│   │   ├── auth.py          # Authentication endpoints
│   │   └── notes.py         # Notes CRUD endpoints
│   └── utils/
│       ├── security.py      # JWT & password hashing
│       └── rate_limiter.py  # Redis rate limiting
├── tests/                   # Pytest test suite
├── generated_pdfs/          # PDF export output
├── docker-compose.yml       # Service orchestration
├── Dockerfile              # API container image
├── requirements.txt        # Python dependencies
└── README.md              # This file
```

---

## 🌍 Environment Variables

Configured in `docker-compose.yml`:

```yaml
DATABASE_URL: postgresql://postgres:password@db:5432/minimal_notes
REDIS_URL: redis://redis:6379/0
CELERY_BROKER_URL: redis://redis:6379/0
CELERY_RESULT_BACKEND: redis://redis:6379/0
SECRET_KEY: supersecretkey              # Change in production!
ALGORITHM: HS256
ACCESS_TOKEN_EXPIRE_MINUTES: 30
```

**Production Checklist**:
- [ ] Change `SECRET_KEY` to random value
- [ ] Use strong database password
- [ ] Enable HTTPS
- [ ] Configure CORS for frontend domain
- [ ] Set up monitoring (Prometheus/Grafana)
- [ ] Configure log aggregation
- [ ] Set up backup strategy
- [ ] Use managed Redis/PostgreSQL

---

## 🐛 Troubleshooting

### Port Already in Use
```bash
# Check what's using port 8000
netstat -ano | findstr :8000   # Windows
lsof -i :8000                  # Linux/Mac

# Change port in docker-compose.yml
ports:
  - "8001:8000"
```

### Database Connection Error
```bash
# Check PostgreSQL is running
docker-compose ps

# View logs
docker-compose logs db

# Reset database
docker-compose down -v
docker-compose up --build
```

### Redis Connection Error
```bash
# Check Redis is running
docker-compose logs redis

# Test Redis
docker-compose exec redis redis-cli ping
```

### Celery Worker Not Processing
```bash
# Check worker logs
docker-compose logs worker

# Restart worker
docker-compose restart worker
```

---

## 📚 API Documentation

Once running, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json

---




## 📄 License

This project is built as a technical assessment demonstration.

## 👤 Author

Created to demonstrate proficiency in:
- FastAPI & async Python
- RESTful API design
- Database modeling (PostgreSQL)
- Caching strategies (Redis)
- Background job processing (Celery)
- Containerization (Docker)
- Authentication & security
- API documentation
