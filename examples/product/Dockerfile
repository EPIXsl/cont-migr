ARG BASE_IMAGE
FROM ${BASE_IMAGE}
WORKDIR /opt/product
COPY samples.sh check.sh ./
USER 10001
ENTRYPOINT ["/bin/sh", "/opt/product/samples.sh"]
