"""
Inference Module for ST-GSN (Next-POI Recommendation).
Provides the STGSNPredictor class:
- Loads a trained ST-GSN checkpoint
- Handles model-not-found gracefully with sensible fallback
- Accepts raw or structured user trajectory histories
- Returns ranked top-K POI recommendations with confidence scores,
  predicted dwell times, and estimated travel times.
"""

import os
import sys
import logging
from typing import Dict, List, Optional, Union, Any

import torch
import torch.nn.functional as F

# Add root project path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ml.models.stgsn import STGSNModel, STGSNConfig

logger = logging.getLogger("STGSNPredictor")


class STGSNPredictor:
    """
    High-level inference predictor for Spatio-Temporal Graph Spectral Network.
    """
    def __init__(
        self,
        checkpoint_path: Optional[str] = "ml/checkpoints/best_model.pt",
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        self.device = torch.device(device)
        self.checkpoint_path = checkpoint_path
        self.model: Optional[STGSNModel] = None
        self.config: Optional[STGSNConfig] = None
        self.poi_to_idx: Dict[Any, int] = {}
        self.idx_to_poi: Dict[int, Any] = {}
        self.cat_to_idx: Dict[Any, int] = {}
        self.idx_to_cat: Dict[int, Any] = {}
        self.is_fallback: bool = False

        self._initialize()

    def _initialize(self):
        """Loads trained weights or initializes safe fallback."""
        if self.checkpoint_path and os.path.exists(self.checkpoint_path):
            try:
                logger.info(f"Loading ST-GSN checkpoint from '{self.checkpoint_path}'...")
                checkpoint = torch.load(self.checkpoint_path, map_location=self.device)
                
                config_data = checkpoint.get("config", {})
                if isinstance(config_data, dict):
                    self.config = STGSNConfig(**config_data)
                elif isinstance(config_data, STGSNConfig):
                    self.config = config_data
                else:
                    self.config = STGSNConfig(num_pois=500, num_categories=50)

                self.model = STGSNModel(self.config).to(self.device)
                self.model.load_state_dict(checkpoint["model_state_dict"])
                self.model.eval()

                # Load mappings if available
                self.poi_to_idx = checkpoint.get("poi_mapping", {})
                self.idx_to_poi = {v: k for k, v in self.poi_to_idx.items()}
                self.cat_to_idx = checkpoint.get("category_mapping", {})
                self.idx_to_cat = {v: k for k, v in self.cat_to_idx.items()}
                self.is_fallback = False
                logger.info(f"ST-GSN Model loaded successfully with {self.config.num_pois} POIs.")
                return
            except Exception as e:
                logger.warning(f"Error loading checkpoint at '{self.checkpoint_path}': {e}. Using fallback.")

        # Graceful fallback when model checkpoint is not found
        logger.warning(
            f"Checkpoint '{self.checkpoint_path}' not found. Initializing STGSNPredictor in fallback mode."
        )
        self.is_fallback = True
        self.config = STGSNConfig(
            num_pois=300,
            num_categories=30,
            embedding_dim=64,
            num_spectral_layers=2,
            num_attention_heads=4
        )
        self.model = STGSNModel(self.config).to(self.device)
        self.model.eval()

    def predict_next_pois(
        self,
        user_trajectory: List[Dict[str, Any]],
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Generates top-K next POI recommendations given a user's recent trajectory.

        Args:
            user_trajectory: List of recent check-in events in chronological order.
                Each dict can contain:
                - 'poi_id': original string POI ID or integer index
                - 'category': category name or integer index (optional)
                - 'timestamp': unix epoch in seconds (optional)
                - 'dwell_time': duration at POI in hours (optional)
                - 'travel_time': transit time in hours (optional)
            top_k: Number of recommendations to return

        Returns:
            List of recommendation dicts sorted by score:
            [
                {
                    "rank": 1,
                    "poi_id": "POI_42",
                    "poi_index": 42,
                    "score": 0.3541,
                    "predicted_dwell_time_hours": 1.45,
                    "predicted_travel_time_hours": 0.38
                },
                ...
            ]
        """
        if not user_trajectory:
            return []

        # Parse and encode trajectory
        seq_pois = []
        seq_cats = []
        seq_times = []
        seq_dwells = []
        seq_travels = []

        base_time = 1672531200.0  # Jan 2023 default reference

        for i, checkin in enumerate(user_trajectory):
            # Resolve POI index
            raw_poi = checkin.get("poi_id", 1)
            poi_idx = self.poi_to_idx.get(raw_poi, raw_poi if isinstance(raw_poi, int) else 1)
            # Bound within valid vocabulary
            poi_idx = max(1, min(poi_idx, self.config.num_pois - 1))
            seq_pois.append(poi_idx)

            # Resolve Category index
            raw_cat = checkin.get("category", 1)
            cat_idx = self.cat_to_idx.get(raw_cat, raw_cat if isinstance(raw_cat, int) else 1)
            cat_idx = max(1, min(cat_idx, self.config.num_categories - 1))
            seq_cats.append(cat_idx)

            # Resolve Timestamp
            ts = float(checkin.get("timestamp", base_time + (i * 3600)))
            seq_times.append(ts)

            # Resolve Dwell and Travel times
            dwell = float(checkin.get("dwell_time", 1.0))
            travel = float(checkin.get("travel_time", 0.5))
            seq_dwells.append(dwell)
            seq_travels.append(travel)

        # Truncate to max sequence length if necessary
        if len(seq_pois) > self.config.max_seq_len:
            seq_pois = seq_pois[-self.config.max_seq_len:]
            seq_cats = seq_cats[-self.config.max_seq_len:]
            seq_times = seq_times[-self.config.max_seq_len:]
            seq_dwells = seq_dwells[-self.config.max_seq_len:]
            seq_travels = seq_travels[-self.config.max_seq_len:]

        # Convert to batch tensors (Batch size = 1)
        poi_tensor = torch.tensor([seq_pois], dtype=torch.long, device=self.device)
        cat_tensor = torch.tensor([seq_cats], dtype=torch.long, device=self.device)
        time_tensor = torch.tensor([seq_times], dtype=torch.float32, device=self.device)
        dwell_tensor = torch.tensor([seq_dwells], dtype=torch.float32, device=self.device)
        travel_tensor = torch.tensor([seq_travels], dtype=torch.float32, device=self.device)

        # Run inference
        with torch.no_grad():
            poi_logits, _, context_pred = self.model(
                poi_ids=poi_tensor,
                categories=cat_tensor,
                timestamps=time_tensor,
                dwell_times=dwell_tensor,
                travel_times=travel_tensor
            )

            # Mask out padding index 0
            poi_logits[0, 0] = float('-inf')

            # Compute normalized probabilities
            probs = F.softmax(poi_logits, dim=-1)[0]  # (num_pois,)
            pred_dwell = float(F.relu(context_pred[0, 0]).item())
            pred_travel = float(F.relu(context_pred[0, 1]).item())

            actual_k = min(top_k, self.config.num_pois - 1)
            top_scores, top_indices = torch.topk(probs, k=actual_k)

        recommendations = []
        for rank, (score, idx_t) in enumerate(zip(top_scores.tolist(), top_indices.tolist()), start=1):
            idx = int(idx_t)
            original_poi_id = self.idx_to_poi.get(idx, f"POI_{idx}")
            recommendations.append({
                "rank": rank,
                "poi_id": original_poi_id,
                "poi_index": idx,
                "score": round(score, 4),
                "predicted_dwell_time_hours": round(pred_dwell, 2),
                "predicted_travel_time_hours": round(pred_travel, 2),
                "is_fallback": self.is_fallback
            })

        return recommendations
