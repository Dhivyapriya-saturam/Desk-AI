#!/usr/bin/env bash
# Start/stop the HTTP servers.
#   servers.sh single   one meridian-ops on :8801
#   servers.sh lb       two meridian-ops (:8801, :8802) behind a round-robin balancer on :8800
#   servers.sh noauth   one UNAUTHENTICATED instance on :8809 (to show why auth matters)
#   servers.sh stop | status
cd "$(dirname "$0")" || exit 1
PY=../../.venv/bin/python
SRV=mcp_servers/meridian_ops/server.py
RUN=.run
mkdir -p $RUN

start() {  # name, command...
  local name=$1; shift
  setsid nohup "$@" > "$RUN/$name.log" 2>&1 < /dev/null &
  echo $! > "$RUN/$name.pid"
}
stop() {
  for f in $RUN/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; done
}
case "$1" in
  single) stop; start s1 $PY $SRV --http --port 8801 ;;
  lb)     stop; start s1 $PY $SRV --http --port 8801
                start s2 $PY $SRV --http --port 8802
                start lb $PY lb.py --listen 8800 --backends http://127.0.0.1:8801 http://127.0.0.1:8802 ;;
  noauth) start noauth $PY $SRV --http --port 8809 --no-auth ;;
  stop)   stop ;;
  status) for f in $RUN/*.pid; do [ -f "$f" ] && echo "$(basename "$f" .pid): pid $(cat "$f") $(kill -0 "$(cat "$f")" 2>/dev/null && echo up || echo down)"; done ;;
  *) echo "usage: servers.sh single|lb|noauth|stop|status"; exit 1 ;;
esac
sleep 5
