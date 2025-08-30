"""
Django Ninja API implementation for the centralized license service.
This module implements all API endpoints using Django Ninja with modern
FastAPI-like syntax and automatic OpenAPI documentation generation.
"""
import logging
from datetime import timedelta
from typing import List, Optional, Any
from uuid import UUID
from django.utils import timezone
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.http import HttpRequest
from ninja import NinjaAPI, Query
from ninja.errors import HttpError

from .models import Brand, Product, LicenseKey, License, Activation, AuditLog
from .ninja_auth import brand_auth, get_brand_from_request, require_brand_auth
from .schemas import (
    # Response schemas
    BrandSchema, ProductSchema, LicenseKeySchema, LicenseSchema, 
    ActivationSchema, AuditLogSchema, HealthResponse, ApiRootResponse,
    LicenseProvisionResponse, LicenseValidationResponse, ActivationResponse,
    DeactivationResponse, CustomerLicensesResponse, ErrorResponse,
    LicenseLifecycleResponse,
    
    # Request schemas  
    LicenseProvisionRequest, LicenseValidationRequest, ActivationRequest,
    DeactivationRequest, LicenseExtendRequest, BrandCreateRequest,
    ProductCreateRequest, LicenseKeyCreateRequest, LicenseCreateRequest,
    LicenseSuspendRequest, LicenseResumeRequest, LicenseCancelRequest
)
from .utils import sanitize_instance_id, normalize_email

logger = logging.getLogger(__name__)

# Create the main API instance
api = NinjaAPI(
    title="Centralized License Service",
    version="1.0.0",
    description="Multi-tenant license management system for Group.one brands",
    docs_url="/docs/",
    openapi_url="/openapi.json",
    urls_namespace="licenses_api"
)


def create_error_response(message: str, details: Any = None, status_code: int = 400):
    """Helper function to create consistent error responses."""
    return {"error": True, "message": message, "details": details, "status_code": status_code}


def create_success_response(message: str, data: Any = None):
    """Helper function to create consistent success responses."""
    response = {"success": True, "message": message}
    if data:
        response.update(data)
    return response


# Health and Info Endpoints

@api.get("/health", response=HealthResponse, tags=["System"])
def health_check(request: HttpRequest):
    """Simple health check endpoint for monitoring and load balancer probes."""
    return {
        "status": "healthy",
        "service": "license-service", 
        "version": "1.0.0"
    }


@api.get("/", response=ApiRootResponse, tags=["System"])
def api_root(request: HttpRequest):
    """API root endpoint that provides information about available endpoints."""
    return {
        "service": "Centralized License Service",
        "version": "1.0.0",
        "endpoints": {
            "brands": "/api/v1/brands/",
            "products": "/api/v1/products/", 
            "license_keys": "/api/v1/license-keys/",
            "licenses": "/api/v1/licenses/",
            "activations": "/api/v1/activations/",
            "provision": "/api/v1/provision/",
            "validate": "/api/v1/validate/",
            "activate": "/api/v1/activate/",
            "deactivate": "/api/v1/deactivate/",
            "license_suspend": "/api/v1/licenses/{id}/suspend/",
            "license_resume": "/api/v1/licenses/{id}/resume/",
            "license_cancel": "/api/v1/licenses/{id}/cancel/",
            "license_extend": "/api/v1/licenses/{id}/extend/",
            "seat_deactivate": "/api/v1/activations/{id}/",
            "customer_licenses": "/api/v1/customers/licenses/",
            "health": "/api/v1/health/",
        },
        "documentation": "/api/v1/docs/"
    }


# Brand Management Endpoints (Brand Authenticated)

@api.get("/brands", response=List[BrandSchema], auth=brand_auth, tags=["Brands"])
def list_brands(request: HttpRequest):
    """List brands (returns only the authenticated brand)."""
    brand = require_brand_auth(request)
    return [brand]


@api.get("/brands/{brand_id}", response=BrandSchema, auth=brand_auth, tags=["Brands"]) 
def get_brand(request: HttpRequest, brand_id: UUID):
    """Get specific brand details."""
    brand = require_brand_auth(request)
    if brand.id != brand_id:
        raise HttpError(403, "Access denied")
    return brand


# Product Management Endpoints (Brand Authenticated)

