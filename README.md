# E-Commerce SaaS Backend

Production-ready Multi-Tenant E-Commerce SaaS Backend built with Django REST Framework.

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Framework** | Django 5+ / Django REST Framework |
| **Database** | PostgreSQL 16 |
| **Cache** | Redis 7 |
| **Task Queue** | Celery + Redis |
| **Auth** | JWT (SimpleJWT) |
| **Payments** | Stripe (Sandbox) |
| **Storage** | AWS S3 / Local |
| **Containerization** | Docker + Docker Compose |
| **Web Server** | Gunicorn + Nginx |
| **CI/CD** | GitHub Actions |
| **Deployment** | AWS EC2 |

## Features

- **Multi-Tenant Architecture** — Multiple stores, isolated data
- **JWT Authentication** — Access & refresh tokens with blacklist
- **Role-Based Access Control** — Admin, Store Owner, Staff, Customer
- **Product Catalog** — Categories, Brands, Products, Variants, Inventory
- **Shopping Cart & Wishlist** — Price snapshots, stock validation
- **Orders & Payments** — Stripe integration, order status tracking
- **Coupons & Discounts** — Percentage, fixed amount, free shipping
- **Reviews & Ratings** — Moderation, verified purchases, helpful votes
- **Search & Filtering** — Full-text, faceted, autocomplete, cached
- **Analytics Dashboard** — Revenue, orders, customers, products
- **Redis Caching** — Cache-aside, configurable TTL, invalidation
- **Email Notifications** — Async via Celery, HTML templates
- **Image Upload** — Validation, S3-ready storage
- **Security** — HSTS, CSP, CORS, rate limiting, input validation
- **API Documentation** — Swagger/OpenAPI via drf-spectacular

## Project Structure

```
ecommerce/
├── config/                    # Django settings, URLs, WSGI
│   ├── settings/              # Split by environment
│   ├── api_v1_urls.py         # API v1 URL routing
│   ├── celery.py              # Celery configuration
│   ├── exceptions.py          # Custom exception handler
│   └── security.py            # Security middleware
├── apps/
│   ├── users/                 # Custom User, JWT Auth, Roles
│   ├── stores/                # Multi-tenant Stores, Members
│   ├── products/              # Categories, Brands, Products, Variants
│   ├── cart/                  # Shopping Cart, Wishlist
│   ├── orders/                # Orders, Payments, Coupons
│   ├── reviews/               # Reviews, Ratings, Votes
│   ├── analytics/             # Dashboard, Reports
│   └── common/                # Cache, Search, Email, Image services
├── templates/emails/          # HTML email templates
├── tests/                     # Integration tests
├── docker/                    # Dockerfile, Nginx config
├── scripts/                   # Deployment scripts
├── requirements/              # Split by environment
├── docker-compose.yml         # Local development
└── pytest.ini                 # Test configuration
```

## Quick Start

### Prerequisites
- Python 3.13+
- PostgreSQL 16
- Redis 7
- Docker & Docker Compose (optional)

### Local Development

```bash
# Clone the repository
git clone https://github.com/yourusername/ecommerce-backend.git
cd ecommerce-backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements/development.txt

# Setup environment variables
cp .env.example .env
# Edit .env with your database credentials

# Run migrations
python manage.py migrate

# Create superuser
python manage.py createsuperuser

# Start development server
python manage.py runserver

# Run tests
pytest -v

# Open API docs
open http://localhost:8000/api/docs/
```

### Docker Development

```bash
# Build and start all services
docker-compose up --build

# Run migrations
docker-compose exec web python manage.py migrate

# Create superuser
docker-compose exec web python manage.py createsuperuser

# Run tests
docker-compose exec web pytest -v

# View logs
docker-compose logs -f web
```

## API Endpoints

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register/` | Register new user |
| POST | `/api/v1/auth/login/` | Login (get JWT tokens) |
| POST | `/api/v1/auth/logout/` | Logout (blacklist refresh token) |
| GET | `/api/v1/auth/profile/` | Get profile |
| PUT | `/api/v1/auth/profile/` | Update profile |
| POST | `/api/v1/auth/change-password/` | Change password |

### Stores (Multi-Tenant)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/stores/` | Create store |
| GET | `/api/v1/stores/` | List my stores |
| GET | `/api/v1/stores/{id}/` | Store detail |
| POST | `/api/v1/stores/{id}/members/add/` | Add member |

### Products
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/api/v1/products/` | List/Create products |
| GET | `/api/v1/products/{id}/` | Product detail |
| GET | `/api/v1/products/categories/` | List categories |
| GET | `/api/v1/products/brands/` | List brands |

### Cart & Wishlist
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/cart/` | Get cart |
| POST | `/api/v1/cart/add/` | Add to cart |
| POST | `/api/v1/cart/update/` | Update quantity |
| POST | `/api/v1/cart/remove/` | Remove item |
| GET | `/api/v1/wishlist/` | Get wishlist |
| POST | `/api/v1/wishlist/add/` | Add to wishlist |

### Orders
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/orders/checkout/` | Create order from cart |
| GET | `/api/v1/orders/` | List orders |
| POST | `/api/v1/orders/{id}/create-payment/` | Initialize Stripe payment |
| PATCH | `/api/v1/orders/{id}/status/` | Update order status |

### Search & Analytics
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/search/products/?q=...` | Search products |
| GET | `/api/v1/analytics/dashboard/` | Store analytics |
| GET | `/api/v1/analytics/sales-report/` | Sales report |

### Reviews
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/api/v1/reviews/` | List/Create reviews |
| POST | `/api/v1/reviews/{id}/vote/` | Vote helpful/not-helpful |
| POST | `/api/v1/reviews/{id}/moderate/` | Approve/reject review |

## Testing

```bash
# Run all tests
pytest -v

# Run with coverage
pytest --cov=apps --cov-report=html

# Run specific app tests
pytest apps/products/ -v
pytest apps/orders/ -v

# Run integration tests
pytest tests/ -v
```

## Deployment

### AWS EC2

1. Launch EC2 instance (Ubuntu 22.04 LTS)
2. SSH into instance
3. Run deployment script:
   ```bash
   git clone <repo>
   cd ecommerce-backend
   bash scripts/deploy-ec2.sh
   ```
4. Configure `.env` with production values
5. Setup domain and SSL with Certbot

### Docker Production

```bash
docker-compose -f docker-compose.yml up -d --build
```

## Environment Variables

See `.env.example` for all required variables.

Key variables:
- `DJANGO_SECRET_KEY` — Generate with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- `DATABASE_URL` — `postgres://user:pass@host:5432/dbname`
- `REDIS_URL` — `redis://host:6379/0`
- `STRIPE_SECRET_KEY` — From Stripe dashboard (test mode)
- `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` — For S3 storage

## Architecture Decisions

| Decision | Rationale |
|----------|-----------|
| UUID PKs | Prevents ID enumeration, better for distributed |
| Email-based auth | Standard for SaaS |
| Shared schema multi-tenancy | Cost-effective, industry standard |
| Price snapshots in cart | Protects against price changes |
| Reserve → Deduct pattern | Prevents overselling |
| Review moderation queue | Prevents spam |
| Cache-aside pattern | Ideal for read-heavy workloads |
| Service layer | Separates business logic from views |

## License

MIT License
