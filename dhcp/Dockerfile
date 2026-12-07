FROM alpine:3.21

RUN apk add --no-cache dnsmasq bash

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

VOLUME ["/etc/dnsmasq-data"]

ENTRYPOINT ["/entrypoint.sh"]
