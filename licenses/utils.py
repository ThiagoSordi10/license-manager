"""
Utility functions for the license service.
This module contains helper functions, custom exception handlers,
and common functionality used across the license service.
"""
import logging
from django.http import Http404, JsonResponse
from django.core.exceptions import ValidationError, PermissionDenied
from .models import Brand

logger = logging.getLogger(__name__)


def log_exception(exc, request=None, view=None):
    """
    Log exceptions for better observability and debugging.
    
    Args:
        exc: The exception that was raised
        request: Django request object (optional)
        view: Django view object (optional)
    """
    logger.error(
        f"API Exception: {type(exc).__name__}: {str(exc)}",
        extra={
            'exception_type': type(exc).__name__,
            'exception_message': str(exc),
            'request_path': request.path if request else None,
            'request_method': request.method if request else None,
            'view_name': view.__class__.__name__ if view else None,
            'user_ip': get_client_ip(request) if request else None,
        },
        exc_info=True
    )


def get_client_ip(request):
    """
    Extract client IP address from request headers.
    
    Handles various proxy configurations and forwarded headers
    to get the real client IP address.
    
    Args:
        request: Django request object
        
    Returns:
        str: Client IP address
    """
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    
    return ip


def get_brand_from_api_key(api_key):
    """
    Retrieve brand instance from API key.
    
    Args:
        api_key: Brand API key string
        
    Returns:
        Brand: Brand instance if found and active
        None: If brand not found or inactive
    """
    try:
        return Brand.objects.get(api_key=api_key, is_active=True)
    except Brand.DoesNotExist:
        return None


def validate_license_key_format(license_key):
    """
    Validate license key format.
    
    Checks if the license key follows the expected format:
    XXXX-XXXX-XXXX-XXXX where X is alphanumeric.
    
    Args:
        license_key: License key string to validate
        
    Returns:
        bool: True if format is valid, False otherwise
    """
    if not license_key or not isinstance(license_key, str):
        return False
    
    # Remove any whitespace
    license_key = license_key.strip()
    
    # Check length (19 characters: 16 alphanumeric + 3 hyphens)
    if len(license_key) != 19:
        return False
    
    # Split by hyphens
    parts = license_key.split('-')
    
    # Should have exactly 4 parts
    if len(parts) != 4:
        return False
    
    # Each part should be 4 characters and alphanumeric
    for part in parts:
        if len(part) != 4 or not part.isalnum():
            return False
    
    return True


def sanitize_instance_id(instance_id):
    """
    Sanitize instance ID for safe storage and comparison.
    
    Args:
        instance_id: Raw instance ID (URL, hostname, etc.)
        
    Returns:
        str: Sanitized instance ID
    """
    if not instance_id:
        return ""
    
    # Convert to string and strip whitespace
    instance_id = str(instance_id).strip()
    
    # For URLs, normalize to lowercase and remove common prefixes
    if instance_id.startswith(('http://', 'https://')):
        instance_id = instance_id.lower()
        # Remove trailing slashes
        instance_id = instance_id.rstrip('/')
    
    # For hostnames, normalize to lowercase
    elif '.' in instance_id and not instance_id.startswith('/'):
        instance_id = instance_id.lower()
    
    return instance_id


def format_error_response(message, details=None, status_code=400):
    """
    Format a consistent error response.
    
    Args:
        message: Main error message
        details: Optional detailed error information
        status_code: HTTP status code
        
    Returns:
        dict: Formatted error response
    """
    response_data = {
        'error': True,
        'message': message,
        'status_code': status_code
    }
    
    if details:
        response_data['details'] = details
    
    return response_data


def format_success_response(message, data=None):
    """
    Format a consistent success response.
    
    Args:
        message: Success message
        data: Optional data to include in response
        
    Returns:
        dict: Formatted success response
    """
    response_data = {
        'success': True,
        'message': message
    }
    
    if data:
        response_data.update(data)
    
    return response_data


def calculate_expiration_date(base_date=None, days=365):
    """
    Calculate expiration date from base date plus days.
    
    Args:
        base_date: Base date (defaults to now)
        days: Number of days to add
        
    Returns:
        datetime: Calculated expiration date
    """
    from django.utils import timezone
    from datetime import timedelta
    
    if base_date is None:
        base_date = timezone.now()
    
    return base_date + timedelta(days=days)


def is_valid_email(email):
    """
    Validate email address format.
    
    Args:
        email: Email address to validate
        
    Returns:
        bool: True if valid email format, False otherwise
    """
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError
    
    try:
        validate_email(email)
        return True
    except ValidationError:
        return False


def normalize_email(email):
    """
    Normalize email address for consistent storage and comparison.
    
    Args:
        email: Email address to normalize
        
    Returns:
        str: Normalized email address
    """
    if not email:
        return ""
    
    return email.strip().lower()


def generate_api_response_metadata(request=None):
    """
    Generate metadata for API responses.
    
    Args:
        request: Django request object
        
    Returns:
        dict: Response metadata
    """
    from django.utils import timezone
    
    metadata = {
        'timestamp': timezone.now().isoformat(),
        'api_version': '1.0',
    }
    
    if request:
        metadata.update({
            'request_id': request.META.get('HTTP_X_REQUEST_ID'),
            'user_agent': request.META.get('HTTP_USER_AGENT'),
        })
    
    return metadata


class LicenseServiceError(Exception):
    """
    Base exception class for license service errors.
    
    Provides a base for custom exceptions with additional context.
    """
    
    def __init__(self, message, details=None, status_code=400):
        self.message = message
        self.details = details
        self.status_code = status_code
        super().__init__(self.message)


class LicenseValidationError(LicenseServiceError):
    """Exception raised for license validation errors."""
    pass


class LicenseActivationError(LicenseServiceError):
    """Exception raised for license activation errors."""
    pass


class BrandAuthenticationError(LicenseServiceError):
    """Exception raised for brand authentication errors."""
    pass
