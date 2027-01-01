# Build from the repository root:  docker build -f deploy/paper/Dockerfile -t paper-bot .
FROM debian:bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake
COPY . /src
RUN cmake -S /src -B /build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF && cmake --build /build --target paper_bot -j

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home bot && install -d -o bot /data
COPY --from=build /build/paper_bot /usr/local/bin/paper_bot
COPY deploy/paper/paper.conf /etc/paper-bot/
COPY research/dse18/paper_volatility_v1.txt /etc/paper-bot/volatility_v1.txt
USER bot
VOLUME /data
CMD ["paper_bot","--model","/etc/paper-bot/volatility_v1.txt","--data","/data","--config","/etc/paper-bot/paper.conf"]