@api.get("/products", response=List[ProductSchema], auth=brand_auth, tags=["Products"])
def list_products(request: HttpRequest):
    """List products for the authenticated brand."""
    brand = require_brand_auth(request)
    products = Product.objects.filter(brand=brand, is_active=True).select_related('brand')
    
    return [{
        "id": p.id,
        "brand": p.brand.id,
        "brand_name": p.brand.name,
        "name": p.name,
        "slug": p.slug,
        "description": p.description,
        "default_seat_limit": p.default_seat_limit,
        "is_active": p.is_active,
        "created_at": p.created_at,
        "updated_at": p.updated_at
    } for p in products]


@api.get("/products/{product_id}", response=ProductSchema, auth=brand_auth, tags=["Products"])
def get_product(request: HttpRequest, product_id: UUID):
    """Get specific product details."""
    brand = require_brand_auth(request)
    product = get_object_or_404(Product, id=product_id, brand=brand, is_active=True)
    
    return {
        "id": product.id,
        "brand": product.brand.id,
        "brand_name": product.brand.name,
        "name": product.name,
        "slug": product.slug,
        "description": product.description,
        "default_seat_limit": product.default_seat_limit,
        "is_active": product.is_active,
        "created_at": product.created_at,
        "updated_at": product.updated_at
    }


# License Key Management Endpoints (Brand Authenticated)

@api.get("/license-keys", response=List[LicenseKeySchema], auth=brand_auth, tags=["License Keys"])
def list_license_keys(request: HttpRequest, customer_email: str = Query(None)):
    """List license keys for the authenticated brand."""
    brand = require_brand_auth(request)
    queryset = LicenseKey.objects.filter(brand=brand).prefetch_related('licenses__product')
    
    if customer_email:
        queryset = queryset.filter(customer_email=customer_email.lower())
    
    return [{
        "id": lk.id,
        "key": lk.key,
        "customer_email": lk.customer_email,
        "brand": lk.brand.id,
        "brand_name": lk.brand.name,
        "licenses_count": lk.licenses.count(),
        "is_active": lk.is_active,
        "created_at": lk.created_at,
        "updated_at": lk.updated_at
    } for lk in queryset]


@api.get("/license-keys/{key_id}", response=LicenseKeySchema, auth=brand_auth, tags=["License Keys"])
def get_license_key(request: HttpRequest, key_id: UUID):
    """Get specific license key details."""
    brand = require_brand_auth(request)
    license_key = get_object_or_404(
        LicenseKey.objects.prefetch_related('licenses'), 
        id=key_id, 
        brand=brand
    )
    
    return {
        "id": license_key.id,
        "key": license_key.key,
        "customer_email": license_key.customer_email,
        "brand": license_key.brand.id,
        "brand_name": license_key.brand.name,
        "licenses_count": license_key.licenses.count(),
        "is_active": license_key.is_active,
        "created_at": license_key.created_at,
        "updated_at": license_key.updated_at
    }


@api.post("/license-keys", response=LicenseKeySchema, auth=brand_auth, tags=["License Keys"])
def create_license_key(request: HttpRequest, data: LicenseKeyCreateRequest):
    """Create a new license key for the authenticated brand."""
    brand = require_brand_auth(request)
    
    license_key = LicenseKey.objects.create(
        customer_email=data.customer_email,
        brand=brand
    )
    
    # Log the creation
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_CREATED,
        license_key=license_key,
        details={'customer_email': license_key.customer_email},
        request=request
    )
    
    return {
        "id": license_key.id,
        "key": license_key.key,
        "customer_email": license_key.customer_email,
        "brand": license_key.brand.id,
        "brand_name": license_key.brand.name,
        "licenses_count": 0,
        "is_active": license_key.is_active,
        "created_at": license_key.created_at,
        "updated_at": license_key.updated_at
    }


# License Management Endpoints (Brand Authenticated)

@api.get("/licenses", response=List[LicenseSchema], auth=brand_auth, tags=["Licenses"])
def list_licenses(request: HttpRequest):
    """List licenses for the authenticated brand."""
    brand = require_brand_auth(request)
    licenses = License.objects.filter(
        license_key__brand=brand
    ).select_related(
        'license_key', 'product__brand'
    ).prefetch_related('activations')
    
    return [{
        "id": l.id,
        "license_key": l.license_key.id,
        "license_key_string": l.license_key.key,
        "product": l.product.id,
        "product_name": l.product.name,
        "brand_name": l.product.brand.name,
        "customer_email": l.license_key.customer_email,
        "status": l.status,
        "seat_limit": l.seat_limit,
        "expires_at": l.expires_at,
        "is_valid": l.is_valid,
        "is_expired": l.is_expired,
        "active_activations_count": l.active_activations_count,
        "remaining_seats": l.remaining_seats,
        "created_at": l.created_at,
        "updated_at": l.updated_at
    } for l in licenses]


