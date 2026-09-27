# Benchmark client: YCSB (Java 21 + Maven) and the Python scripts of dblp/,
# with the MongoDB tools of the pinned server image. The repository is
# mounted at /bench at run time (see docker-compose.yml), not copied.

FROM mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca AS mongo

# Ubuntu 24.04 with OpenJDK 21.0.12.1, the Java version of the host.
FROM eclipse-temurin:21-jdk-noble@sha256:d0aa6704a67ac080591815bb7734dbe56171dd7a8e9b767e9989b95dd37b3085

RUN apt-get update \
    && apt-get install -y --no-install-recommends maven python3 python3-venv curl git \
    && rm -rf /var/lib/apt/lists/*

# mongosh, mongoimport and mongoexport: the versions used with the server.
COPY --from=mongo /usr/bin/mongosh /usr/bin/mongoimport /usr/bin/mongoexport /usr/local/bin/

COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt
ENV PATH=/opt/venv/bin:$PATH

# Maven cache (a volume), owned by the user the client runs as (uid 1000).
RUN mkdir -p /home/ubuntu/.m2 && chown ubuntu:ubuntu /home/ubuntu/.m2
ENV HOME=/home/ubuntu

WORKDIR /bench
