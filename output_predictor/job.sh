#!/bin/bash
set -eu
export OMP_NUM_THREADS=6 HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export TMPDIR=/local/$USER/leap-$SLURM_JOB_ID
mkdir -p "$TMPDIR"
export PATH="${LEAP_ENV:-$HOME/proj/qwenputer/.venv}/bin:$PATH"
IFS=, read -ra devices <<< "$CUDA_VISIBLE_DEVICES"
[[ ${#devices[@]} == 2 ]]
worker() {
    export CUDA_VISIBLE_DEVICES=${devices[$1]}
    shift_rank=$1
    shift
    for phase in "$@"; do
        date
        python -u run_gpu.py "$phase" "$shift_rank" || return 1
    done
}
if [[ $# == 0 ]]; then set -- extract generate; fi
worker 0 "$@" > "$HOME/scratch/leap/$SLURM_JOB_ID-0.log" 2>&1 &
a=$!
worker 1 "$@" > "$HOME/scratch/leap/$SLURM_JOB_ID-1.log" 2>&1 &
b=$!
status=0
wait "$a" || status=1
wait "$b" || status=1
exit "$status"
