"""
Django models for the centralized license service.
This module defines the database schema for multi-tenant license management,
including brands, products, licenses, license keys, and activations.
"""
import uuid
import secrets
from django.db import models
from django.core.validators import EmailValidator
from django.utils import timezone
from datetime import timedelta


class Brand(models.Model):
    """
    Represents a brand within the group.one ecosystem (e.g., WP Rocket, RankMath).
    Each brand can have multiple products and manages their own user/payment systems.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, help_text="Brand name (e.g., 'WP Rocket')")
    slug = models.SlugField(max_length=100, unique=True, help_text="URL-friendly brand identifier")
    api_key = models.CharField(max_length=64, unique=True, help_text="API key for brand authentication")
    is_active = models.BooleanField(default=True, help_text="Whether this brand is currently active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'brands'
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """Generate API key on creation if not provided."""
        if not self.api_key:
            self.api_key = secrets.token_urlsafe(48)
        super().save(*args, **kwargs)


class Product(models.Model):
    """
    Represents a product within a brand (e.g., RankMath Core, Content AI, WP Rocket).
    Products are what users actually get licenses for.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=100, help_text="Product name (e.g., 'RankMath Core')")
    slug = models.SlugField(max_length=100, help_text="URL-friendly product identifier")
    description = models.TextField(blank=True, help_text="Product description")
    default_seat_limit = models.PositiveIntegerField(
        default=1, 
        help_text="Default number of seats/activations allowed"
    )
    is_active = models.BooleanField(default=True, help_text="Whether this product is currently active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products'
        unique_together = [['brand', 'slug']]
        ordering = ['brand__name', 'name']

    def __str__(self):
        return f"{self.brand.name} - {self.name}"


class LicenseKey(models.Model):
    """
    Represents a license key that can be associated with multiple licenses.
    This is what end users receive and use to activate their products.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.CharField(max_length=64, unique=True, help_text="The actual license key string")
    customer_email = models.EmailField(
        validators=[EmailValidator()],
        help_text="Customer email associated with this license key"
    )
    brand = models.ForeignKey(
        Brand, 
        on_delete=models.CASCADE, 
        related_name='license_keys',
        help_text="Primary brand that owns this license key"
    )
    is_active = models.BooleanField(default=True, help_text="Whether this license key is active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'license_keys'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['customer_email']),
            models.Index(fields=['brand', 'customer_email']),
        ]

    def __str__(self):
        return f"Key {self.key[:8]}... for {self.customer_email}"

    def save(self, *args, **kwargs):
        """Generate license key on creation if not provided."""
        if not self.key:
            self.key = self._generate_license_key()
        super().save(*args, **kwargs)

    def _generate_license_key(self):
        """
        Generate a unique license key.
        Format: XXXX-XXXX-XXXX-XXXX where X is alphanumeric.
        """
        import string
        import random
        
        chars = string.ascii_uppercase + string.digits
        while True:
            key_parts = []
            for _ in range(4):
                part = ''.join(random.choice(chars) for _ in range(4))
                key_parts.append(part)
            key = '-'.join(key_parts)
            
            # Ensure uniqueness
            if not LicenseKey.objects.filter(key=key).exists():
                return key


class License(models.Model):
    """
    Represents a license for a specific product associated with a license key.
    Each license has its own lifecycle (status, expiration) and seat limits.
    """
    
    class Status(models.TextChoices):
        VALID = 'valid', 'Valid'
        SUSPENDED = 'suspended', 'Suspended'
        CANCELLED = 'cancelled', 'Cancelled'
        EXPIRED = 'expired', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    license_key = models.ForeignKey(
        LicenseKey, 
        on_delete=models.CASCADE, 
        related_name='licenses',
        help_text="License key this license is associated with"
    )
    product = models.ForeignKey(
        Product, 
        on_delete=models.CASCADE, 
        related_name='licenses',
        help_text="Product this license grants access to"
    )
    status = models.CharField(
        max_length=20, 
        choices=Status.choices, 
        default=Status.VALID,
        help_text="Current status of the license"
    )
    seat_limit = models.PositiveIntegerField(
        help_text="Maximum number of concurrent activations allowed"
    )
    expires_at = models.DateTimeField(help_text="When this license expires")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'licenses'
        unique_together = [['license_key', 'product']]
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self):
        return f"License for {self.product.name} - Key {self.license_key.key[:8]}..."

    def save(self, *args, **kwargs):
        """Set default seat limit from product if not provided."""
        if not self.seat_limit:
            self.seat_limit = self.product.default_seat_limit
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        """Check if the license has expired."""
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        """Check if the license is currently valid and usable."""
        return (
            self.status == self.Status.VALID and 
            not self.is_expired and 
            self.license_key.is_active and 
            self.product.is_active and
            self.product.brand.is_active
        )

    @property
    def active_activations_count(self):
        """Get the count of currently active activations."""
        return self.activations.filter(is_active=True).count()

    @property
    def remaining_seats(self):
        """Calculate remaining available seats."""
        return max(0, self.seat_limit - self.active_activations_count)

    def can_activate(self):
        """Check if this license can be activated (has available seats and is valid)."""
        return self.is_valid and self.remaining_seats > 0

    def extend_expiration(self, days=365):
        """
        Extend the license expiration date.
        Used for renewals.
        """
        if self.expires_at < timezone.now():
            # If expired, extend from now
            self.expires_at = timezone.now() + timedelta(days=days)
        else:
            # If not expired, extend from current expiration
            self.expires_at += timedelta(days=days)
        self.save()

    def suspend(self):
        """Suspend the license."""
        self.status = self.Status.SUSPENDED
        self.save()

    def resume(self):
        """Resume a suspended license."""
        if self.status == self.Status.SUSPENDED:
            self.status = self.Status.VALID
            self.save()

    def cancel(self):
        """Cancel the license permanently."""
        self.status = self.Status.CANCELLED
        self.save()


class Activation(models.Model):
    """
    Represents an activation of a license on a specific instance.
    Tracks where licenses are being used and manages seat consumption.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    license = models.ForeignKey(
        License, 
        on_delete=models.CASCADE, 
        related_name='activations',
        help_text="License that was activated"
    )
    instance_id = models.CharField(
        max_length=255, 
        help_text="Unique identifier for the instance (site URL, host, machine ID)"
    )
    instance_type = models.CharField(
        max_length=50,
        default='site',
        help_text="Type of instance (site, host, machine, etc.)"
    )
    metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text="Additional metadata about the activation"
    )
    is_active = models.BooleanField(default=True, help_text="Whether this activation is currently active")
    activated_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True, help_text="Last time this activation was verified")
    deactivated_at = models.DateTimeField(null=True, blank=True, help_text="When this activation was deactivated")

    class Meta:
        db_table = 'activations'
        unique_together = [['license', 'instance_id']]
        ordering = ['-activated_at']
        indexes = [
            models.Index(fields=['instance_id']),
            models.Index(fields=['is_active']),
            models.Index(fields=['last_seen_at']),
        ]

    def __str__(self):
        return f"Activation of {self.license.product.name} on {self.instance_id}"

    def deactivate(self):
        """Deactivate this activation, freeing up a seat."""
        self.is_active = False
        self.deactivated_at = timezone.now()
        self.save()

    def reactivate(self):
        """Reactivate this activation if the license allows it."""
        if self.license.can_activate() or not self.is_active:
            self.is_active = True
            self.deactivated_at = None
            self.last_seen_at = timezone.now()
            self.save()
            return True
        return False


