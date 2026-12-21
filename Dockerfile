# syntax=docker/dockerfile:1
# FundLens: Streamlit app image.
#   docker build -t fundlens .
#   docker run --rm -p 8501:8501 fundlens        # then open http://localhost:8501/?sample=1

FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
# Third-party dependencies only; the fundlens source is copied as plain files below, so the
# app imports it from /app (the script's directory) and finds data/ next to it.
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
RUN useradd --create-home --uid 1000 fundlens
WORKDIR /app
COPY --from=deps /app/.venv /app/.venv
COPY .streamlit ./.streamlit
COPY streamlit_app.py ./
COPY app ./app
COPY fundlens ./fundlens
COPY data/processed ./data/processed
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1
USER fundlens
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"
CMD ["streamlit", "run", "streamlit_app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
