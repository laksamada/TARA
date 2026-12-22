FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data
WORKDIR /app
COPY requirements.txt ./
RUN pip install --disable-pip-version-check --no-cache-dir --requirement requirements.txt
COPY backend ./backend
COPY shop ./shop
COPY tara ./tara
COPY workapps ./workapps
COPY portal/dist ./portal/dist
COPY storefront/out ./storefront/out
EXPOSE 8080
CMD ["sh", "-c", "exec python -m uvicorn shop.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
