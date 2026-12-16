ARG BASE_IMAGE=registry.basealt.ru/c10f-cert/distroless-base@sha256:45b9355122c1f65eec90df73a91e8b64f0bc2ce980fdbefb10470cb428022a80
ARG BUILDER_IMAGE=registry.basealt.ru/c10f-cert/alt@sha256:a6a2368657c5c714ee51f1fe520c14c0ccccb84c724021cd5de86b4e94638f9c

FROM ${BASE_IMAGE} AS target-base

FROM ${BUILDER_IMAGE} AS tools
USER 0
RUN apt-get update && apt-get install -y python3=3.9.25-alt1 ca-certificates=2026.10.22-alt1 binutils
COPY runtimes/collect.py /collect.py

FROM tools AS python-files
RUN python3 /collect.py python /python

FROM tools AS dns-files
# The NSS module uses private glibc interfaces. Verify the exact candidate libc and loader.
RUN --mount=type=bind,from=target-base,source=/lib64,target=/target-lib64 \
    cmp /lib64/libc.so.6 /target-lib64/libc.so.6 \
    && cmp /lib64/ld-linux-x86-64.so.2 /target-lib64/ld-linux-x86-64.so.2 \
    && cmp /lib64/libresolv.so.2 /target-lib64/libresolv.so.2 \
    && sha256sum /lib64/libc.so.6 /lib64/ld-linux-x86-64.so.2 /lib64/libresolv.so.2 \
    && rpm -qf --qf '%{NAME}-%{VERSION}-%{RELEASE} %{LICENSE}\n' /lib64/libnss_dns.so.2 \
    && install -D -m 0644 /lib64/libnss_dns.so.2 /dns/libnss_dns.so.2

FROM tools AS native-files
RUN apt-get install -y gcc10-c++=10.3.1-alt2 libgomp1=10.3.1-alt2 libgomp10-devel=10.3.1-alt2
COPY apps/native/main.cpp /tmp/main.cpp
RUN g++-10 -O2 -std=c++17 -Wall -Wextra -fopenmp /tmp/main.cpp -o /tmp/app2_native_cpu \
    && readelf -h -l -d -V --wide /tmp/app2_native_cpu \
    && python3 /collect.py native /native

FROM tools AS audio-files
RUN apt-get install -y ffmpeg=2:4.4.8-alt2 ffprobe=2:4.4.8-alt2 \
    && python3 /collect.py audio /audio

FROM target-base AS python-runtime
COPY --from=python-files /python/ /
ENV PATH="/opt/practice/bin:/usr/bin:/bin" LD_LIBRARY_PATH=/opt/practice/lib \
    PYTHONHOME=/usr SSL_CERT_FILE=/opt/practice/ca-bundle.crt PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER 10001

FROM python-runtime AS api
COPY --from=dns-files /dns/libnss_dns.so.2 /opt/practice/lib/
COPY apps/api/app.py ./
COPY apps/api/certs/ca.pem ./certs/
ENTRYPOINT ["python3", "-u", "/app/app.py"]

FROM python-runtime AS processes
COPY apps/processes/app.py apps/processes/child_worker.py ./
ENTRYPOINT ["python3", "-u", "/app/app.py"]

FROM processes AS audio
COPY --from=audio-files /audio/ /

FROM target-base AS native
COPY --from=native-files /native/ /
ENV LD_LIBRARY_PATH=/opt/practice/lib OMP_NUM_THREADS=2
USER 10001
ENTRYPOINT ["/opt/practice/bin/app2_native_cpu"]
