"""
Evaluation Script for ST-GSN.
Loads a trained checkpoint, runs test set inference, and outputs a formatted
table of next-POI recommendation metrics (HR@10, NDCG@10, HR@20, NDCG@20).
"""

import os
import sys
import argparse
from typing import Dict, List, Any

import torch
from torch.utils.data import DataLoader

# Add root project path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ml.models.stgsn import STGSNModel, STGSNConfig
from ml.preprocessing.data_loader import create_dataloaders
from ml.preprocessing.graph_builder import (
    build_spatial_graph,
    build_temporal_graph,
    build_semantic_graph,
    build_combined_adjacency
)
from ml.evaluation.metrics import compute_metrics


def evaluate_model(
    model: STGSNModel,
    dataloader: DataLoader,
    adjacency_matrix: torch.Tensor,
    device: torch.device,
    ks: List[int] = [5, 10, 20]
) -> Dict[str, float]:
    """
    Evaluates model across all batches in dataloader.
    """
    model.eval()
    all_logits = []
    all_targets = []

    adj_dev = adjacency_matrix.to(device)

    with torch.no_grad():
        for batch in dataloader:
            poi_ids = batch["poi_ids"].to(device)
            categories = batch["categories"].to(device)
            timestamps = batch["timestamps"].to(device)
            dwell_times = batch["dwell_times"].to(device)
            travel_times = batch["travel_times"].to(device)
            target_pois = batch["target_poi"].to(device)

            logits, _, _ = model(
                poi_ids=poi_ids,
                categories=categories,
                timestamps=timestamps,
                dwell_times=dwell_times,
                travel_times=travel_times,
                adjacency_matrix=adj_dev
            )

            all_logits.append(logits.cpu())
            all_targets.append(target_pois.cpu())

    all_logits_tensor = torch.cat(all_logits, dim=0)
    all_targets_tensor = torch.cat(all_targets, dim=0)

    return compute_metrics(all_logits_tensor, all_targets_tensor, ks=ks)


def print_results_table(metrics: Dict[str, float], title: str = "ST-GSN Evaluation Results"):
    """
    Prints a formatted evaluation table.
    """
    border = "=" * 48
    sub_border = "-" * 48
    print("\n" + border)
    print(f"{title:^48}")
    print(border)
    print(f"| {'Metric':<20} | {'Score':<21} |")
    print(sub_border)
    for k, v in sorted(metrics.items()):
        print(f"| {k:<20} | {v * 100:>18.2f}% |" if "HR" in k or "NDCG" in k else f"| {k:<20} | {v:>21.4f} |")
    print(border + "\n")


def parse_args():
    parser = argparse.ArgumentParser(description="Evaluate ST-GSN Checkpoint on Test Set")
    parser.add_argument("--checkpoint_path", type=str, default="ml/checkpoints/best_model.pt",
                        help="Path to trained model checkpoint")
    parser.add_argument("--dataset", type=str, default="foursquare_nyc",
                        choices=["foursquare_nyc", "foursquare_tky", "gowalla"],
                        help="Dataset to evaluate on")
    parser.add_argument("--data_dir", type=str, default="ml/datasets",
                        help="Root directory of datasets")
    parser.add_argument("--batch_size", type=int, default=64,
                        help="Batch size for evaluation")
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu",
                        help="Evaluation device")
    return parser.parse_args()


def main():
    args = parse_args()
    device = torch.device(args.device)
    print(f"[Evaluation] Using device: {device}")

    # 1. Load Data
    print(f"[Evaluation] Loading dataset: {args.dataset}")
    _, _, test_loader, dataset = create_dataloaders(
        dataset_name=args.dataset,
        data_dir=args.data_dir,
        batch_size=args.batch_size
    )

    # 2. Build Graph
    print("[Evaluation] Constructing multi-relational POI graph...")
    spatial_adj = build_spatial_graph(dataset.pois_df, dataset.num_pois)
    temporal_adj = build_temporal_graph(dataset.train_sequences + dataset.val_sequences, dataset.num_pois)
    semantic_adj = build_semantic_graph(dataset.pois_df, dataset.num_pois)
    combined_adj = build_combined_adjacency(spatial_adj, temporal_adj, semantic_adj)

    # 3. Load Model
    if not os.path.exists(args.checkpoint_path):
        print(f"[Warning] Checkpoint not found at '{args.checkpoint_path}'. Initializing fresh model for demonstration.")
        config = STGSNConfig(
            num_pois=dataset.num_pois,
            num_categories=dataset.num_categories,
            embedding_dim=64,
            num_spectral_layers=2,
            num_attention_heads=4
        )
        model = STGSNModel(config)
    else:
        print(f"[Evaluation] Loading checkpoint: {args.checkpoint_path}")
        checkpoint = torch.load(args.checkpoint_path, map_location=device)
        config_dict = checkpoint.get("config", {})
        if isinstance(config_dict, dict):
            config = STGSNConfig(**config_dict)
        else:
            config = config_dict
        model = STGSNModel(config)
        model.load_state_dict(checkpoint["model_state_dict"])

    model = model.to(device)
    model.precompute_spectral_basis(combined_adj.to(device))

    # 4. Evaluate
    print(f"[Evaluation] Evaluating on {len(test_loader.dataset)} test sequences...")
    results = evaluate_model(
        model=model,
        dataloader=test_loader,
        adjacency_matrix=combined_adj,
        device=device,
        ks=[5, 10, 20]
    )

    # 5. Print Results
    print_results_table(results, title=f"ST-GSN ({args.dataset.upper()}) Evaluation")


if __name__ == "__main__":
    main()
