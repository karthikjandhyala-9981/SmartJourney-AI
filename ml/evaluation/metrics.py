"""
Evaluation Metrics for Next-POI Recommendation.
Implements:
- Hit Rate @ K (HR@K)
- Normalized Discounted Cumulative Gain @ K (NDCG@K)
- Batch multi-metric evaluation
"""

from typing import Dict, List, Union

import numpy as np
import torch


def hit_rate_at_k(
    predictions: Union[torch.Tensor, np.ndarray],
    targets: Union[torch.Tensor, np.ndarray],
    k: int = 10
) -> float:
    """
    Computes Hit Rate @ K (HR@K).
    Measures the proportion of test instances where the ground-truth POI is
    ranked among the top-K recommendations.

    Args:
        predictions: (B, num_pois) logits or (B, K) pre-computed top-k indices
        targets: (B,) Ground truth POI IDs
        k: Cutoff rank (e.g. 10, 20)

    Returns:
        Hit Rate @ K as a float between 0.0 and 1.0
    """
    if isinstance(predictions, np.ndarray):
        predictions = torch.from_numpy(predictions)
    if isinstance(targets, np.ndarray):
        targets = torch.from_numpy(targets)

    targets = targets.view(-1, 1).to(predictions.device)

    # Check if predictions are logits or already top-k indices
    if predictions.dim() == 2 and predictions.size(1) > k:
        _, topk_indices = torch.topk(predictions, k=k, dim=-1)
    else:
        topk_indices = predictions[:, :k]

    # Check whether target is present in top-k
    hits = (topk_indices == targets).any(dim=-1).float()
    return hits.mean().item()


def ndcg_at_k(
    predictions: Union[torch.Tensor, np.ndarray],
    targets: Union[torch.Tensor, np.ndarray],
    k: int = 10
) -> float:
    """
    Computes Normalized Discounted Cumulative Gain @ K (NDCG@K).
    Accounts for the rank position of the hit:
        DCG@K = 1 / log2(rank + 1)   (if hit within top K, rank is 1-indexed)
        IDCG@K = 1.0                 (single ground-truth item)

    Args:
        predictions: (B, num_pois) logits or (B, K) pre-computed top-k indices
        targets: (B,) Ground truth POI IDs
        k: Cutoff rank (e.g. 10, 20)

    Returns:
        NDCG @ K as a float between 0.0 and 1.0
    """
    if isinstance(predictions, np.ndarray):
        predictions = torch.from_numpy(predictions)
    if isinstance(targets, np.ndarray):
        targets = torch.from_numpy(targets)

    targets = targets.view(-1, 1).to(predictions.device)

    # Get top-k indices
    if predictions.dim() == 2 and predictions.size(1) > k:
        _, topk_indices = torch.topk(predictions, k=k, dim=-1)
    else:
        topk_indices = predictions[:, :k]

    # Find matches
    matches = (topk_indices == targets)  # (B, k) boolean

    # Ranks: [1, 2, ..., k]
    ranks = torch.arange(1, k + 1, device=predictions.device).float()
    discounts = 1.0 / torch.log2(ranks + 1.0)  # (k,)

    # Compute DCG (IDCG = 1.0 for single positive item)
    dcg = (matches.float() * discounts.unsqueeze(0)).sum(dim=-1)
    return dcg.mean().item()


def compute_metrics(
    predictions: Union[torch.Tensor, np.ndarray],
    targets: Union[torch.Tensor, np.ndarray],
    ks: List[int] = [5, 10, 20]
) -> Dict[str, float]:
    """
    Computes HR@K and NDCG@K across multiple K values.

    Returns:
        Dict with keys like 'HR@10', 'NDCG@10', 'HR@20', 'NDCG@20'
    """
    results = {}
    for k in ks:
        results[f"HR@{k}"] = hit_rate_at_k(predictions, targets, k=k)
        results[f"NDCG@{k}"] = ndcg_at_k(predictions, targets, k=k)
    return results
