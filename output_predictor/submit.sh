#!/bin/bash
set -eu
cd "$(dirname "$0")"
# User limit: at most two GPUs total across running and pending jobs.
mkdir -p "$HOME/scratch/leap"
exec 9>"$HOME/scratch/leap/submit.lock"
flock -x 9
jobs=$(squeue -h -u "$USER" -o '%i %b')
if [[ -n "$jobs" ]]; then echo "Check existing jobs before reserving two GPUs: $jobs"; exit 1; fi
sbatch -p B300q -N1 --gres=gpu:2 -c 24 --mem=200G -t 00:40:00 -J leap -o "$HOME/scratch/leap/%j.log" job.sh "$@"
