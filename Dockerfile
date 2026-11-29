FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The full test suite runs in GitHub Actions (.github/workflows/tests.yml), not in this build:
# on Railway's builder it takes longer than the build time limit.
CMD ["python", "-m", "app.main"]
