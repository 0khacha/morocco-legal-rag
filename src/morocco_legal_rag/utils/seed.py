"""Deterministic seeding for every random number generator the project may use."""

from __future__ import annotations

import importlib
import importlib.util
import os
import random


def set_seed(seed: int) -> list[str]:
    """Seed Python, and NumPy / PyTorch when they are installed.

    NumPy and PyTorch are optional dependencies, so they are imported lazily.

    Args:
        seed: Non-negative integer seed.

    Returns:
        Names of the libraries that were seeded, in order.

    Raises:
        ValueError: If ``seed`` is negative.
    """
    if seed < 0:
        msg = f"seed must be non-negative, got {seed}"
        raise ValueError(msg)

    seeded = ["random"]
    random.seed(seed)
    # Only affects subprocesses; hash randomisation of this process is fixed at start-up.
    os.environ["PYTHONHASHSEED"] = str(seed)

    if importlib.util.find_spec("numpy") is not None:
        numpy = importlib.import_module("numpy")
        numpy.random.seed(seed)
        seeded.append("numpy")

    if importlib.util.find_spec("torch") is not None:
        torch = importlib.import_module("torch")
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        seeded.append("torch")

    return seeded
