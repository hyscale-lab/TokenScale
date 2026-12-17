import json
import sys
from pathlib import Path

import numpy as np

root = Path.home() / "scratch/leap"
model_dir = str(root / "llama")
rows = json.loads((root / "requests.json").read_text())
rank = int(sys.argv[2])
indices = list(range(rank, len(rows), 2))
layers = [16, 24, 26, 28, 29, 30, 31]


def extract():
    import torch
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        model_dir, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa"
    ).eval()
    features = np.empty((len(indices), len(layers), 4096), np.float32)
    captured = {}

    def capture(module, args, output):
        h = output[0] if isinstance(output, tuple) else output
        captured[module] = h[torch.arange(len(batch), device="cuda"), ends]

    blocks = [model.layers[i - 1] for i in layers]
    for block in blocks:
        block.register_forward_hook(capture)
    order = sorted(indices, key=lambda i: len(rows[i]["ids"]), reverse=True)
    with torch.inference_mode():
        while order:
            width = len(rows[order[0]]["ids"])
            batch = order[: min(128, 16384 // width)]
            del order[: len(batch)]
            # Causal attention makes right padding invisible to real prompt tokens.
            prompts = [rows[i]["ids"] for i in batch]
            ids = torch.tensor(
                [p + [0] * (width - len(p)) for p in prompts], device="cuda"
            )
            ends = torch.tensor([len(p) - 1 for p in prompts], device="cuda")
            model(input_ids=ids, use_cache=False)
            features[np.array(batch) // 2] = (
                torch.stack([captured[b] for b in blocks], 1).float().cpu().numpy()
            )
    np.savez(root / f"features{rank}.npz", x=features, layers=layers, indices=indices)


def generate():
    from vllm import LLM, SamplingParams

    engine = LLM(
        attention_backend="FLASH_ATTN",
        model=model_dir,
        dtype="bfloat16",
        max_model_len=10240,
        gpu_memory_utilization=0.82,
        max_num_seqs=512,
        enforce_eager=True,
        seed=42 + rank,
        enable_prefix_caching=True,
    )
    # Two independent draws for training, one for validation/test.
    prompts = [{"prompt_token_ids": rows[i]["ids"]} for i in indices]
    params = [
        SamplingParams(
            n=2 if i < 2880 else 1,
            temperature=0.6,
            top_p=0.9,
            max_tokens=2048,
            detokenize=False,
            stop_token_ids=[128001, 128008, 128009],
        )
        for i in indices
    ]
    outputs = engine.generate(prompts, params)
    lengths = {
        i: [len(o.token_ids) for o in req.outputs] for i, req in zip(indices, outputs)
    }
    (root / f"lengths{rank}.json").write_text(json.dumps(lengths))


if __name__ == "__main__":
    {"extract": extract, "generate": generate}[sys.argv[1]]()
