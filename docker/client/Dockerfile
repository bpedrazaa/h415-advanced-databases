# Benchmark client: YCSB (Java 21 + Maven) and the Python code of bench/ and
# dblp/, with the MongoDB tools of the pinned server image. The repository is
# mounted at /bench at run time (see docker-compose.yml), not copied. The
# Python packages are those of uv.lock, as on the host.

FROM mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca AS mongo
FROM ghcr.io/astral-sh/uv:0.10.4@sha256:4cac394b6b72846f8a85a7a0e577c6d61d4e17fe2ccee65d9451a8b3c9efb4ac AS uv

# Ubuntu 24.04 with OpenJDK 21.0.12.1, the Java version of the reference machine.
FROM eclipse-temurin:21-jdk-noble@sha256:d0aa6704a67ac080591815bb7734dbe56171dd7a8e9b767e9989b95dd37b3085

RUN apt-get update \
    && apt-get install -y --no-install-recommends maven python3 python3-venv curl git \
    && rm -rf /var/lib/apt/lists/*

# mongosh, mongoimport and mongoexport: the versions used with the server.
COPY --from=mongo /usr/bin/mongosh /usr/bin/mongoimport /usr/bin/mongoexport /usr/local/bin/

# Python packages from the lock file (the project itself is mounted at /bench).
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock /tmp/project/
RUN cd /tmp/project \
    && UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never \
       uv sync --frozen --no-install-project --python /usr/bin/python3 \
    && rm -rf /tmp/project /root/.cache
ENV PATH=/opt/venv/bin:$PATH

# Maven cache (a volume), owned by the user the client runs as (uid 1000).
RUN mkdir -p /home/ubuntu/.m2 && chown ubuntu:ubuntu /home/ubuntu/.m2
ENV HOME=/home/ubuntu

# Pin the official YCSB PostgreNoSQL distribution and PostgreSQL JDBC driver.
# The binding jar is built from the vendored source (the release one is
# replaced), so read/scan with all fields work as in the other bindings.
RUN mkdir /opt/ycsb-postgresql \
    && curl -fsSL --retry 3 https://github.com/brianfrankcooper/YCSB/releases/download/0.17.0/ycsb-postgrenosql-binding-0.17.0.tar.gz -o /tmp/ycsb-postgresql.tar.gz \
    && echo '714ca5e505eb894a2bfb88b028a73ab6c9ceb923d2760ec0e97368b6b0a489ac  /tmp/ycsb-postgresql.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/ycsb-postgresql.tar.gz --strip-components=1 -C /opt/ycsb-postgresql \
    && rm /tmp/ycsb-postgresql.tar.gz \
    && rm /opt/ycsb-postgresql/lib/postgrenosql-binding-0.17.0.jar /opt/ycsb-postgresql/lib/postgresql-9.4.1212.jre7.jar \
    && curl -fsSL --retry 3 https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.9/postgresql-42.7.9.jar -o /opt/ycsb-postgresql/lib/postgresql.jar \
    && echo '88f1fc3992e80ec3b048f798030e9a014aa4783c40afb56d3e7a87ee0adf166f  /opt/ycsb-postgresql/lib/postgresql.jar' | sha256sum -c -

WORKDIR /bench
