FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOSTLINE_DB=/service/data/reports.sqlite3
WORKDIR /service
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -M lostline && mkdir data && chown lostline data
COPY app.py desk.py serve.py ./
COPY agent/ agent/
COPY model/ model/
COPY web/ web/
EXPOSE 8000
# serve.py starts as root only to take over the disk and goes on as lostline.
CMD ["python","serve.py"]
