FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The test suite runs in GitHub Actions (.github/workflows/tests.yml), not in this build.
# Railway waits for it before deploying only if the service's "Wait for CI" setting is on.
CMD ["python", "-m", "app.main"]
