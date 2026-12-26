FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOSTLINE_DB=/service/data/reports.sqlite3
WORKDIR /service
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -M lostline && mkdir data && chown lostline data
COPY app.py desk.py ./
COPY agent/ agent/
COPY model/ model/
COPY web/ web/
USER lostline
EXPOSE 8000
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--ws-max-size","65536","--no-access-log"]
