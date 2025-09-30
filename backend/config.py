"""
Configuration management with validation and secure defaults.
"""
import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration with validation."""
    
    # Flask Configuration
    SECRET_KEY: str = os.getenv('SECRET_KEY', '')
    DEBUG: bool = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    
    # Database Configuration
    DB_USER: str = os.getenv('DB_USER', '')
    DB_PASSWORD: str = os.getenv('DB_PASSWORD', '')
    DB_HOST: str = os.getenv('DB_HOST', 'localhost')
    DB_NAME: str = os.getenv('DB_NAME', '')
    
    # SQLAlchemy Configuration
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 10,
        'pool_recycle': 3600,
        'pool_pre_ping': True,
        'max_overflow': 20
    }
    
    # Admin Configuration
    ADMIN_EMAIL: str = os.getenv('ADMIN_EMAIL', '')
    
    # OpenAI Configuration
    OPENAI_API_KEY: str = os.getenv('OPENAI_API_KEY', '')
    
    # File Upload Configuration
    MAX_CONTENT_LENGTH: int = 16 * 1024 * 1024  # 16MB max file size
    ALLOWED_EXTENSIONS: set = {
        'pdf', 'docx', 'doc', 'txt', 'csv', 'xlsx', 'xls', 'json',
        'png', 'jpg', 'jpeg', 'gif'  # for profile pictures
    }
    PROFILE_ALLOWED_EXTENSIONS: set = {'png', 'jpg', 'jpeg', 'gif'}
    
    # Session Configuration
    SESSION_COOKIE_SECURE: bool = not DEBUG
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = 'Lax'
    PERMANENT_SESSION_LIFETIME: int = 3600  # 1 hour
    
    # CORS Configuration
    CORS_ORIGINS: list = ['http://localhost:3000', 'http://localhost:5001']
    
    # Logging Configuration
    LOG_LEVEL: str = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE: str = 'app.log'
    
    @classmethod
    def validate(cls) -> list[str]:
        """Validate required configuration values."""
        errors = []
        
        if not cls.SECRET_KEY:
            errors.append("SECRET_KEY is required")
        elif len(cls.SECRET_KEY) < 32:
            errors.append("SECRET_KEY must be at least 32 characters")
            
        if not cls.DB_USER:
            errors.append("DB_USER is required")
        if not cls.DB_PASSWORD:
            errors.append("DB_PASSWORD is required")
        if not cls.DB_NAME:
            errors.append("DB_NAME is required")
        if not cls.ADMIN_EMAIL:
            errors.append("ADMIN_EMAIL is required")
            
        return errors
    
    @classmethod
    def get_database_uri(cls) -> str:
        """Get the database URI."""
        return f'mysql+mysqlconnector://{cls.DB_USER}:{cls.DB_PASSWORD}@{cls.DB_HOST}/{cls.DB_NAME}'
    
    @classmethod
    def get_base_dir(cls) -> str:
        """Get the base directory of the application."""
        return os.path.abspath(os.path.dirname(__file__))
