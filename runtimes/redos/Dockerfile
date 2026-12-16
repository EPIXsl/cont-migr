ARG BASE_IMAGE=registry.red-soft.ru/redos8c/ubi-micro:practice-pinned
ARG BUILDER_IMAGE=redos8-current-base:provided
ARG AUDIO_SOURCE=stock-audio-source

FROM ${BASE_IMAGE} AS target-base

FROM ${BUILDER_IMAGE} AS python-files
COPY runtimes/collect.py /collect.py
RUN PRACTICE_BASE_CA=1 PRACTICE_BASE_LIBRARIES='libssl.so.3 libcrypto.so.3' python3 /collect.py python /python

FROM ${BUILDER_IMAGE} AS native-files
RUN dnf -y install gcc-c++-13.3.1-3.red80 && dnf clean all
COPY runtimes/collect.py /collect.py
COPY apps/native/main.cpp /tmp/main.cpp
RUN g++ -O2 -std=c++17 -Wall -Wextra -fopenmp /tmp/main.cpp -o /tmp/app2_native_cpu \
    && readelf -h -l -d -V --wide /tmp/app2_native_cpu \
    && PRACTICE_BASE_LIBRARIES=libgcc_s.so.1 python3 /collect.py native /native

FROM ${BUILDER_IMAGE} AS stock-audio-source
RUN dnf -y install --setopt=install_weak_deps=False ffmpeg-7.1.4-2.red80 \
    && rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH} license=%{LICENSE}\n' ffmpeg ffmpeg-libs \
    && dnf clean all

FROM ${AUDIO_SOURCE} AS audio-files
USER 0
COPY runtimes/collect.py /collect.py
RUN PRACTICE_BASE_LIBRARIES='libssl.so.3 libcrypto.so.3 libgcc_s.so.1' python3 /collect.py audio /audio

FROM target-base AS python-runtime
COPY --from=python-files /python/ /
ENV PATH="/opt/practice/bin:/usr/bin:/bin" LD_LIBRARY_PATH=/opt/practice/lib \
    PYTHONHOME=/usr SSL_CERT_FILE=/etc/pki/tls/certs/ca-bundle.crt PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER 10001

FROM python-runtime AS api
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
