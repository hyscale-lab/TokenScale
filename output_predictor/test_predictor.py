import unittest
from unittest.mock import patch

import numpy as np

import evaluate as ev


class PredictorTest(unittest.TestCase):
    def test_boundary(self):
        np.testing.assert_array_equal(
            ev.bucket([1, 100, 100.01, 101, 350, 351, 610, 2048]),
            [0, 0, 1, 1, 1, 2, 2, 2],
        )
        np.testing.assert_allclose(
            ev.predict(np.eye(3), np.array([-3.0, 4.0, 100.0]), 0), [1, 16, 2048]
        )

    @patch.object(ev, "TRAIN", slice(0, 20))
    def test_ridge(self):
        rng = np.random.default_rng(42)
        x = rng.normal(size=(23, 32))
        y = rng.normal(size=(23, 2))
        x[:, 0] = 5
        x[20:] += 20
        w, b = ev.candidates(x, y)
        mean = x[:20].mean(0)
        scale = x[:20].std(0)
        scale[0] = 1
        z = (x - mean) / scale
        for i, a in enumerate(ev.GRID):
            target = y[:20] - y[:20].mean(0)
            coef = np.linalg.solve(
                z[:20].T @ z[:20] + a * np.eye(32), z[:20].T @ target
            )
            np.testing.assert_allclose(
                x @ w[:, :, i] + b[:, i], z @ coef + y[:20].mean(0), atol=1e-7
            )


if __name__ == "__main__":
    unittest.main()