class AuditLog(models.Model):
    """
    Audit log for tracking important license-related events.
    Provides observability and compliance tracking.
    """
    
    class Action(models.TextChoices):
        LICENSE_CREATED = 'license_created', 'License Created'
        LICENSE_ACTIVATED = 'license_activated', 'License Activated'
        LICENSE_DEACTIVATED = 'license_deactivated', 'License Deactivated'
        LICENSE_SUSPENDED = 'license_suspended', 'License Suspended'
        LICENSE_RESUMED = 'license_resumed', 'License Resumed'
        LICENSE_CANCELLED = 'license_cancelled', 'License Cancelled'
        LICENSE_EXTENDED = 'license_extended', 'License Extended'
        LICENSE_VALIDATED = 'license_validated', 'License Validated'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name='audit_logs')
    license_key = models.ForeignKey(
        LicenseKey, 
        on_delete=models.CASCADE, 
        related_name='audit_logs',
        null=True, 
        blank=True
    )
    license = models.ForeignKey(
        License, 
        on_delete=models.CASCADE, 
        related_name='audit_logs',
        null=True, 
        blank=True
    )
    action = models.CharField(max_length=50, choices=Action.choices)
    details = models.JSONField(default=dict, help_text="Additional details about the action")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['brand', 'timestamp']),
            models.Index(fields=['action', 'timestamp']),
        ]

    def __str__(self):
        return f"{self.action} - {self.brand.name} at {self.timestamp}"

    @classmethod
    def log_action(cls, brand, action, license_key=None, license=None, details=None, request=None):
        """
        Helper method to create audit log entries.
        
        Args:
            brand: Brand instance
            action: Action type from Action choices
            license_key: Optional LicenseKey instance
            license: Optional License instance
            details: Optional dict with additional details
            request: Optional Django request object for IP/user agent
        """
        audit_data = {
            'brand': brand,
            'action': action,
            'license_key': license_key,
            'license': license,
            'details': details or {},
        }
        
        if request:
            audit_data['ip_address'] = cls._get_client_ip(request)
            audit_data['user_agent'] = request.META.get('HTTP_USER_AGENT', '')
        
        return cls.objects.create(**audit_data)

    @staticmethod
    def _get_client_ip(request):
        """Extract client IP address from request."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
