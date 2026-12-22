V=$1
{ awk '$1=="alias" && $2 !~ /[:*?\[]/ {print $2}' /usr/lib/modules/$V/modules.alias; cat /etc/modprobe.d/*.conf /usr/lib/modprobe.d/*.conf | awk '$1=="alias" && $2 !~ /[:*?\[]/ {print $2}'; } | sort -u | grep -vx tls > /tmp/rev478-work/aliases
wc -l < /tmp/rev478-work/aliases
xargs -a /tmp/rev478-work/aliases modprobe -S $V -a -D -- 2>/dev/null | grep -E '/(tls|bonding|sctp|sctp_diag|rds|rxrpc|kafs|af_key)\.ko' | sort | uniq -c
