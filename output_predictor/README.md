# Output Bucket Predictor

This [LEAP](https://arxiv.org/abs/2610.41359) predictor estimates the output bucket for a new prompt during Llama-3.1-8B-Instruct prefill. It achieved **84.5% three-bucket accuracy** on 1,000 held-out ShareGPT prompts.

## Predict a bucket

Run from the repository root on a CUDA GPU with BF16 support.

```bash
python -m pip install torch transformers accelerate numpy
python output_predictor/predict.py "What is the capital of France? Answer in one word."
```

The first run downloads the pinned [Llama checkpoint](https://huggingface.co/NousResearch/Meta-Llama-3.1-8B-Instruct). To use a local copy, add `--model "$HOME/scratch/leap/llama"`.

The example returns `100` (Short). To reuse the model across prompts in Python, load it once and call `predict` for each request.

```python
from output_predictor.predict import OutputPredictor

predictor = OutputPredictor()
bucket_id = predictor.predict("What is the capital of France? Answer in one word.")
```

| ID | Bucket | Predicted output length |
|---:|---|---|
| 100 | Short | ≤ 100 tokens |
| 350 | Medium | > 100 and ≤ 350 tokens |
| 610 | Long | > 350 tokens, including lengths above 610 |

## How it works

We trained only the [Ridge regression head](generated_tuned.npz) and kept Llama frozen. The head contains 4,096 weights and one bias with feature normalization folded in.

[`predict.py`](predict.py) applies Llama’s chat template and takes the final prompt token’s hidden state `h` after transformer block 29. It computes `clip(h @ w + b, 1, sqrt(2048))²` and maps that length to the table above. No response generation or saved predictions are needed.
