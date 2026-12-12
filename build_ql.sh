#!/bin/sh
# Builds the Sinclair QL port (src_ql). Options are forwarded to src_ql/build.py,
# e.g. ./build_ql.sh noprotect=yes outputname=ELITE
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$here/src_ql/build.py" "$@"
