"""
Training Pipeline for Spatio-Temporal Graph Spectral Network (ST-GSN).
Handles:
- Dataset loading and chronological splitting
- Multi-relational POI graph construction (spatial, temporal, semantic)
- Joint multi-task optimization with Adam and weight decay
- Learning rate scheduling and early stopping
- Comprehensive checkpointing and metric logging (Loss, HR@10, NDCG@10, HR@20, NDCG@20)
"""

import os
import sys
import time
import argparse
from typing import Dict, Any

import torch
import torch.optim as optim
from torch.optim.lr_scheduler import ReduceLROnPlateau

# Add root project path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ml.models.stgsn import STGSNModel, STGSNConfig
from ml.models.loss import STGSNLoss
from ml.preprocessing.data_loader import create_dataloaders
from ml.preprocessing.graph_builder import (
    build_spatial_graph,
    build_temporal_graph,
    build_semantic_graph,
    build_combined_adjacency
)
from ml.evaluation.metrics import compute_metrics


def train_one_epoch(
    model: STGSNModel,
    dataloader: torch.utils.data.DataLoader,
    criterion: STGSNLoss,
    optimizer: optim.Optimizer,
    adjacency_matrix: torch.Tensor,
    device: torch.device
) -> Dict[str, float]:
    """Runs a single training epoch."""
    model.train()
    total_loss = 0.0
    total_poi_loss = 0.0
    total_spectral_loss = 0.0
    total_context_loss = 0.0
    num_batches = 0

    adj_dev = adjacency_matrix.to(device)

    for batch in dataloader:
        poi_ids = batch["poi_ids"].to(device)
        categories = batch["categories"].to(device)
        timestamps = batch["timestamps"].to(device)
        dwell_times = batch["dwell_times"].to(device)
        travel_times = batch["travel_times"].to(device)
        target_pois = batch["target_poi"].to(device)
        target_dwells = batch["target_dwell"].to(device)
        target_travels = batch["target_travel"].to(device)

        optimizer.zero_grad()

        # Forward pass
        poi_logits, spectral_pred, context_pred = model(
            poi_ids=poi_ids,
            categories=categories,
            timestamps=timestamps,
            dwell_times=dwell_times,
            travel_times=travel_times,
            adjacency_matrix=adj_dev
        )

        # Multi-task loss
        loss, loss_dict = criterion(
            poi_logits=poi_logits,
            spectral_pred=spectral_pred,
            context_pred=context_pred,
            target_poi_ids=target_pois,
            target_dwell_times=target_dwells,
            target_travel_times=target_travels
        )

        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
        optimizer.step()

        total_loss += loss_dict["loss"]
        total_poi_loss += loss_dict["l_poi"]
        total_spectral_loss += loss_dict["l_spectral"]
        total_context_loss += loss_dict["l_context"]
        num_batches += 1

    return {
        "train_loss": total_loss / max(num_batches, 1),
        "l_poi": total_poi_loss / max(num_batches, 1),
        "l_spectral": total_spectral_loss / max(num_batches, 1),
        "l_context": total_context_loss / max(num_batches, 1),
    }


def validate(
    model: STGSNModel,
    dataloader: torch.utils.data.DataLoader,
    criterion: STGSNLoss,
    adjacency_matrix: torch.Tensor,
    device: torch.device
) -> Dict[str, float]:
    """Evaluates validation loss and recommendation metrics."""
    model.eval()
    total_loss = 0.0
    num_batches = 0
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
            target_dwells = batch["target_dwell"].to(device)
            target_travels = batch["target_travel"].to(device)

            poi_logits, spectral_pred, context_pred = model(
                poi_ids=poi_ids,
                categories=categories,
                timestamps=timestamps,
                dwell_times=dwell_times,
                travel_times=travel_times,
                adjacency_matrix=adj_dev
            )

            loss, loss_dict = criterion(
                poi_logits=poi_logits,
                spectral_pred=spectral_pred,
                context_pred=context_pred,
                target_poi_ids=target_pois,
                target_dwell_times=target_dwells,
                target_travel_times=target_travels
            )

            total_loss += loss_dict["loss"]
            num_batches += 1

            all_logits.append(poi_logits.cpu())
            all_targets.append(target_pois.cpu())

    val_loss = total_loss / max(num_batches, 1)
    all_logits_tensor = torch.cat(all_logits, dim=0)
    all_targets_tensor = torch.cat(all_targets, dim=0)

    metrics = compute_metrics(all_logits_tensor, all_targets_tensor, ks=[10, 20])
    metrics["val_loss"] = val_loss
    return metrics


