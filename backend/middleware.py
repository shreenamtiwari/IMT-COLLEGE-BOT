"""
Middleware for security and request validation.
"""
from functools import wraps
from flask import request, jsonify, current_app
from flask_login import current_user
import logging
from exceptions import ValidationError, AuthorizationError
from security import RateLimiter

logger = logging.getLogger(__name__)
rate_limiter = RateLimiter()


def admin_required(f):
    """Decorator to require admin access."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({"error": "Authentication required"}), 401
        
        admin_email = current_app.config.get('ADMIN_EMAIL')
        if current_user.email != admin_email:
            logger.warning(f"Unauthorized admin access attempt by {current_user.email}")
            raise AuthorizationError("Admin access required")
        
        return f(*args, **kwargs)
    return decorated_function


def rate_limit(max_requests: int = 60, window_seconds: int = 60):
    """
    Decorator to rate limit endpoints.
    
    Args:
        max_requests: Maximum number of requests allowed
        window_seconds: Time window in seconds
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Use IP address as the key
            key = request.remote_addr
            
            if not rate_limiter.is_allowed(key, max_requests, window_seconds):
                logger.warning(f"Rate limit exceeded for {key}")
                return jsonify({"error": "Rate limit exceeded. Please try again later."}), 429
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def validate_json_request(required_fields: list = None):
    """
    Decorator to validate JSON request body.
    
    Args:
        required_fields: List of required field names
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not request.is_json:
                raise ValidationError("Request must be JSON")
            
            data = request.get_json()
            if not data:
                raise ValidationError("Request body is empty")
            
            if required_fields:
                missing_fields = [field for field in required_fields if field not in data]
                if missing_fields:
                    raise ValidationError(f"Missing required fields: {', '.join(missing_fields)}")
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def log_request():
    """Decorator to log incoming requests."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            logger.info(f"{request.method} {request.path} from {request.remote_addr}")
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def error_handler(f):
    """Decorator to handle errors in routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except ValidationError as e:
            logger.warning(f"Validation error: {e.message}")
            return jsonify({"error": e.message}), e.status_code
        except AuthorizationError as e:
            logger.warning(f"Authorization error: {e.message}")
            return jsonify({"error": e.message}), e.status_code
        except Exception as e:
            logger.error(f"Unexpected error in {f.__name__}: {str(e)}", exc_info=True)
            return jsonify({"error": "An internal error occurred"}), 500
    return decorated_function
