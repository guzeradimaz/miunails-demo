FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Minsk
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY media ./media
COPY config.json .
RUN python -m app.main --check
EXPOSE 8823
CMD ["python", "-m", "app.main"]
