FROM andrius/asterisk:20-alpine

RUN mkdir -p /var/spool/nextgen/recordings /etc/asterisk/keys \
    && chown -R asterisk:asterisk /var/spool/nextgen/recordings /etc/asterisk

COPY config/ /etc/asterisk/

EXPOSE 5060/udp 5060/tcp 5061/tcp 5038/tcp 8088/tcp 8089/tcp

CMD ["/usr/sbin/asterisk", "-f", "-vvv", "-c"]
