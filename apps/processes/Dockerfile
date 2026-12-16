ARG BASE_IMAGE=redos8-current-base:provided

# Стадия audio рассчитана на предоставленную учебную базу РЕД ОС 8 с dnf
FROM ${BASE_IMAGE} AS audio
USER 0
RUN dnf -y install --setopt=install_weak_deps=False ffmpeg-7.1.4-2.red80 \
    && rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH} license=%{LICENSE}\n' ffmpeg ffmpeg-libs \
    && dnf clean all
WORKDIR /app
COPY app.py child_worker.py ./
USER 10001
ENTRYPOINT ["python3", "-u", "/app/app.py"]

FROM ${BASE_IMAGE} AS processes
WORKDIR /app
COPY app.py child_worker.py ./
USER 10001
ENTRYPOINT ["python3", "-u", "/app/app.py"]
