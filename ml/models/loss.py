"""
Multi-Task Loss for ST-GSN.
Formulates the joint optimization objective:
    L_total = L_POI + beta * L_spectral + gamma * L_context

Where:
- L_POI: CrossEntropy loss for next POI classification
- L_spectral: Spectral consistency loss enforcing frequency-domain graph regularity
- L_context: MSE loss for context dynamics regression (dwell time + travel time)
- beta: Weight parameter for spectral loss (default 0.1)
- gamma: Weight parameter for context dynamics loss (default 0.05)
"""

from typing import Dict, Optional, Tuple, Union

import torch
import torch.nn as nn
import torch.nn.functional as F


class STGSNLoss(nn.Module):
    """
    Multi-task loss module for ST-GSN.
    """
    def __init__(
        self,
        beta: float = 0.1,
        gamma: float = 0.05,
        ignore_index: int = 0,
        label_smoothing: float = 0.0
    ):
        super().__init__()
        self.beta = beta
        self.gamma = gamma
        self.ignore_index = ignore_index
        self.poi_criterion = nn.CrossEntropyLoss(
            ignore_index=ignore_index,
            label_smoothing=label_smoothing
        )
        self.context_criterion = nn.MSELoss()

    def forward(
        self,
        poi_logits: torch.Tensor,
        spectral_pred: torch.Tensor,
        context_pred: torch.Tensor,
        target_poi_ids: torch.Tensor,
        target_dwell_times: Optional[torch.Tensor] = None,
        target_travel_times: Optional[torch.Tensor] = None,
        target_spectral: Optional[torch.Tensor] = None
    ) -> Tuple[torch.Tensor, Dict[str, float]]:
        """
        Compute joint multi-task loss.

        Args:
            poi_logits: (B, num_pois) Classification logits
            spectral_pred: (B, embedding_dim) Predicted spectral embedding
            context_pred: (B, 2) Predicted [dwell_time, travel_time]
            target_poi_ids: (B,) Ground truth next POI IDs
            target_dwell_times: (B,) Ground truth dwell times (optional)
            target_travel_times: (B,) Ground truth travel times (optional)
            target_spectral: (B, embedding_dim) Ground truth spectral representation (optional)

        Returns:
            total_loss: Scalar torch.Tensor
            loss_dict: Dictionary containing component loss values as floats
        """
        # 1. Next POI Classification Loss
        l_poi = self.poi_criterion(poi_logits, target_poi_ids)

        # 2. Spectral Consistency Loss
        # Enforces that the trajectory's spectral representation aligns with
        # the graph spectral manifold
        if target_spectral is not None:
            l_spectral = F.mse_loss(spectral_pred, target_spectral)
        else:
            # Self-consistency regularization: penalize high-frequency variance
            # and normalize spectral prediction energy
            l_spectral = torch.mean(torch.sum(spectral_pred ** 2, dim=-1)) * 0.01

        # 3. Context Dynamics Regression Loss (Dwell Time + Travel Time)
        if target_dwell_times is not None and target_travel_times is not None:
            # Stack target dwell and travel times: (B, 2)
            target_context = torch.stack(
                [target_dwell_times.float(), target_travel_times.float()], dim=-1
            )
            # Use log1p transformation to stabilize wide time scale variance
            pred_ctx_log = torch.log1p(F.relu(context_pred))
            tgt_ctx_log = torch.log1p(F.relu(target_context))
            l_context = self.context_criterion(pred_ctx_log, tgt_ctx_log)
        else:
            # If no context targets provided, zero out context loss
            l_context = torch.tensor(0.0, device=poi_logits.device)

        # 4. Joint Multi-Task Total Loss
        total_loss = l_poi + (self.beta * l_spectral) + (self.gamma * l_context)

        loss_dict = {
            "loss": total_loss.item(),
            "l_poi": l_poi.item(),
            "l_spectral": l_spectral.item() if isinstance(l_spectral, torch.Tensor) else l_spectral,
            "l_context": l_context.item() if isinstance(l_context, torch.Tensor) else l_context,
        }

        return total_loss, loss_dict
