"""Select a single first exchange per ShareGPT parent and normalized prompt."""

import json
import random
from pathlib import Path

from tokenizers import Tokenizer

root = Path.home() / "scratch/leap"
tok = Tokenizer.from_file(str(root / "llama/tokenizer.json"))
data = json.loads((root / "share.json").read_bytes())
random.Random(42).shuffle(data)
parents, prompts, rows = set(), set(), []
for item in data:
    pair = item["conversations"][:2]
    if [m["from"] for m in pair] != ["human", "gpt"]:
        continue
    user, reply = (m["value"].strip() for m in pair)
    parent = item["id"].rsplit("_", 1)[0]
    key = " ".join(user.casefold().split())
    if not key or not reply or parent in parents or key in prompts or "<|" in user:
        continue
    # Exact template of the pinned NousResearch tokenizer.
    prompt = (
        "<|begin_of_text|><|start_header_id|>user<|end_header_id|>\n\n"
        + user
        + "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n"
    )
    ids = tok.encode(prompt, add_special_tokens=False).ids
    if len(ids) > 8192:
        continue
    parents.add(parent)
    prompts.add(key)
    rows.append(
        {
            "id": item["id"],
            "ids": ids,
            "reference": len(tok.encode(reply, add_special_tokens=False).ids),
        }
    )
    if len(rows) == 4240:
        break
assert len(rows) == 4240
print(len(rows), sum(len(r["ids"]) for r in rows), max(len(r["ids"]) for r in rows))
(root / "requests.json").write_text(json.dumps(rows))