@api.get("/licenses/{license_id}", response=LicenseSchema, auth=brand_auth, tags=["Licenses"])
def get_license(request: HttpRequest, license_id: UUID):
    """Get specific license details."""
    brand = require_brand_auth(request)
    license_obj = get_object_or_404(
        License.objects.select_related('license_key', 'product__brand').prefetch_related('activations'),
        id=license_id,
        license_key__brand=brand
    )
    
    return {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }


@api.post("/licenses/{license_id}/extend", response=LicenseSchema, auth=brand_auth, tags=["Licenses"])
def extend_license(request: HttpRequest, license_id: UUID, data: LicenseExtendRequest):
    """Extend license expiration."""
    brand = require_brand_auth(request)
    license_obj = get_object_or_404(
        License.objects.select_related('license_key', 'product__brand').prefetch_related('activations'),
        id=license_id,
        license_key__brand=brand
    )
    
    old_expires_at = license_obj.expires_at
    license_obj.extend_expiration(data.days)
    
    # Log the extension
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_EXTENDED,
        license_key=license_obj.license_key,
        license=license_obj,
        details={
            'old_expires_at': old_expires_at.isoformat(),
            'new_expires_at': license_obj.expires_at.isoformat(),
            'days_added': data.days
        },
        request=request
    )
    
    return {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }


@api.post("/licenses/{license_id}/suspend", response=LicenseSchema, auth=brand_auth, tags=["Licenses"])
def suspend_license(request: HttpRequest, license_id: UUID):
    """Suspend a license."""
    brand = require_brand_auth(request)
    license_obj = get_object_or_404(
        License.objects.select_related('license_key', 'product__brand').prefetch_related('activations'),
        id=license_id,
        license_key__brand=brand
    )
    
    if license_obj.status == License.Status.SUSPENDED:
        raise HttpError(400, "License is already suspended")
    
    license_obj.suspend()
    
    # Log the suspension
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_SUSPENDED,
        license_key=license_obj.license_key,
        license=license_obj,
        request=request
    )
    
    return {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }


@api.post("/licenses/{license_id}/resume", response=LicenseSchema, auth=brand_auth, tags=["Licenses"])
def resume_license(request: HttpRequest, license_id: UUID):
    """Resume a suspended license."""
    brand = require_brand_auth(request)
    license_obj = get_object_or_404(
        License.objects.select_related('license_key', 'product__brand').prefetch_related('activations'),
        id=license_id,
        license_key__brand=brand
    )
    
    if license_obj.status != License.Status.SUSPENDED:
        raise HttpError(400, "Only suspended licenses can be resumed")
    
    license_obj.resume()
    
    # Log the resumption
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_RESUMED,
        license_key=license_obj.license_key,
        license=license_obj,
        request=request
    )
    
    return {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }


@api.post("/licenses/{license_id}/cancel", response=LicenseSchema, auth=brand_auth, tags=["Licenses"])
def cancel_license(request: HttpRequest, license_id: UUID):
    """Cancel a license."""
    brand = require_brand_auth(request)
    license_obj = get_object_or_404(
        License.objects.select_related('license_key', 'product__brand').prefetch_related('activations'),
        id=license_id,
        license_key__brand=brand
    )
    
    if license_obj.status == License.Status.CANCELLED:
        raise HttpError(400, "License is already cancelled")
    
    license_obj.cancel()
    
    # Log the cancellation
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_CANCELLED,
        license_key=license_obj.license_key,
        license=license_obj,
        request=request
    )
    
    return {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }


# License Provisioning Endpoint (US1)
@api.post("/provision", response=LicenseProvisionResponse, auth=brand_auth, tags=["License Provisioning"])
def provision_licenses(request: HttpRequest, data: LicenseProvisionRequest):
    """Provision licenses for a customer."""
    brand = require_brand_auth(request)
    
    try:
        with transaction.atomic():
            # Create new license key
            license_key = LicenseKey.objects.create(
                customer_email=data.customer_email,
                brand=brand
            )

            # Get products
            products = Product.objects.filter(
                id__in=data.product_ids,
                brand=brand,
                is_active=True
            )

            if len(products) != len(data.product_ids):
                raise HttpError(400, "Some products not found")

            # Calculate expiration date
            expires_at = timezone.now() + timedelta(days=data.expires_in_days)

            # Create licenses
            created_licenses = []
            for product in products:
                seat_limit = data.seat_limits.get(str(product.id), product.default_seat_limit)
                license_obj = License.objects.create(
                    license_key=license_key,
                    product=product,
                    seat_limit=seat_limit,
                    expires_at=expires_at
                )
                created_licenses.append(license_obj)

            # Prepare response
            license_key_data = {
                "id": license_key.id,
                "key": license_key.key,
                "customer_email": license_key.customer_email,
                "brand": license_key.brand.id,
                "brand_name": license_key.brand.name,
                "licenses_count": license_key.licenses.count(),
                "is_active": license_key.is_active,
                "created_at": license_key.created_at,
                "updated_at": license_key.updated_at
            }

            licenses_data = [{
                "id": l.id,
                "license_key": l.license_key.id,
                "license_key_string": l.license_key.key,
                "product": l.product.id,
                "product_name": l.product.name,
                "brand_name": l.product.brand.name,
                "customer_email": l.license_key.customer_email,
                "status": l.status,
                "seat_limit": l.seat_limit,
                "expires_at": l.expires_at,
                "is_valid": l.is_valid,
                "is_expired": l.is_expired,
                "active_activations_count": l.active_activations_count,
                "remaining_seats": l.remaining_seats,
                "created_at": l.created_at,
                "updated_at": l.updated_at
            } for l in created_licenses]

            return {
                'license_key': license_key_data,
                'licenses': licenses_data,
                'created_count': len(created_licenses),
                'message': f'Successfully provisioned {len(created_licenses)} licenses'
            }

    except Exception as e:
        logger.error(f"Error provisioning licenses: {str(e)}", exc_info=True)
        raise HttpError(500, "Internal server error during license provisioning")


# License Validation Endpoint (US4)
@api.post("/validate", response=LicenseValidationResponse, tags=["License Validation"])
def validate_license(request: HttpRequest, data: LicenseValidationRequest):
    """Validate a license key and optionally check specific product access."""
    try:
        # Find license key
        license_key = LicenseKey.objects.select_related('brand').get(
            key=data.license_key,
            is_active=True
        )
    except LicenseKey.DoesNotExist:
        raise HttpError(404, "License key not found or inactive")

    # Get all licenses for this key
    licenses = License.objects.filter(license_key=license_key).select_related('product__brand')
    valid_licenses = [license for license in licenses if license.is_valid]
    
    licenses_data = [{
        "id": l.id,
        "license_key": l.license_key.id,
        "license_key_string": l.license_key.key,
        "product": l.product.id,
        "product_name": l.product.name,
        "brand_name": l.product.brand.name,
        "customer_email": l.license_key.customer_email,
        "status": l.status,
        "seat_limit": l.seat_limit,
        "expires_at": l.expires_at,
        "is_valid": l.is_valid,
        "is_expired": l.is_expired,
        "active_activations_count": l.active_activations_count,
        "remaining_seats": l.remaining_seats,
        "created_at": l.created_at,
        "updated_at": l.updated_at
    } for l in licenses]
    
    response_data = {
        'is_valid': len(valid_licenses) > 0,
        'license_key': data.license_key,
        'customer_email': license_key.customer_email,
        'licenses': licenses_data,
        'message': 'License key validated successfully'
    }

    return response_data