def parse_args():
    parser = argparse.ArgumentParser(description="Train ST-GSN Model for Next-POI Recommendation")
    # Dataset and paths
    parser.add_argument("--dataset", type=str, default="foursquare_nyc",
                        choices=["foursquare_nyc", "foursquare_tky", "gowalla"],
                        help="Check-in dataset name")
    parser.add_argument("--data_dir", type=str, default="ml/datasets",
                        help="Path to datasets folder")
    parser.add_argument("--checkpoint_dir", type=str, default="ml/checkpoints",
                        help="Path to store trained checkpoints")
    # Hyperparameters
    parser.add_argument("--epochs", type=int, default=30, help="Number of training epochs")
    parser.add_argument("--batch_size", type=int, default=64, help="Batch size")
    parser.add_argument("--lr", type=float, default=0.001, help="Learning rate (Adam)")
    parser.add_argument("--weight_decay", type=float, default=0.0001, help="L2 regularization")
    parser.add_argument("--embedding_dim", type=int, default=64, help="Embedding dimension")
    parser.add_argument("--num_spectral_layers", type=int, default=2, help="Number of SpectralConv layers")
    parser.add_argument("--num_attention_heads", type=int, default=4, help="Number of attention heads")
    parser.add_argument("--dropout", type=float, default=0.1, help="Dropout probability")
    parser.add_argument("--beta", type=float, default=0.1, help="Spectral consistency loss weight")
    parser.add_argument("--gamma", type=float, default=0.05, help="Context dynamics loss weight")
    parser.add_argument("--max_seq_len", type=int, default=20, help="Maximum trajectory sequence length")
    parser.add_argument("--patience", type=int, default=7, help="Early stopping patience")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu",
                        help="Computation device")
    return parser.parse_args()


