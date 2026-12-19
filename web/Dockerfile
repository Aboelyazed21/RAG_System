# Build from the PROJECT ROOT (the folder that holds csc4103/, data/ and web/):
#   docker build -f web/Dockerfile -t aidm-advisor .
#   docker run -p 8000:7860 aidm-advisor
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=7860

# Spaces run containers as uid 1000, so give the app a home it can write to
RUN useradd -m -u 1000 user
ENV HOME=/home/user

WORKDIR /app

# dependencies first, so a code change does not reinstall them
COPY web/requirements.txt /app/web/requirements.txt
RUN pip install --no-cache-dir -r /app/web/requirements.txt

COPY csc4103 /app/csc4103
COPY data /app/data
COPY web /app/web

USER user

EXPOSE 7860

# one process: the rule engine, the BM25 index and the page cache live in memory
CMD ["python", "-m", "web.server"]
