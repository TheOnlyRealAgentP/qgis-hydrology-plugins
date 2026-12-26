#!/bin/sh
# Every panel test, three at a time so the computer stays usable. Usage: tests/all-easy.sh OUT PARTS...
cd "$(dirname "$0")/.."; out=$1; shift
one() { case $1 in steps*) s=$1; p=;; *) s=steps_easy; p=$1;; esac; rm -rf "$out/$1/log.txt"; HYDRO_STEPS=$s HYDRO_PART=$p LIMIT=${LIMIT:-100} nice sh tests/run-in-qgis.sh "$out/$1" > "$out/$1.out" 2>&1; echo "$1: $(tail -1 "$out/$1.out")"; }
mkdir -p "$out"; while [ $# -gt 0 ]; do one "$1" & [ $# -gt 1 ] && one "$2" & [ $# -gt 2 ] && one "$3" & wait; shift; [ $# -gt 0 ] && shift; [ $# -gt 0 ] && shift; done
