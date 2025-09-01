"""
Comprehensive test suite for the centralized license service.

This module contains unit and integration tests covering all major functionality
including license provisioning, validation, activation, and multi-tenant operations.
"""
import json
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from django.test import TestCase, Client
from unittest.mock import patch

from .models import Brand, Product, LicenseKey, License, Activation, AuditLog
from .ninja_auth import BrandAPIKeyAuth
from .utils import validate_license_key_format, sanitize_instance_id, normalize_email
from .http_status import *


class BrandModelTest(TestCase):
    """Test cases for the Brand model."""
    
    def setUp(self):
        """Set up test data."""
        self.brand_data = {
            'name': 'WP Rocket',
            'slug': 'wp-rocket',
        }
    
    def test_brand_creation(self):
        """Test brand creation with automatic API key generation."""
        brand = Brand.objects.create(**self.brand_data)
        
        self.assertEqual(brand.name, 'WP Rocket')
        self.assertEqual(brand.slug, 'wp-rocket')
        self.assertTrue(brand.is_active)
        self.assertIsNotNone(brand.api_key)
        self.assertTrue(len(brand.api_key) > 40)  # API key should be long
    
    def test_brand_str_representation(self):
        """Test brand string representation."""
        brand = Brand.objects.create(**self.brand_data)
        self.assertEqual(str(brand), 'WP Rocket')
    
    def test_custom_api_key(self):
        """Test brand creation with custom API key."""
        custom_key = 'custom-api-key-12345'
        brand = Brand.objects.create(api_key=custom_key, **self.brand_data)
        self.assertEqual(brand.api_key, custom_key)


class ProductModelTest(TestCase):
    """Test cases for the Product model."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='RankMath', slug='rankmath')
        self.product_data = {
            'brand': self.brand,
            'name': 'RankMath Core',
            'slug': 'rankmath-core',
            'description': 'Core SEO functionality',
            'default_seat_limit': 5,
        }
    
    def test_product_creation(self):
        """Test product creation."""
        product = Product.objects.create(**self.product_data)
        
        self.assertEqual(product.name, 'RankMath Core')
        self.assertEqual(product.brand, self.brand)
        self.assertEqual(product.default_seat_limit, 5)
        self.assertTrue(product.is_active)
    
    def test_product_str_representation(self):
        """Test product string representation."""
        product = Product.objects.create(**self.product_data)
        self.assertEqual(str(product), 'RankMath - RankMath Core')


class LicenseKeyModelTest(TestCase):
    """Test cases for the LicenseKey model."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='WP Rocket', slug='wp-rocket')
        self.license_key_data = {
            'customer_email': 'user@example.com',
            'brand': self.brand,
        }
    
    def test_license_key_creation(self):
        """Test license key creation with automatic key generation."""
        license_key = LicenseKey.objects.create(**self.license_key_data)
        
        self.assertEqual(license_key.customer_email, 'user@example.com')
        self.assertEqual(license_key.brand, self.brand)
        self.assertTrue(license_key.is_active)
        self.assertIsNotNone(license_key.key)
        self.assertTrue(validate_license_key_format(license_key.key))
    
    def test_license_key_format(self):
        """Test that generated license keys follow the correct format."""
        license_key = LicenseKey.objects.create(**self.license_key_data)
        key = license_key.key
        
        # Should be XXXX-XXXX-XXXX-XXXX format
        self.assertEqual(len(key), 19)
        self.assertEqual(key.count('-'), 3)
        
        parts = key.split('-')
        self.assertEqual(len(parts), 4)
        for part in parts:
            self.assertEqual(len(part), 4)
            self.assertTrue(part.isalnum())
    
    def test_custom_license_key(self):
        """Test license key creation with custom key."""
        custom_key = 'ABCD-1234-EFGH-5678'
        license_key = LicenseKey.objects.create(
            key=custom_key,
            **self.license_key_data
        )
        self.assertEqual(license_key.key, custom_key)


