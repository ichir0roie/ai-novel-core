# 開発用の PostgreSQL + PostGIS に、ベクトルの拡張(pgvector)を足したイメージ。`infra_local/postgis.sh` がビルドして使う。
# 元のイメージは Debian 11(bullseye)で、PostgreSQL の公式の apt の取得先(PGDG)では bullseye が保管庫(apt-archive)へ移っている。
# 取得先を保管庫に向けてから、同じメジャーバージョンの pgvector を入れる。
FROM postgis/postgis:16-3.5

RUN sed -i 's|apt.postgresql.org|apt-archive.postgresql.org|' /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-pgvector \
    && rm -rf /var/lib/apt/lists/*
