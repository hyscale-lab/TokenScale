#!/bin/bash
set -euo pipefail
checksums=$(realpath "$(dirname "$0")/checksums.txt")
mkdir -p "$HOME/scratch/leap/llama"
cd "$HOME/scratch/leap"
model=https://huggingface.co/NousResearch/Meta-Llama-3.1-8B-Instruct/resolve/d10aef7999a2b5ba950ab3974312feeedbfe0b77
data=https://huggingface.co/datasets/anon8231489123/ShareGPT_Vicuna_unfiltered/resolve/192ab2185289094fc556ec8ce5ce1e8e587154ca
fetch_leap_file() {
    if [[ ! -s $2 ]]; then
        curl --retry 3 -fSL "$1" -o "$2.part"
        mv "$2.part" "$2"
    fi
}
for file in model-0000{1..4}-of-00004.safetensors {config,generation_config,model.safetensors.index,tokenizer,tokenizer_config,special_tokens_map}.json; do
    fetch_leap_file "$model/$file" "llama/$file"
done
fetch_leap_file "$data/ShareGPT_V3_unfiltered_cleaned_split.json" share.json
sha256sum -c "$checksums"