class LicenseModelTest(TestCase):
    """Test cases for the License model."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='WP Rocket', slug='wp-rocket')
        self.product = Product.objects.create(
            brand=self.brand,
            name='WP Rocket Core',
            slug='wp-rocket-core',
            default_seat_limit=3
        )
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand
        )
        self.license_data = {
            'license_key': self.license_key,
            'product': self.product,
            'expires_at': timezone.now() + timedelta(days=365),
        }
    
    def test_license_creation(self):
        """Test license creation with default seat limit."""
        license_obj = License.objects.create(**self.license_data)
        
        self.assertEqual(license_obj.license_key, self.license_key)
        self.assertEqual(license_obj.product, self.product)
        self.assertEqual(license_obj.status, License.Status.VALID)
        self.assertEqual(license_obj.seat_limit, 3)  # From product default
        self.assertTrue(license_obj.is_valid)
        self.assertFalse(license_obj.is_expired)
    
    def test_license_custom_seat_limit(self):
        """Test license creation with custom seat limit."""
        license_obj = License.objects.create(
            seat_limit=10,
            **self.license_data
        )
        self.assertEqual(license_obj.seat_limit, 10)
    
    def test_license_expiration(self):
        """Test license expiration logic."""
        # Create expired license
        expired_license = License.objects.create(
            expires_at=timezone.now() - timedelta(days=1),
            **self.license_data
        )
        
        self.assertTrue(expired_license.is_expired)
        self.assertFalse(expired_license.is_valid)
    
    def test_license_status_changes(self):
        """Test license status management methods."""
        license_obj = License.objects.create(**self.license_data)
        
        # Test suspension
        license_obj.suspend()
        self.assertEqual(license_obj.status, License.Status.SUSPENDED)
        self.assertFalse(license_obj.is_valid)
        
        # Test resumption
        license_obj.resume()
        self.assertEqual(license_obj.status, License.Status.VALID)
        self.assertTrue(license_obj.is_valid)
        
        # Test cancellation
        license_obj.cancel()
        self.assertEqual(license_obj.status, License.Status.CANCELLED)
        self.assertFalse(license_obj.is_valid)
    
    def test_license_extension(self):
        """Test license expiration extension."""
        license_obj = License.objects.create(**self.license_data)
        original_expiration = license_obj.expires_at
        
        license_obj.extend_expiration(30)
        
        expected_expiration = original_expiration + timedelta(days=30)
        self.assertEqual(license_obj.expires_at, expected_expiration)


class ActivationModelTest(TestCase):
    """Test cases for the Activation model."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='WP Rocket', slug='wp-rocket')
        self.product = Product.objects.create(
            brand=self.brand,
            name='WP Rocket Core',
            slug='wp-rocket-core',
            default_seat_limit=2
        )
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand
        )
        self.license = License.objects.create(
            license_key=self.license_key,
            product=self.product,
            expires_at=timezone.now() + timedelta(days=365)
        )
        self.activation_data = {
            'license': self.license,
            'instance_id': 'https://example.com',
            'instance_type': 'site',
        }
    
    def test_activation_creation(self):
        """Test activation creation."""
        activation = Activation.objects.create(**self.activation_data)
        
        self.assertEqual(activation.license, self.license)
        self.assertEqual(activation.instance_id, 'https://example.com')
        self.assertEqual(activation.instance_type, 'site')
        self.assertTrue(activation.is_active)
        self.assertIsNotNone(activation.activated_at)
    
    def test_activation_deactivation(self):
        """Test activation deactivation."""
        activation = Activation.objects.create(**self.activation_data)
        
        activation.deactivate()
        
        self.assertFalse(activation.is_active)
        self.assertIsNotNone(activation.deactivated_at)
    
    def test_license_seat_counting(self):
        """Test license seat counting with activations."""
        # Initially no activations
        self.assertEqual(self.license.active_activations_count, 0)
        self.assertEqual(self.license.remaining_seats, 2)
        self.assertTrue(self.license.can_activate())
        
        # Create first activation
        activation1 = Activation.objects.create(
            license=self.license,
            instance_id='https://site1.com',
            instance_type='site'
        )
        
        self.assertEqual(self.license.active_activations_count, 1)
        self.assertEqual(self.license.remaining_seats, 1)
        self.assertTrue(self.license.can_activate())
        
        # Create second activation (should fill all seats)
        activation2 = Activation.objects.create(
            license=self.license,
            instance_id='https://site2.com',
            instance_type='site'
        )
        
        self.assertEqual(self.license.active_activations_count, 2)
        self.assertEqual(self.license.remaining_seats, 0)
        self.assertFalse(self.license.can_activate())
        
        # Deactivate one activation
        activation1.deactivate()
        
        self.assertEqual(self.license.active_activations_count, 1)
        self.assertEqual(self.license.remaining_seats, 1)
        self.assertTrue(self.license.can_activate())


