FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DRIFTTRACE_READ_ONLY=1 PORT=8501
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && mkdir -p data/runtime && chown -R app /app
USER app
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8501')+'/_stcore/health')" || exit 1
# Default: read-only recorded demo UI. API alternative:
#   docker run -p 8000:8000 drifttrace sh -c "uvicorn drifttrace.api.app:get_app --factory --app-dir src --host 0.0.0.0 --port 8000"
CMD ["sh", "-c", "streamlit run app/app.py --server.port=${PORT} --server.address=0.0.0.0 --server.headless=true --browser.gatherUsageStats=false"]
