FROM node:22-bookworm-slim AS dashboard
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN node --experimental-strip-types shift.test.mjs && npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check
RUN groupadd --gid 10001 warehouse && useradd --uid 10001 --gid 10001 --create-home warehouse
COPY allocation.py assistant.py auth.py cooperative.py jobs.py live.py main.py migrate.py models.py navigation.py observability.py operations.py predictions.py recovery.py safeguards.py samples.py simulation.py stack_migrate.py start_worker.py storage.py twin.py warehouse.py worker.py ./
COPY migrations/ migrations/
COPY --from=dashboard /ui/dist/index.html ./index.html
USER 10001:10001

FROM runtime AS tests
COPY test_*.py load_check.py ./
RUN python -m unittest discover && python load_check.py && test -s index.html && test ! -e .env.compose

FROM runtime AS app
EXPOSE 8020
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","8020","--no-access-log"]
