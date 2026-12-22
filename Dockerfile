# Match the local Ubuntu 22.04 development environment.
FROM ubuntu:22.04

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        binutils build-essential libubsan1 python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --user-group ludp \
    && install -d -o ludp -g ludp /opt/proj40/Proj40 /opt/proj40/artifacts

ENV LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/proj40

# Compile the local sources only. Host binaries and Git metadata stay outside.
COPY --chown=ludp:ludp Proj40/ ./Proj40/
USER ludp
RUN make -C Proj40 -j2 all

COPY VERSION LICENSE ./
COPY scripts/ ./scripts/
COPY docs/archive/current/ ./docs/archive/current/

# Exercise the native decoder and verify archived measurements without tracing.
CMD ["sh", "-c", "./Proj40/instruction_validation && exec python3 scripts/reproduce.py replay"]
