"""
Django Ninja authentication classes for the license service.
This module implements brand-specific API key authentication
adapted for Django Ninja framework.
"""
import logging
from typing import Optional, Any
from ninja.security import HttpBearer
from django.http import HttpRequest
from .models import Brand

logger = logging.getLogger(__name__)


class BrandAPIKeyAuth(HttpBearer):
    """
    Django Ninja authentication class for brand API key authentication.
    
    Authenticates requests using brand-specific API keys passed in the
    Authorization header with the format: "Bearer <api_key>"
    
    Sets request.brand to the authenticated brand instance.
    """

    def authenticate(self, request: HttpRequest, token: str) -> Optional[Brand]:
        """
        Authenticate the request using brand API key.
        
        Args:
            request: Django request object
            token: API key token from Authorization header
            
        Returns:
            Brand: Brand instance if authentication successful
            None: If authentication fails
        """
        try:
            brand = Brand.objects.get(api_key=token, is_active=True)
            
            # Set brand on request for easy access in views
            request.brand = brand
            
            logger.info(f"Brand authenticated: {brand.name}")
            return brand
            
        except Brand.DoesNotExist:
            logger.warning(f"Invalid API key attempted: {token[:8]}...")
            return None


# Create authentication instances
brand_auth = BrandAPIKeyAuth()


def get_brand_from_request(request: HttpRequest) -> Optional[Brand]:
    """
    Helper function to get brand from authenticated request.
    
    Args:
        request: Django request object
        
    Returns:
        Brand: Brand instance if authenticated, None otherwise
    """
    return getattr(request, 'brand', None)


def require_brand_auth(request: HttpRequest) -> Brand:
    """
    Helper function that requires brand authentication.
    Raises exception if not authenticated.
    
    Args:
        request: Django request object
        
    Returns:
        Brand: Brand instance
        
    Raises:
        ValueError: If not authenticated
    """
    brand = get_brand_from_request(request)
    if not brand:
        raise ValueError("Brand authentication required")
    return brand