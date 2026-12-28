#!/bin/sh
set -eu
docker run --rm -i --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges:true --memory 6g --pids-limit 256 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777,size=512m \
    --entrypoint python "${1:-octoconv-docparse:local}" - <tests/container.py
