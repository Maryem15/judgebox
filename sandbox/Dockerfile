# The image every submission runs in. Build it from the project root:
#   docker build -t judgebox-sandbox -f sandbox/Dockerfile .
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*

COPY backend/app/judge/harness.py /judge/harness.py

# Never run submissions as root. The worker also passes --user 65534 ("nobody").
USER 65534:65534
WORKDIR /box
