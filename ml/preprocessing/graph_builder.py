"""
Graph Construction Module for ST-GSN.
Builds multi-relational POI graphs:
1. Spatial Graph: Distance-based edges using thresholded Gaussian kernel on Haversine distance.
2. Temporal Graph: Trajectory transition frequency matrix capturing sequential flow.
3. Semantic Graph: Category similarity edges capturing contextual function.
4. Combined Graph: Weighted fusion of spatial, temporal, and semantic topologies.
5. Node Features: Multidimensional features (lat, lon, category one-hot, visit frequency).
"""

import math
from typing import Dict, List, Optional, Tuple, Union, Any

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Computes great-circle distance between two geographic coordinates in kilometers.
    """
    R = 6371.0  # Earth's mean radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def build_spatial_graph(
    pois_df: pd.DataFrame,
    num_pois: int,
    distance_threshold_km: float = 5.0,
    sigma_km: float = 2.0
) -> torch.Tensor:
    """
    Constructs distance-based spatial adjacency matrix using thresholded Gaussian kernel:
        A_ij = exp(-d_ij^2 / sigma^2) if d_ij <= threshold else 0.0

    Args:
        pois_df: DataFrame containing ['poi_id_idx', 'lat', 'lon']
        num_pois: Total number of POIs (including index 0)
        distance_threshold_km: Cutoff distance threshold in km
        sigma_km: Gaussian kernel bandwidth parameter

    Returns:
        spatial_adj: (num_pois, num_pois) FloatTensor
    """
    adj = np.zeros((num_pois, num_pois), dtype=np.float32)

    # Extract coordinates
    coords = {}
    for _, row in pois_df.iterrows():
        idx = int(row["poi_id_idx"])
        lat = float(row["lat"])
        lon = float(row["lon"])
        coords[idx] = (lat, lon)

    poi_indices = list(coords.keys())
    for i in range(len(poi_indices)):
        idx_i = poi_indices[i]
        lat1, lon1 = coords[idx_i]
        for j in range(i, len(poi_indices)):
            idx_j = poi_indices[j]
            lat2, lon2 = coords[idx_j]
            dist = haversine_distance(lat1, lon1, lat2, lon2)
            if dist <= distance_threshold_km:
                weight = math.exp(-(dist ** 2) / (sigma_km ** 2))
                adj[idx_i, idx_j] = weight
                adj[idx_j, idx_i] = weight

    return torch.from_numpy(adj)


def build_temporal_graph(
    trajectories: List[Dict[str, Any]],
    num_pois: int,
    normalize: bool = True
) -> torch.Tensor:
    """
    Constructs temporal transition graph from trajectory sequences.
    Edge weight A_ij corresponds to transition frequency from POI i to POI j.

    Args:
        trajectories: List of trajectory sequence dicts with 'poi_ids'
        num_pois: Total number of POIs (including index 0)
        normalize: Whether to row-normalize transition probabilities

    Returns:
        temporal_adj: (num_pois, num_pois) FloatTensor
    """
    adj = np.zeros((num_pois, num_pois), dtype=np.float32)

    for seq in trajectories:
        pois = seq["poi_ids"]
        # Handle numpy or tensor
        if isinstance(pois, torch.Tensor):
            pois = pois.cpu().numpy()
        for t in range(len(pois) - 1):
            src = int(pois[t])
            dst = int(pois[t + 1])
            if src > 0 and dst > 0:
                adj[src, dst] += 1.0

        # Also account for transition into the target POI
        if "target_poi" in seq:
            tgt = int(seq["target_poi"])
            last_src = int(pois[-1])
            if last_src > 0 and tgt > 0:
                adj[last_src, tgt] += 1.0

    if normalize:
        # Row normalization with laplace smoothing for nonzero rows
        row_sums = adj.sum(axis=-1, keepdims=True)
        row_sums[row_sums == 0] = 1.0
        adj = adj / row_sums

    # Make symmetric to support spectral decomposition
    adj_sym = 0.5 * (adj + adj.T)
    return torch.from_numpy(adj_sym)


def build_semantic_graph(
    pois_df: pd.DataFrame,
    num_pois: int
) -> torch.Tensor:
    """
    Constructs semantic adjacency matrix based on POI category similarity.
    A_ij = 1.0 if category(i) == category(j) else 0.0

    Args:
        pois_df: DataFrame containing ['poi_id_idx', 'category_idx']
        num_pois: Total number of POIs (including index 0)

    Returns:
        semantic_adj: (num_pois, num_pois) FloatTensor
    """
    adj = np.zeros((num_pois, num_pois), dtype=np.float32)

    cat_map = {}
    for _, row in pois_df.iterrows():
        idx = int(row["poi_id_idx"])
        cat = int(row["category_idx"])
        cat_map[idx] = cat

    # Group POIs by category
    category_groups: Dict[int, List[int]] = {}
    for idx, cat in cat_map.items():
        category_groups.setdefault(cat, []).append(idx)

    for cat, members in category_groups.items():
        # Connect POIs belonging to the same category with normalized similarity
        sim = 1.0 / math.sqrt(len(members)) if len(members) > 1 else 1.0
        for i in members:
            for j in members:
                adj[i, j] = sim

    return torch.from_numpy(adj)


def build_combined_adjacency(
    spatial: torch.Tensor,
    temporal: torch.Tensor,
    semantic: torch.Tensor,
    weights: Tuple[float, float, float] = (0.4, 0.4, 0.2),
    add_self_loops: bool = True
) -> torch.Tensor:
    """
    Fuses spatial, temporal, and semantic adjacency matrices:
        A_comb = w_s * A_spatial + w_t * A_temporal + w_c * A_semantic

    Args:
        spatial: (N, N) spatial adjacency
        temporal: (N, N) temporal transition adjacency
        semantic: (N, N) semantic category adjacency
        weights: (w_spatial, w_temporal, w_semantic)
        add_self_loops: Whether to add identity matrix

    Returns:
        combined_adj: (N, N) fused adjacency matrix
    """
    w_s, w_t, w_c = weights
    combined = (w_s * spatial) + (w_t * temporal) + (w_c * semantic)

    if add_self_loops:
        combined = combined + torch.eye(combined.size(0))

    # Min-max scale or degree normalize
    max_val = combined.max()
    if max_val > 0:
        combined = combined / max_val

    # Ensure strictly symmetric for stable eigendecomposition
    combined = 0.5 * (combined + combined.t())
    return combined


def generate_node_features(
    pois_df: pd.DataFrame,
    checkins_df: pd.DataFrame,
    num_pois: int,
    num_categories: int
) -> torch.Tensor:
    """
    Generates rich node feature matrix for all POIs:
    - Normalized latitude & longitude (2 dims)
    - Category one-hot representation (num_categories dims)
    - Normalized visit frequency / popularity (1 dim)

    Returns:
        node_features: (num_pois, 3 + num_categories) FloatTensor
    """
    # Count visit frequencies
    freq_map = checkins_df["poi_id_idx"].value_counts().to_dict()

    feature_dim = 2 + num_categories + 1
    features = np.zeros((num_pois, feature_dim), dtype=np.float32)

    # Compute coordinate min/max for min-max scaling to [-1, 1]
    lat_min, lat_max = pois_df["lat"].min(), pois_df["lat"].max()
    lon_min, lon_max = pois_df["lon"].min(), pois_df["lon"].max()
    lat_span = (lat_max - lat_min) if (lat_max != lat_min) else 1.0
    lon_span = (lon_max - lon_min) if (lon_max != lon_min) else 1.0

    for _, row in pois_df.iterrows():
        idx = int(row["poi_id_idx"])
        lat = float(row["lat"])
        lon = float(row["lon"])
        cat = int(row["category_idx"])

        # 1. Normalized lat, lon in [-1, 1]
        norm_lat = 2.0 * ((lat - lat_min) / lat_span) - 1.0
        norm_lon = 2.0 * ((lon - lon_min) / lon_span) - 1.0
        features[idx, 0] = norm_lat
        features[idx, 1] = norm_lon

        # 2. Category one-hot
        if 0 < cat < num_categories:
            features[idx, 2 + cat] = 1.0

        # 3. Log visit frequency normalized
        count = freq_map.get(idx, 1)
        features[idx, -1] = math.log1p(count)

    return torch.from_numpy(features)
