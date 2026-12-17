FROM ghcr.io/zalando/spilo-16:3.3-p3

USER root

ENV PGHOST=/tmp
ENV PATH="/usr/lib/postgresql/16/bin:${PATH}"

COPY patroni.yml /etc/patroni.yml

RUN mkdir -p /var/lib/postgresql/ha \
    && chown postgres:postgres /var/lib/postgresql/ha

USER postgres

ENTRYPOINT ["patroni", "/etc/patroni.yml"]
CMD []