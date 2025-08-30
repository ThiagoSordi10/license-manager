-- Initial database setup for License Service
-- This script runs when PostgreSQL container starts for the first time

-- Create database if it doesn't exist
SELECT 'CREATE DATABASE license_service'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'license_service');

-- Create database for development
SELECT 'CREATE DATABASE license_service_dev'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'license_service_dev');

-- Create database for testing
SELECT 'CREATE DATABASE license_service_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'license_service_test');

-- Create application user (optional)
DO
$do$
BEGIN
   IF NOT EXISTS (
      SELECT FROM pg_catalog.pg_roles
      WHERE  rolname = 'license_service_user') THEN

      CREATE ROLE license_service_user LOGIN PASSWORD 'secure_password_change_in_production';
   END IF;
END
$do$;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE license_service TO license_service_user;
GRANT ALL PRIVILEGES ON DATABASE license_service_dev TO license_service_user;
GRANT ALL PRIVILEGES ON DATABASE license_service_test TO license_service_user;