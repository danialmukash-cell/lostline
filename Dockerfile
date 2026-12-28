FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOSTLINE_DB=/service/data/reports.sqlite3
ENV TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /service
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -M lostline && mkdir data && chown lostline data
COPY app.py desk.py serve.py ./
COPY agent/ agent/
COPY model/ model/
COPY web/ web/
EXPOSE 8000
# Only hosts with a root-owned SQLite mount need serve.py to hand over the disk.
ARG LOSTLINE_START_UID=10001
USER ${LOSTLINE_START_UID}
CMD ["python","serve.py"]
