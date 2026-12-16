ARG BASE_IMAGE=redos8-current-base:provided
FROM redos8-current-base:provided AS tls-fixture
WORKDIR /app
COPY tls_server.py ./
COPY certs/server.pem certs/server-key.pem ./certs/
ENV PYTHONUNBUFFERED=1
USER 10001
ENTRYPOINT ["python3", "-u", "/app/tls_server.py"]

FROM ${BASE_IMAGE} AS api
WORKDIR /app
COPY app.py ./
COPY certs/ca.pem ./certs/
ENV PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8080
ENTRYPOINT ["python3", "-u", "/app/app.py"]
