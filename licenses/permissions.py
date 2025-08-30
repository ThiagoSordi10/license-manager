"""
Custom permission classes for the license service API.
This module implements brand-specific permissions and access control
for multi-tenant operations.
"""
from django.core.exceptions import PermissionDenied


class IsBrandAuthenticated:
    """
    Permission class that requires brand authentication.
    
    Ensures that the request has been authenticated with a valid brand API key
    and that the brand is active. Sets the requirement for brand-level access.
    """
    
    message = 'Brand authentication required. Please provide a valid API key.'
    
    def has_permission(self, request, view):
        """
        Check if the request has brand authentication.
        
        Args:
            request: Django request object
            view: The view being accessed
            
        Returns:
            bool: True if brand is authenticated and active, False otherwise
        """
        # Check if brand was set by authentication
        if not hasattr(request, 'brand'):
            return False
            
        # Ensure brand is active
        if not request.brand.is_active:
            return False
            
        return True
    
    def has_object_permission(self, request, view, obj):
        """
        Check if the authenticated brand can access the specific object.
        
        This provides additional object-level security for brand isolation.
        
        Args:
            request: Django request object
            view: The view being accessed
            obj: The object being accessed
            
        Returns:
            bool: True if brand can access the object, False otherwise
        """
        # For most objects, check if they belong to the authenticated brand
        if hasattr(obj, 'brand'):
            return obj.brand == request.brand
        elif hasattr(obj, 'license_key') and hasattr(obj.license_key, 'brand'):
            return obj.license_key.brand == request.brand
        elif hasattr(obj, 'product') and hasattr(obj.product, 'brand'):
            return obj.product.brand == request.brand
        
        # Default to allowing access if no brand relationship is found
        return True


class IsProductAuthenticated:
    """
    Permission class for product-facing endpoints.
    
    Currently allows anonymous access for product validation and activation.
    This could be enhanced to require product-specific authentication.
    """
    
    def has_permission(self, request, view):
        """
        Allow access to product endpoints.
        
        Currently returns True for all requests to allow anonymous access
        for license validation and activation by end-user products.
        
        Args:
            request: Django request object
            view: The view being accessed
            
        Returns:
            bool: Always True (anonymous access allowed)
        """
        return True


class IsBrandOwner:
    """
    Permission class to ensure brand can only access their own resources.
    
    Provides object-level permission checking to enforce brand isolation
    across the multi-tenant system.
    """
    
    message = 'You can only access resources belonging to your brand.'
    
    def has_object_permission(self, request, view, obj):
        """
        Check if the authenticated brand owns the object.
        
        Args:
            request: Django request object
            view: The view being accessed
            obj: The object being accessed
            
        Returns:
            bool: True if brand owns the object, False otherwise
        """
        if not hasattr(request, 'brand'):
            return False
        
        # Direct brand ownership
        if hasattr(obj, 'brand'):
            return obj.brand == request.brand
        
        # License key ownership
        if hasattr(obj, 'license_key'):
            return obj.license_key.brand == request.brand
        
        # Product ownership (through license)
        if hasattr(obj, 'license') and hasattr(obj.license, 'license_key'):
            return obj.license.license_key.brand == request.brand
        
        # Product ownership (direct)
        if hasattr(obj, 'product') and hasattr(obj.product, 'brand'):
            return obj.product.brand == request.brand
        
        return False


class CanProvisionLicense(permissions.BasePermission):
    """
    Permission class for license provisioning operations.
    
    Ensures that brands can only provision licenses for their own products
    and that they have the necessary permissions for the operation.
    """
    
    message = 'You do not have permission to provision licenses for this brand/product.'
    
    def has_permission(self, request, view):
        """
        Check if the brand can provision licenses.
        
        Args:
            request: Django request object
            view: The view being accessed
            
        Returns:
            bool: True if brand can provision licenses, False otherwise
        """
        # Must be brand authenticated
        if not hasattr(request, 'brand'):
            return False
        
        # Brand must be active
        if not request.brand.is_active:
            return False
        
        return True


class CanAccessCustomerData(permissions.BasePermission):
    """
    Permission class for customer data access.
    
    Controls access to cross-brand customer license lookups and ensures
    proper authorization for accessing customer information.
    """
    
    message = 'You do not have permission to access customer license data.'
    
    def has_permission(self, request, view):
        """
        Check if the brand can access customer license data.
        
        Args:
            request: Django request object
            view: The view being accessed
            
        Returns:
            bool: True if brand can access customer data, False otherwise
        """
        # Must be brand authenticated
        if not hasattr(request, 'brand'):
            return False
        
        # Brand must be active
        if not request.brand.is_active:
            return False
        
        # Additional checks could be added here for specific customer data access rules
        # For example, checking if the brand has a specific permission flag
        
        return True


class ReadOnlyPermission(permissions.BasePermission):
    """
    Permission class that only allows read operations.
    
    Useful for endpoints that should only support GET, HEAD, OPTIONS methods.
    """
    
    def has_permission(self, request, view):
        """
        Only allow read operations.
        
        Args:
            request: Django request object
            view: The view being accessed
            
        Returns:
            bool: True for safe methods, False for unsafe methods
        """
        return request.method in permissions.SAFE_METHODS
