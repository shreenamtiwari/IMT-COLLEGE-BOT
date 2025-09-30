"""
Custom exception classes for better error handling.
"""


class AppException(Exception):
    """Base exception for application errors."""
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class ValidationError(AppException):
    """Exception raised for validation errors."""
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class AuthenticationError(AppException):
    """Exception raised for authentication errors."""
    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, status_code=401)


class AuthorizationError(AppException):
    """Exception raised for authorization errors."""
    def __init__(self, message: str = "Unauthorized access"):
        super().__init__(message, status_code=403)


class ResourceNotFoundError(AppException):
    """Exception raised when a resource is not found."""
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, status_code=404)


class FileProcessingError(AppException):
    """Exception raised for file processing errors."""
    def __init__(self, message: str = "File processing failed"):
        super().__init__(message, status_code=500)


class DatabaseError(AppException):
    """Exception raised for database errors."""
    def __init__(self, message: str = "Database operation failed"):
        super().__init__(message, status_code=500)


class ExternalServiceError(AppException):
    """Exception raised for external service errors."""
    def __init__(self, message: str = "External service error"):
        super().__init__(message, status_code=503)
