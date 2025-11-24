from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql://postgres:Lopas564@localhost:5432/minimal_notes"
)

# Create engine with PostgreSQL best practices from SQLAlchemy docs
engine = create_engine(
    DATABASE_URL,
    # Connection pool settings
    pool_size=5,                    # Default connections in pool
    max_overflow=10,                # Additional connections beyond pool_size
    pool_timeout=30,                # Seconds to wait for connection
    pool_recycle=3600,              # Recycle connections after 1 hour (prevents MySQL 8hr timeout)
    pool_pre_ping=True,             # Test connections before using (pessimistic disconnect handling)
    
    # Logging (disable in production, use environment variable)
    echo=os.getenv("SQL_ECHO", "false").lower() == "true",
    echo_pool=False,
    
    # Performance and compatibility
    isolation_level="READ COMMITTED", # PostgreSQL default transaction isolation
    
    # Connection arguments for psycopg2
    connect_args={
        "connect_timeout": 10,      # Connection timeout in seconds
        "options": "-c timezone=utc" # Set session timezone
    }
)

SessionLocal = sessionmaker(
    autocommit=False, 
    autoflush=False, 
    bind=engine
)

Base = declarative_base()

def get_db():
    """
    Dependency for FastAPI that provides database session.
    Automatically closes session after request.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