# License Activation Endpoint (US3)
@api.post("/activate", response=ActivationResponse, tags=["License Activation"])
def activate_license(request: HttpRequest, data: ActivationRequest):
    """Activate a license for a specific instance."""
    try:
        with transaction.atomic():
            # Find license key
            license_key = LicenseKey.objects.select_related('brand').get(
                key=data.license_key, is_active=True
            )

            # Find product license
            license_obj = License.objects.select_related('product').get(
                license_key=license_key,
                product__slug=data.product_slug,
                product__is_active=True
            )

            # Check if license is valid
            if not license_obj.is_valid:
                return {
                    'success': False,
                    'message': f'License is not valid (status: {license_obj.status})'
                }

            # Check for existing activation
            existing_activation = Activation.objects.filter(
                license=license_obj,
                instance_id=data.instance_id,
                is_active=True
            ).first()

            if existing_activation:
                existing_activation.last_seen_at = timezone.now()
                existing_activation.save()

                return {
                    'success': True,
                    'message': 'License already activated for this instance'
                }

            # Check seat availability
            if not license_obj.can_activate():
                return {
                    'success': False,
                    'message': f'No available seats (used: {license_obj.active_activations_count}/{license_obj.seat_limit})'
                }

            # Create new activation
            activation = Activation.objects.create(
                license=license_obj,
                instance_id=data.instance_id,
                instance_type=data.instance_type,
                metadata=data.metadata or {}
            )

            activation_data = {
                "id": activation.id,
                "license": activation.license.id,
                "license_key": activation.license.license_key.key,
                "product_name": activation.license.product.name,
                "brand_name": activation.license.product.brand.name,
                "instance_id": activation.instance_id,
                "instance_type": activation.instance_type,
                "metadata": activation.metadata,
                "is_active": activation.is_active,
                "activated_at": activation.activated_at,
                "last_seen_at": activation.last_seen_at,
                "deactivated_at": activation.deactivated_at
            }

            return {
                'success': True,
                'message': 'License activated successfully',
                'activation': activation_data
            }

    except LicenseKey.DoesNotExist:
        return {'success': False, 'message': 'License key not found or inactive'}
    except License.DoesNotExist:
        return {'success': False, 'message': f'No license found for product {data.product_slug}'}
    except Exception as e:
        logger.error(f"Error activating license: {str(e)}", exc_info=True)
        return {'success': False, 'message': 'Internal server error during license activation'}


# License Deactivation Endpoint (US5)
@api.post("/deactivate", response=DeactivationResponse, tags=["License Deactivation"])
def deactivate_license(request: HttpRequest, data: DeactivationRequest):
    """Deactivate a specific license activation."""
    try:
        activation = Activation.objects.get(
            license__license_key__key=data.license_key,
            instance_id=data.instance_id,
            is_active=True
        )
        activation.deactivate()
        return {'success': True, 'message': 'License deactivated successfully'}
    except Activation.DoesNotExist:
        return {'success': False, 'message': 'Active license activation not found'}
    except Exception as e:
        logger.error(f"Error deactivating license: {str(e)}", exc_info=True)
        return {'success': False, 'message': 'Internal server error during license deactivation'}


# Customer Licenses Endpoint (US6)
@api.get("/customers/licenses", response=CustomerLicensesResponse, auth=brand_auth, tags=["Customer Management"])
def get_customer_licenses(request: HttpRequest, email: str = Query(...)):
    """Get all licenses for a customer email across all brands."""
    brand = require_brand_auth(request)
    email = normalize_email(email)

    license_keys = LicenseKey.objects.filter(customer_email=email, is_active=True).select_related('brand')
    all_licenses = License.objects.filter(license_key__customer_email=email).select_related('license_key__brand', 'product')

    licenses_by_brand = {}
    for license_obj in all_licenses:
        brand_name = license_obj.license_key.brand.name
        if brand_name not in licenses_by_brand:
            licenses_by_brand[brand_name] = []
        
        license_data = {
            "id": license_obj.id,
            "license_key": license_obj.license_key.id,
            "license_key_string": license_obj.license_key.key,
            "product": license_obj.product.id,
            "product_name": license_obj.product.name,
            "brand_name": license_obj.product.brand.name,
            "customer_email": license_obj.license_key.customer_email,
            "status": license_obj.status,
            "seat_limit": license_obj.seat_limit,
            "expires_at": license_obj.expires_at,
            "is_valid": license_obj.is_valid,
            "is_expired": license_obj.is_expired,
            "active_activations_count": license_obj.active_activations_count,
            "remaining_seats": license_obj.remaining_seats,
            "created_at": license_obj.created_at,
            "updated_at": license_obj.updated_at
        }
        licenses_by_brand[brand_name].append(license_data)

    license_keys_data = [{
        "id": lk.id,
        "key": lk.key,
        "customer_email": lk.customer_email,
        "brand": lk.brand.id,
        "brand_name": lk.brand.name,
        "licenses_count": lk.licenses.count(),
        "is_active": lk.is_active,
        "created_at": lk.created_at,
        "updated_at": lk.updated_at
    } for lk in license_keys]

    return {
        'customer_email': email,
        'total_licenses': all_licenses.count(),
        'total_license_keys': license_keys.count(),
        'licenses_by_brand': licenses_by_brand,
        'license_keys': license_keys_data
    }


