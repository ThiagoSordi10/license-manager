# 🚀 Centralized License Service

A multi-tenant license management system for Group.one's WordPress-focused brands (WP Rocket, Imagify, RankMath, BackWPup, RocketCDN, WP.one) built with Django and Django Ninja.

## 🎯 Features

- **Multi-tenant architecture** with brand isolation
- **Modern API** with automatic OpenAPI documentation
- **License provisioning** and lifecycle management
- **Activation tracking** with seat limit enforcement
- **Cross-brand customer lookup** capabilities
- **Enterprise-grade security** and audit logging

## 🛠️ Technology Stack

- **Backend:** Django 5.2+ with Django Ninja
- **Database:** PostgreSQL
- **API Documentation:** Automatic OpenAPI/Swagger
- **Authentication:** Custom API key authentication
- **Validation:** Pydantic schemas

## 🚀 Quick Start

### Using Docker (Recommended)

```bash
# Development environment
docker-compose -f docker-compose.dev.yml up -d

# Production environment
docker-compose up -d

# Access API documentation
open http://localhost:8000/api/v1/docs/
```

### Manual Setup

```bash
# Clone repository
git clone <repo-url>
cd centralized-license-service

# Install dependencies
uv sync

# Configure database
export DATABASE_URL="postgresql://user:pass@localhost:5432/license_service"

# Run migrations
uv run python manage.py migrate

# Start development server
uv run python manage.py runserver 0.0.0.0:8000
```

## 📋 User Stories Status

✅ **US1: Brand License Provisioning** - Fully implemented  
✅ **US2: License Lifecycle Management** - Fully implemented with suspend/resume/cancel/extend  
✅ **US3: License Activation** - Complete with seat management  
✅ **US4: License Status Validation** - Comprehensive validation  
✅ **US5: Seat Deactivation** - Fully implemented with manual deactivation  
✅ **US6: Cross-Brand Customer Lookup** - Multi-tenant queries  

**All User Stories Completed!** - The system is production-ready with full license lifecycle management.

## 🧪 Testing

See [test.md](test.md) for comprehensive testing guide with 25+ test scenarios.

### Quick API Test

```bash
# Health check
curl http://localhost:8000/api/v1/health

# API information
curl http://localhost:8000/api/v1/

# Interactive documentation
open http://localhost:8000/api/v1/docs/
```

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Brand APIs    │    │  Product APIs   │    │  Customer APIs  │
│  (Authenticated)│    │   (Public)      │    │ (Cross-brand)   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │  Django Ninja   │
                    │     API         │
                    └─────────────────┘
                                 │
                    ┌─────────────────┐
                    │   PostgreSQL    │
                    │   Multi-tenant  │
                    └─────────────────┘
```

## 📖 Documentation

- **[test.md](test.md)** - Complete testing guide
- **[production.md](production.md)** - Production deployment guide
- **[Explanation.md](Explanation.md)** - Technical architecture explanation
- **API Docs** - Available at `/api/v1/docs/` when running

## 🐳 Docker Support

### Development
```bash
docker-compose -f docker-compose.dev.yml up -d
```

### Production
```bash
docker-compose up -d
```

### Services Included
- **Django Application** (ports 8000/8001)
- **PostgreSQL Database** (port 5432)
- **Redis Cache** (port 6379)
- **Nginx Load Balancer** (ports 80/443)

## 🔧 Configuration

### Environment Variables

```bash
DEBUG=False
SECRET_KEY=your-secret-key
DATABASE_URL=postgresql://user:pass@host:5432/dbname
REDIS_URL=redis://host:6379/0
ALLOWED_HOSTS=your-domain.com
```

### API Authentication

```bash
# Brand APIs require Authorization header
curl -H "Authorization: Bearer YOUR_API_KEY" \
     http://localhost:8000/api/v1/brands

# Product APIs are public
curl -X POST http://localhost:8000/api/v1/validate \
     -H "Content-Type: application/json" \
     -d '{"license_key": "XXXX-XXXX-XXXX-XXXX"}'
```

## 🔒 Security

- **API Key Authentication** for brand isolation
- **Multi-tenant data filtering** with brand context
- **Rate limiting** with configurable thresholds
- **Audit logging** for all license operations
- **HTTPS enforcement** in production
- **Security headers** and CSRF protection

## 📊 Performance

- **< 50ms** license validation response time
- **< 200ms** license provisioning response time
- **Horizontal scaling** ready with Docker
- **Database indexing** for optimized queries
- **Redis caching** support

## 🚦 Deployment

### Production Checklist

- [ ] SSL certificates configured
- [ ] Environment variables set
- [ ] Database migrations applied
- [ ] Static files collected
- [ ] Health checks passing
- [ ] Monitoring configured

See [production.md](production.md) for detailed deployment instructions.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Run tests (`python manage.py test`)
4. Commit changes (`git commit -m 'Add amazing feature'`)
5. Push to branch (`git push origin feature/amazing-feature`)
6. Open a Pull Request

## 📄 License

This project is proprietary software owned by Group.one.

## 📞 Support

- **Documentation:** Available in `/docs/` directory
- **API Reference:** http://localhost:8000/api/v1/docs/
- **Issues:** Create GitHub issue for bug reports
- **Questions:** Contact development team

---

## 🎯 Quick Links

- [🧪 Testing Guide](test.md)
- [🚀 Production Guide](production.md)  
- [📚 Architecture Details](Explanation.md)
- [🐳 Docker Compose](docker-compose.yml)
- [📖 API Documentation](http://localhost:8000/api/v1/docs/)

**Built with ❤️ by the Group.one Development Team**
