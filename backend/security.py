"""
Security utilities for input validation, file handling, and protection.
"""
import os
import re
from typing import Optional, Tuple
from werkzeug.utils import secure_filename
from werkzeug.datastructures import FileStorage
from exceptions import ValidationError


class SecurityValidator:
    """Security validation utilities."""
    
    # Regex patterns for validation
    EMAIL_PATTERN = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    PHONE_PATTERN = re.compile(r'^\+?[1-9]\d{1,14}$')  # E.164 format
    
    @staticmethod
    def validate_email(email: str) -> bool:
        """Validate email format."""
        if not email or len(email) > 255:
            return False
        return bool(SecurityValidator.EMAIL_PATTERN.match(email))
    
    @staticmethod
    def validate_phone(phone: str) -> bool:
        """Validate phone number format."""
        if not phone:
            return False
        # Remove common separators for validation
        clean_phone = phone.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
        return len(clean_phone) >= 10 and len(clean_phone) <= 15
    
    @staticmethod
    def validate_password(password: str) -> Tuple[bool, Optional[str]]:
        """
        Validate password strength.
        Returns (is_valid, error_message)
        """
        if not password:
            return False, "Password is required"
        if len(password) < 8:
            return False, "Password must be at least 8 characters long"
        if len(password) > 128:
            return False, "Password is too long"
        if not any(c.isupper() for c in password):
            return False, "Password must contain at least one uppercase letter"
        if not any(c.islower() for c in password):
            return False, "Password must contain at least one lowercase letter"
        if not any(c.isdigit() for c in password):
            return False, "Password must contain at least one digit"
        return True, None
    
    @staticmethod
    def validate_name(name: str, field_name: str = "Name") -> bool:
        """Validate name fields."""
        if not name or not name.strip():
            raise ValidationError(f"{field_name} is required")
        if len(name) > 100:
            raise ValidationError(f"{field_name} is too long")
        if not re.match(r'^[a-zA-Z\s\'-]+$', name):
            raise ValidationError(f"{field_name} contains invalid characters")
        return True
    
    @staticmethod
    def sanitize_input(text: str, max_length: int = 10000) -> str:
        """Sanitize text input."""
        if not text:
            return ""
        # Remove null bytes and limit length
        text = text.replace('\x00', '')
        if len(text) > max_length:
            text = text[:max_length]
        return text.strip()


class FileValidator:
    """File validation and security utilities."""
    
    @staticmethod
    def validate_file_extension(filename: str, allowed_extensions: set) -> bool:
        """Check if file extension is allowed."""
        if not filename or '.' not in filename:
            return False
        ext = filename.rsplit('.', 1)[1].lower()
        return ext in allowed_extensions
    
    @staticmethod
    def validate_file_size(file: FileStorage, max_size: int) -> bool:
        """Check if file size is within limits."""
        if not file:
            return False
        # Seek to end to get size
        file.seek(0, os.SEEK_END)
        size = file.tell()
        file.seek(0)  # Reset to beginning
        return size <= max_size
    
    @staticmethod
    def get_safe_filename(filename: str, user_id: Optional[int] = None) -> str:
        """Generate a safe filename."""
        if not filename:
            raise ValidationError("Filename is required")
        
        # Use werkzeug's secure_filename
        safe_name = secure_filename(filename)
        
        if not safe_name:
            raise ValidationError("Invalid filename")
        
        # Add user_id prefix if provided
        if user_id:
            name, ext = os.path.splitext(safe_name)
            safe_name = f"{user_id}_{name}{ext}"
        
        return safe_name
    
    @staticmethod
    def validate_upload(
        file: FileStorage,
        allowed_extensions: set,
        max_size: int
    ) -> Tuple[bool, Optional[str]]:
        """
        Comprehensive file upload validation.
        Returns (is_valid, error_message)
        """
        if not file:
            return False, "No file provided"
        
        if not file.filename:
            return False, "No filename provided"
        
        if not FileValidator.validate_file_extension(file.filename, allowed_extensions):
            return False, f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}"
        
        if not FileValidator.validate_file_size(file, max_size):
            max_mb = max_size / (1024 * 1024)
            return False, f"File size exceeds maximum allowed size of {max_mb}MB"
        
        return True, None


class SQLInjectionProtector:
    """Protection against SQL injection attacks."""
    
    @staticmethod
    def validate_query_param(param: str, param_name: str = "parameter") -> str:
        """Validate query parameters to prevent SQL injection."""
        if not param:
            return param
        
        # Check for common SQL injection patterns
        dangerous_patterns = [
            r"(\s|^)(union|select|insert|update|delete|drop|create|alter|exec|execute)(\s|$)",
            r"['\";]",
            r"--",
            r"/\*",
            r"\*/",
            r"xp_",
            r"sp_"
        ]
        
        for pattern in dangerous_patterns:
            if re.search(pattern, param.lower()):
                raise ValidationError(f"Invalid {param_name}: contains potentially dangerous content")
        
        return param


class RateLimiter:
    """Simple in-memory rate limiter."""
    
    def __init__(self):
        self._requests = {}
    
    def is_allowed(self, key: str, max_requests: int, window_seconds: int) -> bool:
        """Check if request is allowed based on rate limit."""
        import time
        current_time = time.time()
        
        if key not in self._requests:
            self._requests[key] = []
        
        # Remove old requests outside the window
        self._requests[key] = [
            req_time for req_time in self._requests[key]
            if current_time - req_time < window_seconds
        ]
        
        # Check if under limit
        if len(self._requests[key]) >= max_requests:
            return False
        
        # Add current request
        self._requests[key].append(current_time)
        return True