# US2: License Lifecycle Management Endpoints (Brand Authenticated)

@api.put("/licenses/{license_id}/suspend", response=LicenseLifecycleResponse, auth=brand_auth, tags=["License Lifecycle"])
def suspend_license(request: HttpRequest, license_id: UUID, payload: LicenseSuspendRequest):
    """Suspend a license temporarily."""
    brand = require_brand_auth(request)
    
    try:
        license_obj = License.objects.select_related(
            'license_key', 'product', 'product__brand'
        ).get(id=license_id, product__brand=brand)
    except License.DoesNotExist:
        raise HttpError(404, "License not found or access denied")
    
    if license_obj.status == License.Status.SUSPENDED:
        raise HttpError(400, "License is already suspended")
    
    if license_obj.status in [License.Status.CANCELLED, License.Status.EXPIRED]:
        raise HttpError(400, f"Cannot suspend a {license_obj.status} license")
    
    # Suspend the license
    license_obj.suspend()
    
    # Log the action
    details = {"reason": payload.reason} if payload.reason else {}
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_SUSPENDED,
        license_key=license_obj.license_key,
        license=license_obj,
        details=details,
        request=request
    )
    
    logger.info(f"License {license_id} suspended by brand {brand.name}")
    
    # Prepare response data
    license_data = {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }
    
    return {
        "success": True,
        "message": "License suspended successfully",
        "license": license_data,
        "action": "suspended"
    }


@api.put("/licenses/{license_id}/resume", response=LicenseLifecycleResponse, auth=brand_auth, tags=["License Lifecycle"])
def resume_license(request: HttpRequest, license_id: UUID, payload: LicenseResumeRequest):
    """Resume a suspended license."""
    brand = require_brand_auth(request)
    
    try:
        license_obj = License.objects.select_related(
            'license_key', 'product', 'product__brand'
        ).get(id=license_id, product__brand=brand)
    except License.DoesNotExist:
        raise HttpError(404, "License not found or access denied")
    
    if license_obj.status != License.Status.SUSPENDED:
        raise HttpError(400, f"Cannot resume a {license_obj.status} license. Only suspended licenses can be resumed.")
    
    # Resume the license
    license_obj.resume()
    
    # Log the action
    details = {"reason": payload.reason} if payload.reason else {}
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_RESUMED,
        license_key=license_obj.license_key,
        license=license_obj,
        details=details,
        request=request
    )
    
    logger.info(f"License {license_id} resumed by brand {brand.name}")
    
    # Prepare response data
    license_data = {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }
    
    return {
        "success": True,
        "message": "License resumed successfully",
        "license": license_data,
        "action": "resumed"
    }


@api.put("/licenses/{license_id}/cancel", response=LicenseLifecycleResponse, auth=brand_auth, tags=["License Lifecycle"])
def cancel_license(request: HttpRequest, license_id: UUID, payload: LicenseCancelRequest):
    """Cancel a license permanently and deactivate all its activations."""
    brand = require_brand_auth(request)
    
    try:
        license_obj = License.objects.select_related(
            'license_key', 'product', 'product__brand'
        ).get(id=license_id, product__brand=brand)
    except License.DoesNotExist:
        raise HttpError(404, "License not found or access denied")
    
    if license_obj.status == License.Status.CANCELLED:
        raise HttpError(400, "License is already cancelled")
    
    with transaction.atomic():
        # Cancel the license
        license_obj.cancel()
        
        # Deactivate all active activations
        active_activations = license_obj.activations.filter(is_active=True)
        deactivated_count = 0
        for activation in active_activations:
            activation.deactivate()
            deactivated_count += 1
        
        # Log the action
        details = {
            "reason": payload.reason if payload.reason else None,
            "deactivated_activations": deactivated_count
        }
        AuditLog.log_action(
            brand=brand,
            action=AuditLog.Action.LICENSE_CANCELLED,
            license_key=license_obj.license_key,
            license=license_obj,
            details=details,
            request=request
        )
    
    logger.info(f"License {license_id} cancelled by brand {brand.name}, {deactivated_count} activations deactivated")
    
    # Prepare response data
    license_data = {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }
    
    return {
        "success": True,
        "message": f"License cancelled successfully. {deactivated_count} activations were deactivated.",
        "license": license_data,
        "action": "cancelled"
    }


