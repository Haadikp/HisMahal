"""Gunicorn settings for production. 2 vCPU VPS -> 5 workers x 2 threads."""

import multiprocessing
import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1))
threads = int(os.environ.get("GUNICORN_THREADS", 2))
timeout = 60  # long reports run as background jobs, so 60 s is a hard upper bound
graceful_timeout = 30
keepalive = 5
max_requests = 2000  # recycle workers to contain slow memory growth
max_requests_jitter = 200
accesslog = "-"
errorlog = "-"
# Access log without query strings, which can contain search terms (names, phones).
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(L)ss "%({x-request-id}o)s"'
forwarded_allow_ips = "*"  # only nginx can reach this port inside the compose network
