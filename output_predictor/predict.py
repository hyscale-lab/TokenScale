"""Predict a Llama-3.1-8B-Instruct output bucket from a single user prompt."""

import argparse
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

MODEL = "NousResearch/Meta-Llama-3.1-8B-Instruct"
REVISION = "d10aef7999a2b5ba950ab3974312feeedbfe0b77"
HEAD = Path(__file__).with_name("generated_tuned.npz")


class OutputPredictor:
    def __init__(self, model=MODEL):
        with np.load(HEAD) as head:
            self.layer = int(head["layer"])
            self.w, self.b = head["w"], head["b"]
            self.buckets = head["buckets"]
        options = {"revision": REVISION} if model == MODEL else {}
        self.tokenizer = AutoTokenizer.from_pretrained(model, **options)
        self.model = AutoModel.from_pretrained(
            model,
            dtype=torch.bfloat16,
            device_map="cuda",
            attn_implementation="sdpa",
            **options,
        ).eval()

    def readout(self, hidden):
        score = hidden @ self.w + self.b
        length = np.square(np.clip(score, 1, np.sqrt(2048)))
        return int(self.buckets[np.searchsorted(self.buckets[:-1], length)])

    @torch.inference_mode()
    def predict(self, prompt: str) -> int:
        """Return the TokenScale bucket ID (100, 350 or 610)."""
        if not prompt.strip():
            raise ValueError("Provide a nonempty user prompt.")
        ids = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt.strip()}],
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=False,
        )
        if ids.shape[1] > 8192:
            raise ValueError("The formatted prompt exceeds 8192 tokens.")

        features = []

        def capture(module, args, output):
            h = output[0] if isinstance(output, tuple) else output
            features.append(h[0, -1].float())

        handle = self.model.layers[self.layer - 1].register_forward_hook(capture)
        try:
            self.model(input_ids=ids.to(self.model.device), use_cache=False)
        finally:
            handle.remove()
        return self.readout(features[0].cpu().numpy())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt")
    parser.add_argument(
        "--model", default=MODEL, help="Local Llama checkpoint directory"
    )
    args = parser.parse_args()
    print(OutputPredictor(args.model).predict(args.prompt))
