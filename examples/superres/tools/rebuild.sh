#!/bin/bash
# Reproduce the application in a fresh server directory, never in a local Git checkout.
set -eu
cd "$(dirname "$0")/.."
HOST=root@10.13.0.9
BASE=/root/projects/changan-orchestrator/tmp
REMOTE=$(ssh -p 22031 "$HOST" "mktemp -d $BASE/sr-kit.XXXXXXXX")
[[ "$REMOTE" =~ ^/root/projects/changan-orchestrator/tmp/sr-kit\.[[:alnum:]]+$ ]] || exit 1
echo "服务器目录: $REMOTE"
scp -P 22031 06_source.zip 01_image/photo-sr-x3.tar "$HOST:$REMOTE/"
ssh -p 22031 "$HOST" "cd $REMOTE && bash -se" <<'REMOTE_SCRIPT'
P=/root/miniforge3/envs/changan-orchestrator/bin/python
"$P" -m zipfile -e 06_source.zip .
"$P" 06_source/build.py photo-sr-x3.tar rebuilt.tar
cmp photo-sr-x3.tar rebuilt.tar
sha256sum rebuilt.tar rebuilt.json
REMOTE_SCRIPT
OUT=$(mktemp -d "${HOME}/Downloads/sr-build.XXXXXXXX")
scp -P 22031 "$HOST:$REMOTE/rebuilt.tar" "$HOST:$REMOTE/rebuilt.json" "$OUT/"
cmp 01_image/photo-sr-x3.tar "$OUT/rebuilt.tar"
cmp 02_register/photo-sr-x3.json "$OUT/rebuilt.json"
echo "镜像与登记文件逐字节一致：$OUT"
