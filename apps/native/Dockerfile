ARG BASE_IMAGE=redos8-current-base:provided
ARG BUILDER_IMAGE=redos8-current-base:provided
FROM ${BUILDER_IMAGE} AS build
RUN dnf -y install gcc-c++-13.3.1-3.red80 && dnf clean all
WORKDIR /src
COPY main.cpp Makefile ./
RUN make

FROM ${BASE_IMAGE}
WORKDIR /app
COPY --from=build /src/app2_native_cpu /app/app2_native_cpu
ENV OMP_NUM_THREADS=2
USER 10001
ENTRYPOINT ["/app/app2_native_cpu"]