def main():
    args = parse_args()
    torch.manual_seed(args.seed)
    os.makedirs(args.checkpoint_dir, exist_ok=True)
    device = torch.device(args.device)

    print("=" * 70)
    print(f"ST-GSN Training Pipeline | Dataset: {args.dataset} | Device: {device}")
    print("=" * 70)

    # 1. Prepare Data
    print("[1/5] Loading data and building chronological sequences...")
    train_loader, val_loader, test_loader, dataset = create_dataloaders(
        dataset_name=args.dataset,
        data_dir=args.data_dir,
        batch_size=args.batch_size,
        max_seq_len=args.max_seq_len,
        seed=args.seed
    )
    print(f"      POIs: {dataset.num_pois - 1} | Categories: {dataset.num_categories - 1}")
    print(f"      Train sequences: {len(dataset.train_sequences)} | Val: {len(dataset.val_sequences)} | Test: {len(dataset.test_sequences)}")

    # 2. Construct Multi-Relational Graph
    print("[2/5] Building spatial, temporal, and semantic POI graphs...")
    spatial_adj = build_spatial_graph(dataset.pois_df, dataset.num_pois)
    temporal_adj = build_temporal_graph(dataset.train_sequences, dataset.num_pois)
    semantic_adj = build_semantic_graph(dataset.pois_df, dataset.num_pois)
    combined_adj = build_combined_adjacency(spatial_adj, temporal_adj, semantic_adj)
    print("      Graph constructed successfully.")

    # 3. Initialize Model and Config
    print("[3/5] Instantiating STGSNModel and multi-task loss...")
    config = STGSNConfig(
        num_pois=dataset.num_pois,
        num_categories=dataset.num_categories,
        embedding_dim=args.embedding_dim,
        num_spectral_layers=args.num_spectral_layers,
        num_attention_heads=args.num_attention_heads,
        dropout=args.dropout,
        spectral_loss_weight=args.beta,
        context_loss_weight=args.gamma,
        max_seq_len=args.max_seq_len
    )
    model = STGSNModel(config).to(device)
    model.precompute_spectral_basis(combined_adj.to(device))

    # Optimizer, Criterion, Scheduler
    optimizer = optim.Adam(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=2, verbose=True)
    criterion = STGSNLoss(beta=args.beta, gamma=args.gamma, ignore_index=0)

    # 4. Training Loop
    print("[4/5] Starting training loop with early stopping...")
    best_ndcg = -1.0
    best_epoch = 0
    patience_counter = 0
    best_checkpoint_path = os.path.join(args.checkpoint_dir, f"stgsn_{args.dataset}_best.pt")

    header = f"{'Epoch':<6} | {'Train Loss':<10} | {'Val Loss':<10} | {'HR@10':<8} | {'NDCG@10':<8} | {'HR@20':<8} | {'NDCG@20':<8} | {'Time':<6}"
    print("-" * len(header))
    print(header)
    print("-" * len(header))

    for epoch in range(1, args.epochs + 1):
        t0 = time.time()
        train_stats = train_one_epoch(
            model=model,
            dataloader=train_loader,
            criterion=criterion,
            optimizer=optimizer,
            adjacency_matrix=combined_adj,
            device=device
        )

        val_stats = validate(
            model=model,
            dataloader=val_loader,
            criterion=criterion,
            adjacency_matrix=combined_adj,
            device=device
        )
        t_epoch = time.time() - t0

        scheduler.step(val_stats["NDCG@10"])

        print(
            f"{epoch:<6} | "
            f"{train_stats['train_loss']:<10.4f} | "
            f"{val_stats['val_loss']:<10.4f} | "
            f"{val_stats['HR@10'] * 100:>7.2f}% | "
            f"{val_stats['NDCG@10'] * 100:>7.2f}% | "
            f"{val_stats['HR@20'] * 100:>7.2f}% | "
            f"{val_stats['NDCG@20'] * 100:>7.2f}% | "
            f"{t_epoch:<5.1f}s"
        )

        # Early Stopping & Checkpoint Saving
        if val_stats["NDCG@10"] > best_ndcg:
            best_ndcg = val_stats["NDCG@10"]
            best_epoch = epoch
            patience_counter = 0

            # Save checkpoint
            checkpoint = {
                "epoch": epoch,
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "config": {
                    "num_pois": config.num_pois,
                    "num_categories": config.num_categories,
                    "embedding_dim": config.embedding_dim,
                    "num_spectral_layers": config.num_spectral_layers,
                    "num_attention_heads": config.num_attention_heads,
                    "dropout": config.dropout,
                    "spectral_loss_weight": config.spectral_loss_weight,
                    "context_loss_weight": config.context_loss_weight,
                    "max_seq_len": config.max_seq_len
                },
                "val_metrics": val_stats,
                "poi_mapping": dataset.poi_mapping,
                "category_mapping": dataset.category_mapping
            }
            torch.save(checkpoint, best_checkpoint_path)
            # Also save as default best_model.pt
            torch.save(checkpoint, os.path.join(args.checkpoint_dir, "best_model.pt"))
        else:
            patience_counter += 1
            if patience_counter >= args.patience:
                print(f"\n[Early Stopping] No improvement in NDCG@10 for {args.patience} epochs. Stopping at epoch {epoch}.")
                break

    # 5. Final Evaluation on Test Set
    print("\n[5/5] Loading best checkpoint for test set evaluation...")
    if os.path.exists(best_checkpoint_path):
        checkpoint = torch.load(best_checkpoint_path, map_location=device)
        model.load_state_dict(checkpoint["model_state_dict"])
        print(f"      Loaded best model from Epoch {checkpoint['epoch']} (Val NDCG@10: {checkpoint['val_metrics']['NDCG@10']*100:.2f}%)")

    test_stats = validate(
        model=model,
        dataloader=test_loader,
        criterion=criterion,
        adjacency_matrix=combined_adj,
        device=device
    )

    print("=" * 50)
    print("FINAL TEST SET METRICS")
    print("=" * 50)
    print(f"  HR@10:    {test_stats['HR@10'] * 100:.2f}%")
    print(f"  NDCG@10:  {test_stats['NDCG@10'] * 100:.2f}%")
    print(f"  HR@20:    {test_stats['HR@20'] * 100:.2f}%")
    print(f"  NDCG@20:  {test_stats['NDCG@20'] * 100:.2f}%")
    print(f"  Test Loss:{test_stats['val_loss']:.4f}")
    print("=" * 50)
    print(f"Checkpoint stored at: {best_checkpoint_path}")


if __name__ == "__main__":
    main()
