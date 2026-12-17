FROM python:3.13-slim
# PORT 7860 is the Hugging Face Spaces default; Render, Railway, Fly and Cloud Run set PORT themselves.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=7860
WORKDIR /app
COPY requirements.txt requirements-service.txt ./
RUN pip install --no-cache-dir -r requirements-service.txt
COPY clausewake.py service.py ingest.py demo-replay.json clausewake-demo.html showcase.html ./
COPY sources/addendum.pdf sources/tabulation.pdf ./sources/
USER 65534:65534
EXPOSE 7860
# One worker on purpose: analysis jobs and their cache live in that process's memory.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 135 --no-control-socket service:app"]
