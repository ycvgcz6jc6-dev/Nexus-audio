# rc6 : image de base explicite (le Supervisor ne fournit plus BUILD_FROM sans build.yaml).
ARG BUILD_FROM=ghcr.io/home-assistant/base:3.24-2026.08.0
# rc6 : versions d'Inferno et de librespot figées (celles validées par la CI) : la branche « dev » d'Inferno ne compile plus.
FROM rust:1.92-alpine3.23 AS inferno-builder
RUN apk add --no-cache build-base git pkgconfig openssl-dev alsa-lib-dev linux-headers
ENV RUSTFLAGS="-C target-feature=-crt-static"
WORKDIR /src
ARG INFERNO_REF=9abfab97c609bd8a5a3a4cae21b919972fd44937
RUN git init . && git remote add origin https://github.com/salanki/inferno.git && git fetch --depth 1 origin ${INFERNO_REF} && git checkout FETCH_HEAD && git submodule update --init --recursive && cargo build --locked --release -p inferno2pipe
WORKDIR /librespot
# rc6 : librespot v0.6.0 (celle qui tournait en rc5 : « --autoplay » sans argument y est accepté).
RUN git clone --depth 1 --branch v0.6.0 https://github.com/librespot-org/librespot.git . && cargo build --locked --release --no-default-features --features "with-libmdns"

FROM ${BUILD_FROM}
RUN apk add --no-cache python3 py3-pip iproute2 dbus avahi avahi-tools ffmpeg alsa-utils shairport-sync libgcc libssl3 libcrypto3
# audioop a été retiré de Python 3.13 : audioop-lts le remplace à l'identique.
RUN apk add --no-cache --virtual .python-build build-base python3-dev libffi-dev openssl-dev cargo \
 && pip3 install --no-cache-dir --break-system-packages 'aiosendspin==9.1.0' 'audioop-lts; python_version>="3.13"' \
 && apk del .python-build
RUN printf '%s\n' 'netaudio==0.6.1 --hash=sha256:f027fa21ad59124f393d8ff68f953344e44e3142fad6d17a6098a5a13b0a5468 --hash=sha256:46d705139c80437757859e4e4ec42dc4c50bbcef5daf6000b8026596c93699bf' \
 | pip3 install --no-cache-dir --no-deps --only-binary=:all: --require-hashes --target /opt/netaudio -r /dev/stdin
RUN /opt/netaudio/netaudio/bin/netaudio-daemon --version
COPY --from=inferno-builder /src/target/release/inferno2pipe /usr/local/bin/inferno2pipe
COPY --from=inferno-builder /librespot/target/release/librespot /usr/local/bin/librespot
WORKDIR /app
COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh /usr/local/bin/inferno2pipe /usr/local/bin/librespot
CMD [ "/run.sh" ]
ARG BUILD_VERSION=1.0.0-rc8
