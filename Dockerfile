FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core.py api.py genie.py language.py ./
COPY data ./data
COPY web ./web
ENV TWIGGY_DB=/var/lib/twiggy/store.sqlite
RUN mkdir -p /var/lib/twiggy && chown -R nobody:nogroup /var/lib/twiggy
USER nobody
EXPOSE 8000
CMD ["sh","-c","exec python -m uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]
