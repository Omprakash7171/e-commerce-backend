"""
Gunicorn configuration for production.

Why Gunicorn?
- Pre-fork worker model (multiple processes)
- Handles concurrent requests efficiently
- Simple configuration
- Works with Nginx as reverse proxy
"""
import multiprocessing
import os

# Server socket
bind = "0.0.0.0:8000"
backlog = 2048

# Worker processes
# Rule of thumb: 2 * CPU cores + 1
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "gthread"
threads = 4
worker_connections = 1000
timeout = 120
keepalive = 5

# Restart workers periodically to prevent memory leaks
max_requests = 1000
max_requests_jitter = 50

# Logging
accesslog = "-"
errorlog = "-"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Process naming
proc_name = "ecommerce"

# Security
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190

# Server mechanics
preload_app = True
daemon = False
tmp_upload_dir = None

# SSL (if handling SSL directly, otherwise Nginx handles it)
# certfile = "/etc/ssl/certs/ecommerce.pem"
# keyfile = "/etc/ssl/private/ecommerce.key"

# Hook for worker startup
def on_starting(server):
    """Called just before the master process is initialized."""
    pass

def post_fork(server, worker):
    """Called just after a worker has been forked."""
    server.log.info("Worker spawned (pid: %s)", worker.pid)

def pre_exec(server):
    """Called just before a new master process is forked."""
    server.log.info("Forked child, re-executing.")

def worker_exit(server, worker):
    """Called when a worker exits."""
    server.log.info("Worker exited (pid: %s)", worker.pid)
