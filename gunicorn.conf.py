"""
Memory-safe Gunicorn configuration for Render 512 MB free-tier containers.

Running 1 preloaded gthread worker with 4 threads prevents multi-process RAM
multiplication (~120 MB RSS total vs. 4 x ~130 MB = OOM) while keeping
concurrent request throughput high.
"""

import os

bind = f"0.0.0.0:{os.getenv('PORT', '10000')}"
workers = int(os.getenv("GUNICORN_WORKERS", "1"))
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "gthread")
threads = int(os.getenv("GUNICORN_THREADS", "4"))
preload_app = True
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "100"))
