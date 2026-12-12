# Pinned by digest so a moved tag cannot change the base image. The digest was read from the
# Docker Hub registry's Docker-Content-Digest header (manifest list) on 2026-12-12 [tested].
# Docker documents digest pinning in the FROM instruction: https://docs.docker.com/reference/dockerfile/#from [Moderate 1/1 primary]
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 PORT=8000

# The app code stays owned by root, so the app user cannot rewrite it. /app/.memory (the search
# index) stays world-writable on purpose: a platform that forces a user id (--user 12345, which
# tests/e2e.py checks) must still be able to create it. Tightening it to 700 would break that.
RUN useradd --create-home app && mkdir -p /app/.memory && chmod 777 /app/.memory
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/healthz', timeout=3)"

# 8000 is the port *inside* the container. Publish with a random host port:
#   docker run --rm -p 127.0.0.1::8000 homeport   (then: docker port <container> 8000)
CMD ["python", "serve.py"]
