FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m appuser && mkdir -p data && chown appuser data
USER appuser
ENV HOST=0.0.0.0
EXPOSE 5000
CMD ["python", "app.py"]
