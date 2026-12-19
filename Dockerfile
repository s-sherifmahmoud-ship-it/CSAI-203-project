# Smart Health and Fitness Tracker - application image
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SHFT_HOST=0.0.0.0 \
    SHFT_PORT=5000 \
    SHFT_DATA_DIR=/data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

VOLUME ["/data"]
EXPOSE 5000

# --restore is optional: python main.py --restore --no-browser
CMD ["python", "main.py", "--no-browser"]