@api.put("/licenses/{license_id}/extend", response=LicenseLifecycleResponse, auth=brand_auth, tags=["License Lifecycle"])
def extend_license(request: HttpRequest, license_id: UUID, payload: LicenseExtendRequest):
    """Extend a license expiration date."""
    brand = require_brand_auth(request)
    
    try:
        license_obj = License.objects.select_related(
            'license_key', 'product', 'product__brand'
        ).get(id=license_id, product__brand=brand)
    except License.DoesNotExist:
        raise HttpError(404, "License not found or access denied")
    
    if license_obj.status == License.Status.CANCELLED:
        raise HttpError(400, "Cannot extend a cancelled license")
    
    # Store old expiration date for logging
    old_expires_at = license_obj.expires_at
    
    # Extend the license
    license_obj.extend_expiration(days=payload.days)
    
    # Log the action
    details = {
        "days_extended": payload.days,
        "old_expires_at": old_expires_at.isoformat(),
        "new_expires_at": license_obj.expires_at.isoformat()
    }
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_EXTENDED,
        license_key=license_obj.license_key,
        license=license_obj,
        details=details,
        request=request
    )
    
    logger.info(f"License {license_id} extended by {payload.days} days by brand {brand.name}")
    
    # Prepare response data
    license_data = {
        "id": license_obj.id,
        "license_key": license_obj.license_key.id,
        "license_key_string": license_obj.license_key.key,
        "product": license_obj.product.id,
        "product_name": license_obj.product.name,
        "brand_name": license_obj.product.brand.name,
        "customer_email": license_obj.license_key.customer_email,
        "status": license_obj.status,
        "seat_limit": license_obj.seat_limit,
        "expires_at": license_obj.expires_at,
        "is_valid": license_obj.is_valid,
        "is_expired": license_obj.is_expired,
        "active_activations_count": license_obj.active_activations_count,
        "remaining_seats": license_obj.remaining_seats,
        "created_at": license_obj.created_at,
        "updated_at": license_obj.updated_at
    }
    
    return {
        "success": True,
        "message": f"License extended by {payload.days} days successfully",
        "license": license_data,
        "action": "extended"
    }


# US5: Seat Deactivation Endpoint (Brand Authenticated)

@api.delete("/activations/{activation_id}", response=DeactivationResponse, auth=brand_auth, tags=["Seat Management"])
def deactivate_seat(request: HttpRequest, activation_id: UUID):
    """Deactivate a specific activation, freeing up a seat."""
    brand = require_brand_auth(request)
    
    try:
        activation = Activation.objects.select_related(
            'license', 'license__license_key', 'license__product', 'license__product__brand'
        ).get(id=activation_id, license__product__brand=brand)
    except Activation.DoesNotExist:
        raise HttpError(404, "Activation not found or access denied")
    
    if not activation.is_active:
        raise HttpError(400, "Activation is already deactivated")
    
    # Deactivate the seat
    activation.deactivate()
    
    # Log the action
    AuditLog.log_action(
        brand=brand,
        action=AuditLog.Action.LICENSE_DEACTIVATED,
        license_key=activation.license.license_key,
        license=activation.license,
        details={
            "activation_id": str(activation.id),
            "instance_id": activation.instance_id,
            "instance_type": activation.instance_type
        },
        request=request
    )
    
    logger.info(f"Activation {activation_id} deactivated by brand {brand.name}")
    
    # Prepare response data
    activation_data = {
        "id": activation.id,
        "license": activation.license.id,
        "license_key": activation.license.license_key.key,
        "product_name": activation.license.product.name,
        "brand_name": activation.license.product.brand.name,
        "instance_id": activation.instance_id,
        "instance_type": activation.instance_type,
        "metadata": activation.metadata,
        "is_active": activation.is_active,
        "activated_at": activation.activated_at,
        "last_seen_at": activation.last_seen_at,
        "deactivated_at": activation.deactivated_at
    }
    
    return {
        "success": True,
        "message": "Seat deactivated successfully",
        "activation": activation_data
    }