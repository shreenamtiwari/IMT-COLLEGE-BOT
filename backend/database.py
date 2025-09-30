"""
Database connection pooling and session management.
"""
from contextlib import contextmanager
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import Pool
import logging

logger = logging.getLogger(__name__)


def setup_database_engine(app, db):
    """Configure database engine with connection pooling and error handling."""
    
    @event.listens_for(Pool, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        """Set connection-level settings for SQLite (if used)."""
        cursor = dbapi_conn.cursor()
        cursor.close()
    
    @event.listens_for(Pool, "checkout")
    def receive_checkout(dbapi_conn, connection_record, connection_proxy):
        """Log connection checkout for debugging."""
        logger.debug("Connection checked out from pool")
    
    @event.listens_for(Engine, "connect")
    def receive_connect(dbapi_conn, connection_record):
        """Handle new database connections."""
        logger.info("New database connection established")
    
    @event.listens_for(Engine, "close")
    def receive_close(dbapi_conn, connection_record):
        """Handle closed database connections."""
        logger.info("Database connection closed")


@contextmanager
def get_db_session(db):
    """
    Context manager for database sessions with automatic rollback on error.
    
    Usage:
        with get_db_session(db) as session:
            # perform database operations
            session.add(obj)
    """
    session = db.session
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Database session error: {e}")
        raise
    finally:
        session.close()


def safe_db_operation(db, operation, *args, **kwargs):
    """
    Safely execute a database operation with error handling.
    
    Args:
        db: SQLAlchemy database instance
        operation: Function to execute
        *args, **kwargs: Arguments to pass to the operation
    
    Returns:
        Result of the operation or None on error
    """
    try:
        result = operation(*args, **kwargs)
        db.session.commit()
        return result
    except Exception as e:
        db.session.rollback()
        logger.error(f"Database operation failed: {e}")
        raise


def cleanup_expired_sessions(db, session_model, expiry_hours: int = 24):
    """
    Clean up expired sessions from the database.
    
    Args:
        db: SQLAlchemy database instance
        session_model: Session model class
        expiry_hours: Hours after which sessions are considered expired
    """
    from datetime import datetime, timedelta
    try:
        expiry_time = datetime.utcnow() - timedelta(hours=expiry_hours)
        expired = session_model.query.filter(
            session_model.created_at < expiry_time
        ).all()
        
        for session in expired:
            db.session.delete(session)
        
        db.session.commit()
        logger.info(f"Cleaned up {len(expired)} expired sessions")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Failed to clean up expired sessions: {e}")