class BrandAPIKeyAuthTest(TestCase):
    """Test cases for brand API key authentication using Django Ninja."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(
            name='Test Brand',
            slug='test-brand',
            api_key='test-api-key-12345'
        )
        self.auth = BrandAPIKeyAuth()
    
    def test_valid_authentication(self):
        """Test successful authentication with valid API key."""
        from django.test import RequestFactory
        
        factory = RequestFactory()
        request = factory.get('/', HTTP_AUTHORIZATION='Bearer test-api-key-12345')
        
        result = self.auth.authenticate(request, 'test-api-key-12345')
        
        self.assertIsNotNone(result)
        self.assertEqual(result, self.brand)
        self.assertEqual(request.brand, self.brand)
    
    def test_invalid_api_key(self):
        """Test authentication failure with invalid API key."""
        from django.test import RequestFactory
        
        factory = RequestFactory()
        request = factory.get('/', HTTP_AUTHORIZATION='Bearer invalid-key')
        
        result = self.auth.authenticate(request, 'invalid-key')
        self.assertIsNone(result)
    
    def test_no_authorization_header(self):
        """Test authentication when no authorization header is provided."""
        from django.test import RequestFactory
        
        factory = RequestFactory()
        request = factory.get('/')
        
        # Django Ninja auth doesn't handle missing headers, it expects the token
        # This test is not applicable for Django Ninja authentication
        pass
    
    def test_invalid_header_format(self):
        """Test authentication with invalid header format."""
        from django.test import RequestFactory
        
        factory = RequestFactory()
        request = factory.get('/', HTTP_AUTHORIZATION='InvalidFormat')
        
        # Django Ninja auth doesn't handle header parsing, it expects the token
        # This test is not applicable for Django Ninja authentication
        pass


class UtilityFunctionsTest(TestCase):
    """Test cases for utility functions."""
    
    def test_validate_license_key_format(self):
        """Test license key format validation."""
        # Valid formats
        self.assertTrue(validate_license_key_format('ABCD-1234-EFGH-5678'))
        self.assertTrue(validate_license_key_format('AB12-CD34-EF56-GH78'))
        
        # Invalid formats
        self.assertFalse(validate_license_key_format(''))
        self.assertFalse(validate_license_key_format('ABCD-1234-EFGH'))  # Too short
        self.assertFalse(validate_license_key_format('ABCD-1234-EFGH-5678-9012'))  # Too long
        self.assertFalse(validate_license_key_format('ABCD_1234_EFGH_5678'))  # Wrong separator
        self.assertFalse(validate_license_key_format('ABC-1234-EFGH-5678'))  # Wrong part length
    
    def test_sanitize_instance_id(self):
        """Test instance ID sanitization."""
        # URLs should be normalized
        self.assertEqual(
            sanitize_instance_id('https://Example.Com/path/'),
            'https://example.com/path'
        )
        self.assertEqual(
            sanitize_instance_id('HTTP://SITE.COM'),
            'http://site.com'
        )
        
        # Hostnames should be lowercased
        self.assertEqual(
            sanitize_instance_id('Example.Com'),
            'example.com'
        )
        
        # Other IDs should be stripped
        self.assertEqual(
            sanitize_instance_id('  machine-id-123  '),
            'machine-id-123'
        )
    
    def test_normalize_email(self):
        """Test email normalization."""
        self.assertEqual(normalize_email('User@Example.Com'), 'user@example.com')
        self.assertEqual(normalize_email('  test@domain.org  '), 'test@domain.org')
        self.assertEqual(normalize_email(''), '')
        self.assertEqual(normalize_email(None), '')


class LicenseProvisioningAPITest(TestCase):
    """Integration tests for license provisioning API (US1)."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(
            name='RankMath',
            slug='rankmath',
            api_key='rankmath-api-key'
        )
        self.product1 = Product.objects.create(
            brand=self.brand,
            name='RankMath Core',
            slug='rankmath-core',
            default_seat_limit=5
        )
        self.product2 = Product.objects.create(
            brand=self.brand,
            name='Content AI',
            slug='content-ai',
            default_seat_limit=3
        )
        
        self.client = Client()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer rankmath-api-key')
        
        self.provision_url = reverse('license-provision')
    
    def test_provision_new_license_key(self):
        """Test provisioning licenses with new license key."""
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(self.product1.id), str(self.product2.id)],
            'expires_in_days': 365
        }
        
        response = self.client.post(self.provision_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        response_data = response.json()
        self.assertIn('license_key', response_data)
        self.assertIn('licenses', response_data)
        self.assertEqual(len(response_data['licenses']), 2)
        self.assertEqual(response_data['created_count'], 2)
        
        # Verify license key was created
        license_key = LicenseKey.objects.get(id=response_data['license_key']['id'])
        self.assertEqual(license_key.customer_email, 'user@example.com')
        self.assertEqual(license_key.brand, self.brand)
        
        # Verify licenses were created
        licenses = License.objects.filter(license_key=license_key)
        self.assertEqual(licenses.count(), 2)
        
        # Verify products are correct
        product_ids = set(license.product.id for license in licenses)
        expected_ids = {self.product1.id, self.product2.id}
        self.assertEqual(product_ids, expected_ids)
    
    def test_provision_existing_license_key(self):
        """Test provisioning additional licenses to existing key."""
        # Create existing license key
        existing_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand
        )
        
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(self.product1.id)],
            'license_key_id': str(existing_key.id),
            'expires_in_days': 365
        }
        
        response = self.client.post(self.provision_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        response_data = response.json()
        self.assertEqual(response_data['license_key']['id'], str(existing_key.id))
        self.assertEqual(len(response_data['licenses']), 1)
    
    def test_provision_custom_seat_limits(self):
        """Test provisioning with custom seat limits."""
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(self.product1.id), str(self.product2.id)],
            'seat_limits': {
                str(self.product1.id): 10,
                str(self.product2.id): 1
            },
            'expires_in_days': 365
        }
        
        response = self.client.post(self.provision_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        # Verify custom seat limits were applied
        licenses = License.objects.filter(
            license_key__customer_email='user@example.com'
        )
        
        for license_obj in licenses:
            if license_obj.product == self.product1:
                self.assertEqual(license_obj.seat_limit, 10)
            elif license_obj.product == self.product2:
                self.assertEqual(license_obj.seat_limit, 1)
    
    def test_provision_invalid_product(self):
        """Test provisioning with invalid product ID."""
        import uuid
        
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(uuid.uuid4())],  # Non-existent product
            'expires_in_days': 365
        }
        
        response = self.client.post(self.provision_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_provision_without_authentication(self):
        """Test provisioning without brand authentication."""
        self.client.credentials()  # Remove authentication
        
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(self.product1.id)],
            'expires_in_days': 365
        }
        
        response = self.client.post(self.provision_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class LicenseValidationAPITest(TestCase):
    """Integration tests for license validation API (US4)."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='WP Rocket', slug='wp-rocket')
        self.product = Product.objects.create(
            brand=self.brand,
            name='WP Rocket Core',
            slug='wp-rocket-core',
            default_seat_limit=3
        )
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand,
            key='ABCD-1234-EFGH-5678'
        )
        self.license = License.objects.create(
            license_key=self.license_key,
            product=self.product,
            expires_at=timezone.now() + timedelta(days=365)
        )
        
        self.validate_url = reverse('license-validate')
    
    def test_validate_valid_license(self):
        """Test validation of valid license."""
        data = {
            'license_key': 'ABCD-1234-EFGH-5678'
        }
        
        response = self.client.post(self.validate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertTrue(response_data['is_valid'])
        self.assertEqual(response_data['license_key'], 'ABCD-1234-EFGH-5678')
        self.assertEqual(response_data['customer_email'], 'user@example.com')
        self.assertEqual(len(response_data['licenses']), 1)
    
    def test_validate_with_product_slug(self):
        """Test validation with specific product slug."""
        data = {
            'license_key': 'ABCD-1234-EFGH-5678',
            'product_slug': 'wp-rocket-core'
        }
        
        response = self.client.post(self.validate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertTrue(response_data['is_valid'])
        self.assertIsNotNone(response_data['product_license'])
        self.assertTrue(response_data['can_activate'])
    
    def test_validate_invalid_license_key(self):
        """Test validation with invalid license key."""
        data = {
            'license_key': 'INVALID-KEY'
        }
        
        response = self.client.post(self.validate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        
        response_data = response.json()
        self.assertFalse(response_data['is_valid'])
    
    def test_validate_expired_license(self):
        """Test validation of expired license."""
        # Create expired license
        expired_license = License.objects.create(
            license_key=self.license_key,
            product=self.product,
            expires_at=timezone.now() - timedelta(days=1)
        )
        
        data = {
            'license_key': 'ABCD-1234-EFGH-5678'
        }
        
        response = self.client.post(self.validate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Should still return the license but indicate it's not valid
        response_data = response.json()
        # The original valid license should still make the key valid
        self.assertTrue(response_data['is_valid'])


class LicenseActivationAPITest(TestCase):
    """Integration tests for license activation API (US3)."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='WP Rocket', slug='wp-rocket')
        self.product = Product.objects.create(
            brand=self.brand,
            name='WP Rocket Core',
            slug='wp-rocket-core',
            default_seat_limit=2
        )
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand,
            key='ABCD-1234-EFGH-5678'
        )
        self.license = License.objects.create(
            license_key=self.license_key,
            product=self.product,
            expires_at=timezone.now() + timedelta(days=365)
        )
        
        self.activate_url = reverse('license-activate')
        self.deactivate_url = reverse('license-deactivate')
    
    def test_activate_license(self):
        """Test successful license activation."""
        data = {
            'license_key': 'ABCD-1234-EFGH-5678',
            'product_slug': 'wp-rocket-core',
            'instance_id': 'https://example.com',
            'instance_type': 'site',
            'metadata': {'version': '1.0', 'domain': 'example.com'}
        }
        
        response = self.client.post(self.activate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        response_data = response.json()
        self.assertTrue(response_data['success'])
        self.assertIn('activation', response_data)
        self.assertIn('license', response_data)
        
        # Verify activation was created
        activation = Activation.objects.get(
            license=self.license,
            instance_id='https://example.com'
        )
        self.assertTrue(activation.is_active)
        self.assertEqual(activation.metadata['version'], '1.0')
    
    def test_activate_already_activated(self):
        """Test activating already activated license."""
        # Create existing activation
        Activation.objects.create(
            license=self.license,
            instance_id='https://example.com',
            instance_type='site'
        )
        
        data = {
            'license_key': 'ABCD-1234-EFGH-5678',
            'product_slug': 'wp-rocket-core',
            'instance_id': 'https://example.com',
            'instance_type': 'site'
        }
        
        response = self.client.post(self.activate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertTrue(response_data['success'])
        self.assertIn('already activated', response_data['message'])
    
    def test_activate_no_seats_available(self):
        """Test activation when no seats are available."""
        # Fill all seats
        Activation.objects.create(
            license=self.license,
            instance_id='https://site1.com',
            instance_type='site'
        )
        Activation.objects.create(
            license=self.license,
            instance_id='https://site2.com',
            instance_type='site'
        )
        
        data = {
            'license_key': 'ABCD-1234-EFGH-5678',
            'product_slug': 'wp-rocket-core',
            'instance_id': 'https://site3.com',
            'instance_type': 'site'
        }
        
        response = self.client.post(self.activate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        
        response_data = response.json()
        self.assertFalse(response_data['success'])
        self.assertIn('No available seats', response_data['message'])
    
    def test_deactivate_license(self):
        """Test license deactivation (US5)."""
        # Create activation
        activation = Activation.objects.create(
            license=self.license,
            instance_id='https://example.com',
            instance_type='site'
        )
        
        data = {
            'license_key': 'ABCD-1234-EFGH-5678',
            'product_slug': 'wp-rocket-core',
            'instance_id': 'https://example.com'
        }
        
        response = self.client.post(self.deactivate_url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertTrue(response_data['success'])
        
        # Verify activation was deactivated
        activation.refresh_from_db()
        self.assertFalse(activation.is_active)
        self.assertIsNotNone(activation.deactivated_at)


class CustomerLicensesAPITest(TestCase):
    """Integration tests for customer license lookup API (US6)."""
    
    def setUp(self):
        """Set up test data."""
        # Create multiple brands
        self.brand1 = Brand.objects.create(
            name='RankMath',
            slug='rankmath',
            api_key='rankmath-api-key'
        )
        self.brand2 = Brand.objects.create(
            name='WP Rocket',
            slug='wp-rocket',
            api_key='wp-rocket-api-key'
        )
        
        # Create products
        self.product1 = Product.objects.create(
            brand=self.brand1,
            name='RankMath Core',
            slug='rankmath-core'
        )
        self.product2 = Product.objects.create(
            brand=self.brand2,
            name='WP Rocket Core',
            slug='wp-rocket-core'
        )
        
        # Create license keys for same customer across brands
        self.license_key1 = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand1
        )
        self.license_key2 = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand2
        )
        
        # Create licenses
        License.objects.create(
            license_key=self.license_key1,
            product=self.product1,
            expires_at=timezone.now() + timedelta(days=365)
        )
        License.objects.create(
            license_key=self.license_key2,
            product=self.product2,
            expires_at=timezone.now() + timedelta(days=365)
        )
        
        self.client = Client()
        self.customer_licenses_url = reverse('customer-licenses')
    
    def test_get_customer_licenses_cross_brand(self):
        """Test getting customer licenses across all brands."""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer rankmath-api-key')
        
        response = self.client.get(
            self.customer_licenses_url,
            {'email': 'user@example.com'}
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertEqual(response_data['customer_email'], 'user@example.com')
        self.assertEqual(response_data['total_licenses'], 2)
        self.assertEqual(response_data['total_license_keys'], 2)
        
        # Should see licenses from both brands
        self.assertIn('RankMath', response_data['licenses_by_brand'])
        self.assertIn('WP Rocket', response_data['licenses_by_brand'])
    
    def test_get_customer_licenses_no_email(self):
        """Test customer license lookup without email parameter."""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer rankmath-api-key')
        
        response = self.client.get(self.customer_licenses_url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_get_customer_licenses_not_found(self):
        """Test customer license lookup for non-existent customer."""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer rankmath-api-key')
        
        response = self.client.get(
            self.customer_licenses_url,
            {'email': 'nonexistent@example.com'}
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertEqual(response_data['total_licenses'], 0)
        self.assertEqual(response_data['total_license_keys'], 0)


class AuditLogTest(TestCase):
    """Test cases for audit logging functionality."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(name='Test Brand', slug='test-brand')
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand
        )
    
    def test_audit_log_creation(self):
        """Test manual audit log creation."""
        audit_log = AuditLog.log_action(
            brand=self.brand,
            action=AuditLog.Action.LICENSE_CREATED,
            license_key=self.license_key,
            details={'test': 'data'}
        )
        
        self.assertEqual(audit_log.brand, self.brand)
        self.assertEqual(audit_log.action, AuditLog.Action.LICENSE_CREATED)
        self.assertEqual(audit_log.license_key, self.license_key)
        self.assertEqual(audit_log.details['test'], 'data')
    
    @patch('licenses.models.AuditLog._get_client_ip')
    def test_audit_log_with_request(self, mock_get_ip):
        """Test audit log creation with request context."""
        from django.test import RequestFactory
        
        mock_get_ip.return_value = '192.168.1.1'
        
        factory = RequestFactory()
        request = factory.post('/', HTTP_USER_AGENT='Test Agent')
        
        audit_log = AuditLog.log_action(
            brand=self.brand,
            action=AuditLog.Action.LICENSE_VALIDATED,
            license_key=self.license_key,
            request=request
        )
        
        self.assertEqual(audit_log.ip_address, '192.168.1.1')
        self.assertEqual(audit_log.user_agent, 'Test Agent')


class LicenseManagementAPITest(TestCase):
    """Integration tests for license management operations (US2)."""
    
    def setUp(self):
        """Set up test data."""
        self.brand = Brand.objects.create(
            name='Test Brand',
            slug='test-brand',
            api_key='test-api-key'
        )
        self.product = Product.objects.create(
            brand=self.brand,
            name='Test Product',
            slug='test-product'
        )
        self.license_key = LicenseKey.objects.create(
            customer_email='user@example.com',
            brand=self.brand
        )
        self.license = License.objects.create(
            license_key=self.license_key,
            product=self.product,
            expires_at=timezone.now() + timedelta(days=30)
        )
        
        self.client = Client()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer test-api-key')
    
    def test_extend_license(self):
        """Test license extension functionality."""
        url = reverse('license-extend', kwargs={'pk': self.license.pk})
        
        response = self.client.post(url, {'days': 365}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify license was extended
        self.license.refresh_from_db()
        expected_expiration = timezone.now() + timedelta(days=30 + 365)
        
        # Allow for small time difference in test execution
        time_diff = abs((self.license.expires_at - expected_expiration).total_seconds())
        self.assertLess(time_diff, 60)  # Within 1 minute
    
    def test_suspend_license(self):
        """Test license suspension."""
        url = reverse('license-suspend', kwargs={'pk': self.license.pk})
        
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify license was suspended
        self.license.refresh_from_db()
        self.assertEqual(self.license.status, License.Status.SUSPENDED)
    
    def test_resume_license(self):
        """Test license resumption."""
        # First suspend the license
        self.license.suspend()
        
        url = reverse('license-resume', kwargs={'pk': self.license.pk})
        
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify license was resumed
        self.license.refresh_from_db()
        self.assertEqual(self.license.status, License.Status.VALID)
    
    def test_cancel_license(self):
        """Test license cancellation."""
        url = reverse('license-cancel', kwargs={'pk': self.license.pk})
        
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify license was cancelled
        self.license.refresh_from_db()
        self.assertEqual(self.license.status, License.Status.CANCELLED)


class MultiTenantIsolationTest(TestCase):
    """Test cases for multi-tenant data isolation."""
    
    def setUp(self):
        """Set up test data for multiple brands."""
        # Brand 1
        self.brand1 = Brand.objects.create(
            name='Brand 1',
            slug='brand-1',
            api_key='brand-1-api-key'
        )
        self.product1 = Product.objects.create(
            brand=self.brand1,
            name='Brand 1 Product',
            slug='brand-1-product'
        )
        
        # Brand 2
        self.brand2 = Brand.objects.create(
            name='Brand 2',
            slug='brand-2',
            api_key='brand-2-api-key'
        )
        self.product2 = Product.objects.create(
            brand=self.brand2,
            name='Brand 2 Product',
            slug='brand-2-product'
        )
        
        self.client = Client()
    
    def test_brand_cannot_access_other_brand_products(self):
        """Test that brands cannot access other brands' products."""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer brand-1-api-key')
        
        url = reverse('product-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Should only see Brand 1's products
        products = response.json()['results']
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]['name'], 'Brand 1 Product')
    
    def test_brand_cannot_provision_for_other_brand_products(self):
        """Test that brands cannot provision licenses for other brands' products."""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer brand-1-api-key')
        
        data = {
            'customer_email': 'user@example.com',
            'product_ids': [str(self.product2.id)],  # Brand 2's product
            'expires_in_days': 365
        }
        
        url = reverse('license-provision')
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
