"""
Pydantic schemas for the Django Ninja license service API.
These schemas replace Django REST Framework serializers and provide
automatic validation and documentation generation.
"""
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, validator
from ninja import Schema


class BrandSchema(Schema):
    """Schema for Brand model responses."""
    id: UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductSchema(Schema):
    """Schema for Product model responses."""
    id: UUID
    brand: UUID
    brand_name: str
    name: str
    slug: str
    description: str
    default_seat_limit: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LicenseKeySchema(Schema):
    """Schema for LicenseKey model responses."""
    id: UUID
    key: str
    customer_email: EmailStr
    brand: UUID
    brand_name: str
    licenses_count: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LicenseSchema(Schema):
    """Schema for License model responses."""
    id: UUID
    license_key: UUID
    license_key_string: str
    product: UUID
    product_name: str
    brand_name: str
    customer_email: EmailStr
    status: str
    seat_limit: int
    expires_at: datetime
    is_valid: bool
    is_expired: bool
    active_activations_count: int
    remaining_seats: int
    created_at: datetime
    updated_at: datetime


class ActivationSchema(Schema):
    """Schema for Activation model responses."""
    id: UUID
    license: UUID
    license_key: str
    product_name: str
    brand_name: str
    instance_id: str
    instance_type: str
    metadata: Optional[Dict[str, Any]] = {}
    is_active: bool
    activated_at: datetime
    last_seen_at: datetime
    deactivated_at: Optional[datetime] = None


class AuditLogSchema(Schema):
    """Schema for AuditLog model responses."""
    id: UUID
    brand: UUID
    brand_name: str
    license_key: Optional[UUID] = None
    license_key_string: Optional[str] = None
    license: Optional[UUID] = None
    action: str
    details: Dict[str, Any]
    ip_address: Optional[str] = None
    user_agent: str
    timestamp: datetime


# Input Schemas for API requests

class LicenseProvisionRequest(Schema):
    """Schema for license provisioning requests."""
    customer_email: EmailStr
    product_ids: List[UUID] = Field(..., min_items=1)
    license_key_id: Optional[UUID] = None
    seat_limits: Optional[Dict[str, int]] = {}
    expires_in_days: int = Field(default=365, ge=1, le=3650)

    @validator('customer_email')
    def validate_email(cls, v):
        return v.lower()


class LicenseValidationRequest(Schema):
    """Schema for license validation requests."""
    license_key: str = Field(..., min_length=1)
    product_slug: Optional[str] = None
    instance_id: Optional[str] = None
    instance_type: str = "site"

    @validator('license_key')
    def validate_license_key(cls, v):
        return v.strip()


class ActivationRequest(Schema):
    """Schema for license activation requests."""
    license_key: str = Field(..., min_length=1)
    product_slug: str = Field(..., min_length=1)
    instance_id: str = Field(..., min_length=1)
    instance_type: str = "site"
    metadata: Optional[Dict[str, Any]] = {}

    @validator('instance_id')
    def validate_instance_id(cls, v):
        return v.strip()


class DeactivationRequest(Schema):
    """Schema for license deactivation requests."""
    license_key: str = Field(..., min_length=1)
    instance_id: str = Field(..., min_length=1)

    @validator('instance_id')
    def validate_instance_id(cls, v):
        return v.strip()


class LicenseExtendRequest(Schema):
    """Schema for license extension requests."""
    days: int = Field(default=365, ge=1, le=3650)


class LicenseSuspendRequest(Schema):
    """Schema for license suspension requests."""
    reason: Optional[str] = None


class LicenseResumeRequest(Schema):
    """Schema for license resume requests."""
    reason: Optional[str] = None


class LicenseCancelRequest(Schema):
    """Schema for license cancellation requests."""
    reason: Optional[str] = None


class BrandCreateRequest(Schema):
    """Schema for brand creation requests."""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)

    @validator('slug')
    def validate_slug(cls, v):
        if not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError("Slug must contain only letters, numbers, hyphens, and underscores")
        return v


class ProductCreateRequest(Schema):
    """Schema for product creation requests."""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)
    description: str = ""
    default_seat_limit: int = Field(default=1, ge=1, le=1000)

    @validator('slug')
    def validate_slug(cls, v):
        if not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError("Slug must contain only letters, numbers, hyphens, and underscores")
        return v


class LicenseKeyCreateRequest(Schema):
    """Schema for license key creation requests."""
    customer_email: EmailStr

    @validator('customer_email')
    def validate_email(cls, v):
        return v.lower()


class LicenseCreateRequest(Schema):
    """Schema for license creation requests."""
    license_key: UUID
    product: UUID
    seat_limit: Optional[int] = None
    expires_at: datetime

    @validator('expires_at')
    def validate_expiration(cls, v):
        if v <= datetime.utcnow():
            raise ValueError("Expiration date must be in the future")
        return v


# Response Schemas

class LicenseProvisionResponse(Schema):
    """Schema for license provisioning responses."""
    license_key: LicenseKeySchema
    licenses: List[LicenseSchema]
    created_count: int
    message: str


class LicenseValidationResponse(Schema):
    """Schema for license validation responses."""
    is_valid: bool
    license_key: str
    customer_email: EmailStr
    licenses: List[LicenseSchema]
    message: str
    product_license: Optional[LicenseSchema] = None
    can_activate: Optional[bool] = None
    activation: Optional[ActivationSchema] = None


class ActivationResponse(Schema):
    """Schema for license activation responses."""
    success: bool
    message: str
    activation: Optional[ActivationSchema] = None


class DeactivationResponse(Schema):
    """Schema for license deactivation responses."""
    success: bool
    message: str
    activation: Optional[ActivationSchema] = None


class LicenseLifecycleResponse(Schema):
    """Schema for license lifecycle operation responses."""
    success: bool
    message: str
    license: LicenseSchema
    action: str


class CustomerLicensesResponse(Schema):
    """Schema for customer license lookup responses."""
    customer_email: EmailStr
    total_licenses: int
    total_license_keys: int
    licenses_by_brand: Dict[str, List[LicenseSchema]]
    license_keys: List[LicenseKeySchema]


class ErrorResponse(Schema):
    """Schema for error responses."""
    error: bool
    message: str
    details: Optional[Dict[str, Any]] = None
    status_code: int


class SuccessResponse(Schema):
    """Schema for success responses."""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


class HealthResponse(Schema):
    """Schema for health check responses."""
    status: str
    service: str
    version: str


class ApiRootResponse(Schema):
    """Schema for API root responses."""
    service: str
    version: str
    endpoints: Dict[str, str]
    documentation: str