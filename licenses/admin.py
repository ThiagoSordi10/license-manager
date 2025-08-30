"""
Django admin configuration for the license service.
This module configures the Django admin interface for managing
licenses, brands, products, and related models.
"""
from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
from .models import Brand, Product, LicenseKey, License, Activation, AuditLog


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    """Admin interface for Brand model."""
    list_display = ['name', 'slug', 'is_active', 'products_count', 'license_keys_count', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'slug']
    readonly_fields = ['id', 'api_key', 'created_at', 'updated_at']
    prepopulated_fields = {'slug': ('name',)}
    
    fieldsets = (
        (None, {
            'fields': ('name', 'slug', 'is_active')
        }),
        ('Authentication', {
            'fields': ('api_key',),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def products_count(self, obj):
        """Display count of products for this brand."""
        count = obj.products.count()
        url = reverse('admin:licenses_product_changelist') + f'?brand__id__exact={obj.id}'
        return format_html('<a href="{}">{} products</a>', url, count)
    products_count.short_description = 'Products'

    def license_keys_count(self, obj):
        """Display count of license keys for this brand."""
        count = obj.license_keys.count()
        url = reverse('admin:licenses_licensekey_changelist') + f'?brand__id__exact={obj.id}'
        return format_html('<a href="{}">{} keys</a>', url, count)
    license_keys_count.short_description = 'License Keys'


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Admin interface for Product model."""
    list_display = ['name', 'brand', 'slug', 'default_seat_limit', 'is_active', 'licenses_count', 'created_at']
    list_filter = ['brand', 'is_active', 'created_at']
    search_fields = ['name', 'slug', 'brand__name']
    readonly_fields = ['id', 'created_at', 'updated_at']
    prepopulated_fields = {'slug': ('name',)}
    
    fieldsets = (
        (None, {
            'fields': ('brand', 'name', 'slug', 'description', 'default_seat_limit', 'is_active')
        }),
        ('Metadata', {
            'fields': ('id', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def licenses_count(self, obj):
        """Display count of licenses for this product."""
        count = obj.licenses.count()
        url = reverse('admin:licenses_license_changelist') + f'?product__id__exact={obj.id}'
        return format_html('<a href="{}">{} licenses</a>', url, count)
    licenses_count.short_description = 'Licenses'


@admin.register(LicenseKey)
class LicenseKeyAdmin(admin.ModelAdmin):
    """Admin interface for LicenseKey model."""
    list_display = ['key_display', 'customer_email', 'brand', 'is_active', 'licenses_count', 'created_at']
    list_filter = ['brand', 'is_active', 'created_at']
    search_fields = ['key', 'customer_email', 'brand__name']
    readonly_fields = ['id', 'key', 'created_at', 'updated_at']
    
    fieldsets = (
        (None, {
            'fields': ('brand', 'customer_email', 'is_active')
        }),
        ('License Key', {
            'fields': ('key',),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def key_display(self, obj):
        """Display truncated license key."""
        return f"{obj.key[:8]}...{obj.key[-4:]}" if obj.key else "No key"
    key_display.short_description = 'License Key'

    def licenses_count(self, obj):
        """Display count of licenses for this key."""
        count = obj.licenses.count()
        url = reverse('admin:licenses_license_changelist') + f'?license_key__id__exact={obj.id}'
        return format_html('<a href="{}">{} licenses</a>', url, count)
    licenses_count.short_description = 'Licenses'


@admin.register(License)
class LicenseAdmin(admin.ModelAdmin):
    """Admin interface for License model."""
    list_display = [
        'license_display', 'product', 'customer_email', 'status', 'seat_limit',
        'active_activations_count', 'expires_at', 'is_valid_display'
    ]
    list_filter = ['status', 'product__brand', 'product', 'expires_at', 'created_at']
    search_fields = [
        'license_key__key', 'license_key__customer_email',
        'product__name', 'product__brand__name'
    ]
    readonly_fields = [
        'id', 'is_valid_display', 'is_expired_display', 'active_activations_count',
        'remaining_seats', 'created_at', 'updated_at'
    ]
    
    fieldsets = (
        (None, {
            'fields': ('license_key', 'product', 'status', 'seat_limit', 'expires_at')
        }),
        ('Status Information', {
            'fields': ('is_valid_display', 'is_expired_display', 'active_activations_count', 'remaining_seats'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def license_display(self, obj):
        """Display license with truncated key."""
        key = obj.license_key.key
        return f"{key[:8]}...{key[-4:]}"
    license_display.short_description = 'License Key'

    def customer_email(self, obj):
        """Display customer email from license key."""
        return obj.license_key.customer_email
    customer_email.short_description = 'Customer Email'

    def is_valid_display(self, obj):
        """Display license validity status with color coding."""
        if obj.is_valid:
            return format_html('<span style="color: green;">✓ Valid</span>')
        else:
            return format_html('<span style="color: red;">✗ Invalid</span>')
    is_valid_display.short_description = 'Is Valid'

    def is_expired_display(self, obj):
        """Display expiration status with color coding."""
        if obj.is_expired:
            return format_html('<span style="color: red;">✗ Expired</span>')
        else:
            return format_html('<span style="color: green;">✓ Active</span>')
    is_expired_display.short_description = 'Expiration Status'

    def active_activations_count(self, obj):
        """Display count of active activations."""
        count = obj.active_activations_count
        total = obj.seat_limit
        url = reverse('admin:licenses_activation_changelist') + f'?license__id__exact={obj.id}'
        return format_html('<a href="{}">{}/{}</a>', url, count, total)
    active_activations_count.short_description = 'Active/Total Seats'

    def remaining_seats(self, obj):
        """Display remaining seats."""
        return obj.remaining_seats
    remaining_seats.short_description = 'Remaining Seats'


@admin.register(Activation)
class ActivationAdmin(admin.ModelAdmin):
    """Admin interface for Activation model."""
    list_display = [
        'activation_display', 'license_product', 'instance_id', 'instance_type',
        'is_active', 'activated_at', 'last_seen_at'
    ]
    list_filter = ['is_active', 'instance_type', 'activated_at', 'license__product__brand']
    search_fields = [
        'instance_id', 'license__license_key__key',
        'license__product__name', 'license__license_key__customer_email'
    ]
    readonly_fields = ['id', 'activated_at', 'last_seen_at', 'deactivated_at']
    
    fieldsets = (
        (None, {
            'fields': ('license', 'instance_id', 'instance_type', 'is_active')
        }),
        ('Metadata', {
            'fields': ('metadata',)
        }),
        ('Timestamps', {
            'fields': ('activated_at', 'last_seen_at', 'deactivated_at'),
            'classes': ('collapse',)
        }),
        ('System', {
            'fields': ('id',),
            'classes': ('collapse',)
        }),
    )

    def activation_display(self, obj):
        """Display activation with truncated license key."""
        key = obj.license.license_key.key
        return f"{key[:8]}...{key[-4:]}"
    activation_display.short_description = 'License Key'

    def license_product(self, obj):
        """Display product name for the license."""
        return obj.license.product.name
    license_product.short_description = 'Product'


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Admin interface for AuditLog model."""
    list_display = ['timestamp', 'brand', 'action', 'license_key_display', 'ip_address']
    list_filter = ['action', 'brand', 'timestamp']
    search_fields = [
        'license_key__key', 'license_key__customer_email',
        'brand__name', 'ip_address'
    ]
    readonly_fields = [
        'id', 'brand', 'license_key', 'license', 'action',
        'details', 'ip_address', 'user_agent', 'timestamp'
    ]
    
    fieldsets = (
        (None, {
            'fields': ('brand', 'action', 'license_key', 'license')
        }),
        ('Request Information', {
            'fields': ('ip_address', 'user_agent')
        }),
        ('Details', {
            'fields': ('details',)
        }),
        ('Metadata', {
            'fields': ('id', 'timestamp'),
            'classes': ('collapse',)
        }),
    )

    def license_key_display(self, obj):
        """Display license key if available."""
        if obj.license_key:
            key = obj.license_key.key
            return f"{key[:8]}...{key[-4:]}"
        return "N/A"
    license_key_display.short_description = 'License Key'

    def has_add_permission(self, request):
        """Audit logs should not be manually created."""
        return False

    def has_change_permission(self, request, obj=None):
        """Audit logs should not be modified."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Audit logs should not be deleted."""
        return False
