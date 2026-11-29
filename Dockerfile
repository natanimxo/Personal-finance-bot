FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Every build runs the whole test suite first. If a single test fails, this stage fails, the
# build fails, and Railway keeps running the version that was already deployed.
FROM base AS tests
RUN pip install --no-cache-dir -r requirements-dev.txt
RUN python -m pytest -q -p no:cacheprovider && touch /tests-passed

# The image that is deployed: it can only be built from a passing test stage.
FROM base AS release
COPY --from=tests /tests-passed /tests-passed
RUN rm -rf tests
CMD ["python", "-m", "app.main"]
