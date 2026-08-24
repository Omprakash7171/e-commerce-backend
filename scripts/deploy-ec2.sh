#!/bin/bash
# =============================================================================
# EC2 Deployment Script
# Run this on a fresh Ubuntu 22.04 LTS EC2 instance
# =============================================================================

set -e  # Exit on any error

echo "🚀 Starting E-Commerce Backend Deployment..."

# =============================================================================
# 1. System Updates
# =============================================================================
echo "📦 Updating system packages..."
sudo apt-get update -y
sudo apt-get upgrade -y

# =============================================================================
# 2. Install Dependencies
# =============================================================================
echo "🐍 Installing Python 3.13, PostgreSQL, Redis, Nginx..."
sudo apt-get install -y \
    python3.13 \
    python3.13-venv \
    python3-pip \
    postgresql \
    postgresql-contrib \
    redis-server \
    nginx \
    supervisor \
    certbot \
    python3-certbot-nginx \
    git \
    curl \
    build-essential \
    libpq-dev

# =============================================================================
# 3. Create Application User
# =============================================================================
echo "👤 Creating app user..."
sudo useradd -m -s /bin/bash app || true
sudo usermod -aG sudo app

# =============================================================================
# 4. Clone Repository
# =============================================================================
echo "📥 Cloning repository..."
sudo -u app git clone https://github.com/yourusername/ecommerce-backend.git /home/app/ecommerce
cd /home/app/ecommerce

# =============================================================================
# 5. Setup Python Environment
# =============================================================================
echo "🔧 Setting up Python virtual environment..."
sudo -u app python3.13 -m venv /home/app/ecommerce/venv
source /home/app/ecommerce/venv/bin/activate
pip install --upgrade pip
pip install -r requirements/production.txt

# =============================================================================
# 6. Configure Environment Variables
# =============================================================================
echo "🔐 Setting up environment variables..."
sudo -u app cp .env.example .env
echo "⚠️  Please edit /home/app/ecommerce/.env with your production values!"
echo "   Required variables:"
echo "   - DJANGO_SECRET_KEY"
echo "   - DATABASE_URL"
echo "   - REDIS_URL"
echo "   - STRIPE_SECRET_KEY"
echo "   - AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY"

# =============================================================================
# 7. Configure PostgreSQL
# =============================================================================
echo "🗄️  Configuring PostgreSQL..."
sudo -u postgres psql -c "CREATE USER ecommerce_user WITH PASSWORD 'CHANGE_THIS_PASSWORD';"
sudo -u postgres psql -c "CREATE DATABASE ecommerce_db OWNER ecommerce_user;"
sudo -u postgres psql -c "ALTER USER ecommerce_user CREATEDB;"

# =============================================================================
# 8. Run Django Commands
# =============================================================================
echo " Django migrations and collectstatic..."
sudo -u app bash -c "source /home/app/ecommerce/venv/bin/activate && \
    cd /home/app/ecommerce && \
    python manage.py migrate --noinput && \
    python manage.py collectstatic --noinput && \
    python manage.py createsuperuser --noinput || true"

# =============================================================================
# 9. Configure Supervisor (Gunicorn)
# =============================================================================
echo "⚙️  Configuring Supervisor for Gunicorn..."
sudo tee /etc/supervisor/conf.d/ecommerce.conf > /dev/null <<EOF
[program:ecommerce]
command=/home/app/ecommerce/venv/bin/gunicorn config.wsgi:application -c /home/app/ecommerce/gunicorn.conf.py
directory=/home/app/ecommerce
user=app
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/home/app/ecommerce/logs/gunicorn.log
environment=
    DJANGO_SETTINGS_MODULE="config.settings.production",
    PYTHONUNBUFFERED="1"
EOF

sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start ecommerce

# =============================================================================
# 10. Configure Nginx
# =============================================================================
echo "🌐 Configuring Nginx..."
sudo tee /etc/nginx/sites-available/ecommerce > /dev/null <<'EOF'
upstream django {
    server 127.0.0.1:8000;
}

server {
    listen 80;
    server_name your-domain.com;

    # Redirect HTTP to HTTPS
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL (managed by Certbot)
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    # Gzip
    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 6;
    gzip_types text/plain text/css text/xml application/json application/javascript
               application/xml+rss application/atom+xml image/svg+xml;

    # Max upload size
    client_max_body_size 10M;

    # Static files
    location /static/ {
        alias /home/app/ecommerce/staticfiles/;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    # Media files
    location /media/ {
        alias /home/app/ecommerce/media/;
        expires 7d;
    }

    # Django
    location / {
        proxy_pass http://django;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Deny hidden files
    location ~ /\. {
        deny all;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/ecommerce /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

# =============================================================================
# 11. Setup SSL with Certbot
# =============================================================================
echo "🔒 Setting up SSL with Certbot..."
sudo certbot --nginx -d your-domain.com --non-interactive --agree-tos --email admin@your-domain.com

# =============================================================================
# 12. Setup Firewall
# =============================================================================
echo "🔥 Configuring UFW firewall..."
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw --force enable

# =============================================================================
# 13. Setup Log Rotation
# =============================================================================
echo "📋 Setting up log rotation..."
sudo tee /etc/logrotate.d/ecommerce > /dev/null <<EOF
/home/app/ecommerce/logs/*.log {
    daily
    missingok
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 app app
    sharedscripts
    postrotate
        supervisorctl restart ecommerce
    endscript
}
EOF

echo ""
echo "✅ Deployment complete!"
echo ""
echo "Next steps:"
echo "1. Edit /home/app/ecommerce/.env with production values"
echo "2. Update Nginx server_name with your actual domain"
echo "3. Run: sudo supervisorctl restart ecommerce"
echo "4. Test: curl -I https://your-domain.com/api/schema/"
