"""Fit frozen LEAP readouts and evaluate once on the held-out partition."""

import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path.home() / "scratch/leap"
TRAIN, VALID, TEST = slice(0, 2880), slice(2880, 3240), slice(3240, 4240)
GRID = np.logspace(-4, 4, 9)  # First six values follow LEAP Appendix C.1.
BUCKETS = [100, 350, 610]


def bucket(length, bins=BUCKETS):
    return np.searchsorted(bins[:-1], length, side="left")


def predict(x, w, b):
    return np.square(np.clip(x @ w + b, 1, np.sqrt(2048)))


def candidates(h, targets):
    # Dual Ridge with unpenalized intercept. Each column is a label protocol.
    mu = h[TRAIN].mean(0)
    scale = h[TRAIN].std(0)
    scale[scale == 0] = 1
    x = (h[TRAIN] - mu) / scale
    y = targets[TRAIN]
    intercept = y.mean(0)
    d, u = np.linalg.eigh(x @ x.T)
    projected = u.T @ (y - intercept)
    dual = u @ (projected[:, :, None] / (d[:, None, None] + GRID)).reshape(len(y), -1)
    weights = ((x.T @ dual) / scale[:, None]).reshape(len(mu), -1, len(GRID))
    return weights, intercept[:, None] - np.einsum("d,dij->ij", mu, weights)


def metrics(y, pred, bins):
    t, p = bucket(y[TEST], bins), bucket(pred, bins)
    cm = np.zeros((len(bins), len(bins)), int)
    np.add.at(cm, (t, p), 1)
    n = len(t)
    a = np.trace(cm) / n
    z = 1.96
    center = (a + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(a * (1 - a) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    majority = np.bincount(bucket(y[TRAIN], bins)).argmax()
    return {
        "accuracy": a,
        "wilson95": [center - half, center + half],
        "matrix": cm.tolist(),
        "recall": (cm.diagonal() / cm.sum(1)).tolist(),
        "majority_train_index": int(majority),
        "baseline": float(np.mean(t == majority)),
        "macro_f1": float(np.mean(2 * cm.diagonal() / (cm.sum(0) + cm.sum(1)))),
    }


def main():
    rows = json.loads((ROOT / "requests.json").read_text())
    shards = [np.load(ROOT / f"features{i}.npz") for i in range(2)]
    layers = shards[0]["layers"]
    assert np.array_equal(layers, shards[1]["layers"])
    indices = np.concatenate([s["indices"] for s in shards])
    order = np.argsort(indices)
    assert np.array_equal(indices[order], np.arange(4240))
    x = np.concatenate([s["x"] for s in shards])[order]
    assert np.isfinite(x).all()
    lengths = {}
    for i in range(2):
        lengths.update(json.loads((ROOT / f"lengths{i}.json").read_text()))
    draws = [lengths[str(i)] for i in range(len(rows))]
    assert all(
        len(a) == 1 + (i < 2880) and min(a) > 0 and max(a) <= 2048
        for i, a in enumerate(draws)
    )
    generated = np.array([a[0] for a in draws])
    reference = np.array([r["reference"] for r in rows]).clip(1, 2048)
    with open("labels.csv", "w") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "split", "input_tokens", "reference", "draw1", "draw2"])
        for i, (r, a) in enumerate(zip(rows, draws)):
            split = (
                "train"
                if i < TRAIN.stop
                else "validation"
                if i < VALID.stop
                else "test"
            )
            writer.writerow(
                [
                    r["id"],
                    split,
                    len(r["ids"]),
                    reference[i],
                    a[0],
                    a[1] if len(a) > 1 else "",
                ]
            )
    targets = np.column_stack(([np.sqrt(a).mean() for a in draws], np.sqrt(reference)))
    names = ["generated", "reference"]
    best, log = {}, []
    for k, layer in enumerate(layers):
        h = x[:, k].astype(float)
        w, b = candidates(h, targets)
        for j, (name, y) in enumerate(zip(names, [generated, reference])):
            val = predict(h[VALID], w[:, j], b[j])
            mae = abs(val - y[VALID, None]).mean(0)
            acc = (bucket(val) == bucket(y[VALID, None])).mean(0)
            for label, idx in [
                (name, mae[:6].argmin()),
                (name + "_tuned", np.lexsort((mae, -acc))[0]),
            ]:
                record = {
                    "label": label,
                    "layer": int(layer),
                    "alpha": float(GRID[idx]),
                    "validation_mae": float(mae[idx]),
                    "validation_acc": float(acc[idx]),
                }
                log.append(record)
                score = (
                    (-acc[idx], mae[idx]) if label.endswith("_tuned") else (mae[idx],)
                )
                if label not in best or score < best[label][0]:
                    best[label] = score, record, k, w[:, j, idx], b[j, idx], y
        print(layer, log[-4:], flush=True)
    results = {}
    predictions = {}
    for name, (_, record, k, w, b, y) in best.items():
        np.savez(
            name + ".npz",
            w=w.astype("f"),
            b=np.float32(b),
            layer=layers[k],
            buckets=BUCKETS,
        )
        with np.load(name + ".npz") as model:
            pred = predict(x[TEST, k], model["w"], model["b"])
        predictions[name] = pred
        results[name] = dict(
            **record,
            test_mae=float(abs(pred - y[TEST]).mean()),
            capped=int((y[TEST] == 2048).sum()),
            table3=metrics(y, pred, BUCKETS),
            repo5=metrics(y, pred, [16, 128, 256, 384, 512]),
            nearest=metrics(y, pred, [225, 480, 610]),
        )
    Path("metrics.json").write_text(
        json.dumps({"test": results, "validation": log}, indent=2) + "\n"
    )
    with open("predictions.csv", "w") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "id",
                "input_tokens",
                "generated",
                "reference",
                *[name + "_prediction" for name in predictions],
            ]
        )
        for i, r in enumerate(rows[TEST]):
            writer.writerow(
                [
                    r["id"],
                    len(r["ids"]),
                    generated[TEST][i],
                    reference[TEST][i],
                    *(p[i] for p in predictions.values()),
                ]
            )


if __name__ == "__main__":
    main()
