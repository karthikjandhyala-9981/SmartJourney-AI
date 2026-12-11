"""
Spatio-Temporal Graph Spectral Network (ST-GSN) for Next-POI Recommendation.
Faithfully implements the IEEE research paper approach:
- Time2Vec for temporal representations
- Multimodal POI Embedding (POI ID + Category + Temporal dynamics)
- SpectralConv: Normalized Laplacian, Eigendecomposition, Adaptive Spectral Filtering, GFT / IGFT
- Temporal Multi-Head Attention with temporal-aware bias and residual connections
- Multi-Task learning: Next POI classification, Spectral consistency, Context dynamics regression
"""

import math
from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict, Any, Union

import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass
class STGSNConfig:
    """Configuration dataclass for ST-GSN model."""
    num_pois: int
    num_categories: int
    embedding_dim: int = 64
    num_spectral_layers: int = 2
    num_attention_heads: int = 4
    dropout: float = 0.1
    spectral_loss_weight: float = 0.1  # beta
    context_loss_weight: float = 0.05  # gamma
    time_dim: int = 16
    max_seq_len: int = 50
    category_dim: int = 32
    feedforward_dim: int = 128
    num_eigenvectors: Optional[int] = None  # None uses full or top-K eigenvectors
    epsilon: float = 1e-8


class Time2Vec(nn.Module):
    """
    Time2Vec temporal encoding module.
    Transforms a continuous scalar time value into a vector:
        t2v(tau)[0] = omega_0 * tau + phi_0             (linear component)
        t2v(tau)[i] = sin(omega_i * tau + phi_i) (1 <= i < k, periodic components)
    """
    def __init__(self, in_features: int = 1, out_features: int = 16):
        super().__init__()
        self.out_features = out_features
        # Linear component parameters
        self.w0 = nn.Parameter(torch.randn(in_features, 1))
        self.b0 = nn.Parameter(torch.zeros(1))
        # Periodic components parameters
        self.w = nn.Parameter(torch.randn(in_features, out_features - 1))
        self.b = nn.Parameter(torch.zeros(out_features - 1))

        # Xavier initialization
        nn.init.xavier_uniform_(self.w0)
        nn.init.xavier_uniform_(self.w)

    def forward(self, tau: torch.Tensor) -> torch.Tensor:
        """
        Args:
            tau: Tensor of shape (..., in_features) or (...)
        Returns:
            Tensor of shape (..., out_features)
        """
        if tau.dim() == 0 or tau.shape[-1] != self.w0.shape[0]:
            tau = tau.unsqueeze(-1)
        # Linear progression
        v0 = torch.matmul(tau, self.w0) + self.b0
        # Periodic cyclical patterns
        v = torch.sin(torch.matmul(tau, self.w) + self.b)
        return torch.cat([v0, v], dim=-1)


class POIEmbedding(nn.Module):
    """
    POI Embedding module:
    Combines POI ID embedding, POI Category embedding, and Temporal embeddings
    (timestamp, dwell time, travel time) into a unified representation.
    """
    def __init__(self, config: STGSNConfig):
        super().__init__()
        self.config = config
        self.poi_embed = nn.Embedding(
            config.num_pois, config.embedding_dim, padding_idx=0
        )
        self.category_embed = nn.Embedding(
            config.num_categories, config.category_dim, padding_idx=0
        )
        
        # Temporal encoders
        self.time2vec = Time2Vec(in_features=1, out_features=config.time_dim)
        self.dwell2vec = Time2Vec(in_features=1, out_features=config.time_dim)
        self.travel2vec = Time2Vec(in_features=1, out_features=config.time_dim)

        total_input_dim = (
            config.embedding_dim
            + config.category_dim
            + config.time_dim * 3
        )

        self.projection = nn.Sequential(
            nn.Linear(total_input_dim, config.embedding_dim),
            nn.LayerNorm(config.embedding_dim),
            nn.Dropout(config.dropout)
        )

    def forward(
        self,
        poi_ids: torch.Tensor,
        categories: torch.Tensor,
        timestamps: torch.Tensor,
        dwell_times: Optional[torch.Tensor] = None,
        travel_times: Optional[torch.Tensor] = None
    ) -> torch.Tensor:
        """
        Args:
            poi_ids: (B, T) LongTensor
            categories: (B, T) LongTensor
            timestamps: (B, T) FloatTensor
            dwell_times: (B, T) FloatTensor (optional)
            travel_times: (B, T) FloatTensor (optional)
        Returns:
            Combined embeddings: (B, T, embedding_dim)
        """
        B, T = poi_ids.shape
        device = poi_ids.device

        poi_emb = self.poi_embed(poi_ids)          # (B, T, embedding_dim)
        cat_emb = self.category_embed(categories)  # (B, T, category_dim)

        # Normalize timestamps locally or use raw seconds / hours
        t_emb = self.time2vec(timestamps.float())  # (B, T, time_dim)

        if dwell_times is None:
            dwell_times = torch.zeros(B, T, device=device)
        d_emb = self.dwell2vec(dwell_times.float())  # (B, T, time_dim)

        if travel_times is None:
            travel_times = torch.zeros(B, T, device=device)
        tr_emb = self.travel2vec(travel_times.float())  # (B, T, time_dim)

        # Fuse all modalities
        fused = torch.cat([poi_emb, cat_emb, t_emb, d_emb, tr_emb], dim=-1)
        out = self.projection(fused)
        return out


class SpectralConv(nn.Module):
    """
    Spectral Graph Convolutional Layer.
    Implements:
    1. Weighted adjacency -> Degree matrix -> Normalized symmetric Laplacian:
       L = I - D^(-1/2) * A * D^(-1/2)
    2. Eigendecomposition of Laplacian: L = U * Lambda * U^T
    3. Learnable adaptive spectral filters in frequency domain: g_theta(Lambda)
    4. Graph Fourier Transform: X_hat = U^T * X
    5. Spectral filtering: X_hat_filt = g_theta(Lambda) * X_hat
    6. Inverse Graph Fourier Transform: X_out = U * X_hat_filt * W
    """
    def __init__(
        self,
        in_features: int,
        out_features: int,
        num_eigenvectors: Optional[int] = None,
        dropout: float = 0.1,
        epsilon: float = 1e-8
    ):
        super().__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.num_eigenvectors = num_eigenvectors
        self.epsilon = epsilon

        # Feature transformation weights
        self.weight = nn.Parameter(torch.Tensor(in_features, out_features))
        self.bias = nn.Parameter(torch.zeros(out_features))

        # Adaptive spectral filter network: maps eigenvalue lambda -> filter response
        # Learns frequency-dependent amplification / attenuation
        self.filter_net = nn.Sequential(
            nn.Linear(1, 16),
            nn.LeakyReLU(0.2),
            nn.Linear(16, in_features),
            nn.Sigmoid()
        )

        self.norm = nn.LayerNorm(out_features)
        self.dropout = nn.Dropout(dropout)

        # Reset parameters
        nn.init.xavier_uniform_(self.weight)

        # Cache for eigendecomposition
        self.cached_u: Optional[torch.Tensor] = None
        self.cached_lambda: Optional[torch.Tensor] = None
        self.cached_adj_hash: Optional[int] = None

    def compute_normalized_laplacian(self, A: torch.Tensor) -> torch.Tensor:
        """
        Computes symmetric normalized Laplacian:
            L = I - D^(-1/2) * A * D^(-1/2)
        With self-loop augmented: A_tilde = A + I
        """
        N = A.size(0)
        device = A.device
        # Add self-loops to ensure numerical stability and non-negative spectrum
        A_tilde = A + torch.eye(N, device=device)
        
        # Degree matrix
        degree = torch.sum(A_tilde, dim=-1)
        d_inv_sqrt = torch.pow(degree.clamp(min=self.epsilon), -0.5)
        d_inv_sqrt[torch.isinf(d_inv_sqrt)] = 0.0
        D_inv_sqrt = torch.diag(d_inv_sqrt)

        # Normalized adjacency and Laplacian
        A_norm = torch.mm(torch.mm(D_inv_sqrt, A_tilde), D_inv_sqrt)
        L = torch.eye(N, device=device) - A_norm
        # Ensure symmetry
        L = 0.5 * (L + L.t())
        return L

    def eigendecomposition(
        self, L: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Computes eigendecomposition of symmetric Laplacian: L = U * Lambda * U^T.
        """
        # torch.linalg.eigh computes eigenvalues in ascending order and eigenvectors
        eigenvalues, eigenvectors = torch.linalg.eigh(L)
        eigenvalues = eigenvalues.clamp(min=0.0)

        if self.num_eigenvectors is not None and self.num_eigenvectors < L.size(0):
            # Select lowest frequency eigenvectors (dominant smooth graph signals)
            eigenvalues = eigenvalues[:self.num_eigenvectors]
            eigenvectors = eigenvectors[:, :self.num_eigenvectors]

        return eigenvalues, eigenvectors

    def forward(
        self,
        X: torch.Tensor,
        adjacency_matrix: Optional[torch.Tensor] = None,
        eigenvectors: Optional[torch.Tensor] = None,
        eigenvalues: Optional[torch.Tensor] = None
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            X: Node features (N, in_features)
            adjacency_matrix: Graph adjacency (N, N)
            eigenvectors: Precomputed U (N, K)
            eigenvalues: Precomputed Lambda (K,)
        Returns:
            X_out: Filtered node representations (N, out_features)
            spectral_energy: Frequency-domain spectral energy
        """
        N = X.size(0)
        device = X.device

        # Obtain or compute eigenvectors U and eigenvalues Lambda
        if eigenvectors is None or eigenvalues is None:
            if adjacency_matrix is None:
                # Fallback to identity graph if no adjacency provided
                adjacency_matrix = torch.eye(N, device=device)
            
            L = self.compute_normalized_laplacian(adjacency_matrix)
            eigenvalues, eigenvectors = self.eigendecomposition(L)

        # Graph Fourier Transform: X_hat = U^T * X
        # U is (N, K), X is (N, in_features) -> X_hat is (K, in_features)
        X_hat = torch.mm(eigenvectors.t(), X)

        # Compute adaptive spectral filter weights: g_theta(Lambda)
        # eigenvalues: (K,) -> (K, 1) -> filter_response: (K, in_features)
        filter_response = self.filter_net(eigenvalues.unsqueeze(-1))
        
        # Spectral filtering in frequency domain
        X_hat_filtered = X_hat * filter_response  # (K, in_features)

        # Inverse Graph Fourier Transform: X_out = U * X_hat_filtered
        # (N, K) x (K, in_features) -> (N, in_features)
        X_spatial = torch.mm(eigenvectors, X_hat_filtered)

        # Linear feature transformation
        X_out = torch.mm(X_spatial, self.weight) + self.bias
        X_out = self.norm(F.relu(X_out))
        X_out = self.dropout(X_out)

        # Spectral energy: sum of squared Fourier amplitudes
        spectral_energy = torch.sum(X_hat_filtered ** 2, dim=-1)

        return X_out, spectral_energy


class TemporalMultiHeadAttention(nn.Module):
    """
    Temporal-Aware Multi-Head Self-Attention.
    Incorporates temporal differences and dynamics into the attention weights:
        AttentionScores_ij = (Q_i * K_j^T) / sqrt(d_k) + TemporalBias(delta_t_ij)
    Includes residual connections, LayerNorm, and Feed-Forward layers.
    """
    def __init__(
        self,
        embedding_dim: int = 64,
        num_heads: int = 4,
        feedforward_dim: int = 128,
        dropout: float = 0.1
    ):
        super().__init__()
        assert embedding_dim % num_heads == 0, "embedding_dim must be divisible by num_heads"
        self.embedding_dim = embedding_dim
        self.num_heads = num_heads
        self.head_dim = embedding_dim // num_heads

        # Projections
        self.q_proj = nn.Linear(embedding_dim, embedding_dim)
        self.k_proj = nn.Linear(embedding_dim, embedding_dim)
        self.v_proj = nn.Linear(embedding_dim, embedding_dim)
        self.out_proj = nn.Linear(embedding_dim, embedding_dim)

        # Temporal bias generator
        self.temporal_bias_net = nn.Sequential(
            nn.Linear(1, self.num_heads),
            nn.LeakyReLU(0.2),
            nn.Linear(self.num_heads, self.num_heads)
        )

        # Norms & Dropout
        self.norm1 = nn.LayerNorm(embedding_dim)
        self.norm2 = nn.LayerNorm(embedding_dim)
        self.dropout = nn.Dropout(dropout)

        # Feed-forward network
        self.ffn = nn.Sequential(
            nn.Linear(embedding_dim, feedforward_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(feedforward_dim, embedding_dim),
            nn.Dropout(dropout)
        )

    def forward(
        self,
        X: torch.Tensor,
        timestamps: Optional[torch.Tensor] = None,
        mask: Optional[torch.Tensor] = None
    ) -> torch.Tensor:
        """
        Args:
            X: Input trajectory representations (B, T, embedding_dim)
            timestamps: Timestamps (B, T)
            mask: Attention mask (B, T) where 1 is valid, 0 is masked
        Returns:
            Transformed trajectory representations (B, T, embedding_dim)
        """
        B, T, D = X.shape
        residual = X

        # Linear projections & split into heads
        # (B, T, D) -> (B, num_heads, T, head_dim)
        Q = self.q_proj(X).view(B, T, self.num_heads, self.head_dim).transpose(1, 2)
        K = self.k_proj(X).view(B, T, self.num_heads, self.head_dim).transpose(1, 2)
        V = self.v_proj(X).view(B, T, self.num_heads, self.head_dim).transpose(1, 2)

        # Scaled dot-product attention
        scores = torch.matmul(Q, K.transpose(-2, -1)) / math.sqrt(self.head_dim)
        # scores: (B, num_heads, T, T)

        # Compute temporal distance bias if timestamps are provided
        if timestamps is not None:
            # delta_t: (B, T, T, 1)
            t_diff = torch.abs(timestamps.unsqueeze(-1) - timestamps.unsqueeze(-2))
            t_diff_norm = torch.log1p(t_diff.float()).unsqueeze(-1)
            # Map through temporal bias net: (B, T, T, num_heads) -> (B, num_heads, T, T)
            t_bias = self.temporal_bias_net(t_diff_norm).permute(0, 3, 1, 2)
            scores = scores + t_bias

        # Apply causal mask (cannot attend to future checkins in trajectory)
        causal_mask = torch.triu(
            torch.ones(T, T, device=X.device, dtype=torch.bool), diagonal=1
        )
        scores = scores.masked_fill(causal_mask.unsqueeze(0).unsqueeze(0), float('-inf'))

        # Apply padding mask if provided
        if mask is not None:
            # mask: (B, T) -> (B, 1, 1, T)
            pad_mask = (mask == 0).unsqueeze(1).unsqueeze(2)
            scores = scores.masked_fill(pad_mask, float('-inf'))

        # Softmax & Dropout
        attn_weights = F.softmax(scores, dim=-1)
        # Handle NaN from all-masked rows
        attn_weights = torch.nan_to_num(attn_weights, nan=0.0)
        attn_weights = self.dropout(attn_weights)

        # Context aggregation
        out = torch.matmul(attn_weights, V)  # (B, num_heads, T, head_dim)
        out = out.transpose(1, 2).contiguous().view(B, T, D)
        out = self.out_proj(out)

        # Residual connection + LayerNorm
        X = self.norm1(residual + self.dropout(out))

        # Feed-forward network with residual connection
        ffn_out = self.ffn(X)
        X = self.norm2(X + ffn_out)

        return X


class STGSNModel(nn.Module):
    """
    Main Spatio-Temporal Graph Spectral Network (ST-GSN) Model.
    Integrates:
    - Multimodal POI & Temporal embedding
    - Multiple Spectral Graph Convolutional layers
    - Temporal-aware Multi-Head Self-Attention
    - Three Multi-Task prediction heads:
        1. Next POI classification (poi_logits)
        2. Spectral consistency prediction (spectral_pred)
        3. Context dynamics regression (dwell time + travel time) (context_pred)
    """
    def __init__(self, config: STGSNConfig):
        super().__init__()
        self.config = config

        # 1. POI Embedding Layer
        self.poi_embedding = POIEmbedding(config)

        # 2. SpectralConv layers
        self.spectral_layers = nn.ModuleList([
            SpectralConv(
                in_features=config.embedding_dim,
                out_features=config.embedding_dim,
                num_eigenvectors=config.num_eigenvectors,
                dropout=config.dropout,
                epsilon=config.epsilon
            )
            for _ in range(config.num_spectral_layers)
        ])

        # 3. Temporal Multi-Head Attention
        self.temporal_attention = TemporalMultiHeadAttention(
            embedding_dim=config.embedding_dim,
            num_heads=config.num_attention_heads,
            feedforward_dim=config.feedforward_dim,
            dropout=config.dropout
        )

        # 4. Three Prediction Heads
        # a) Next POI classification head
        self.poi_head = nn.Sequential(
            nn.Linear(config.embedding_dim, config.embedding_dim),
            nn.ReLU(),
            nn.Dropout(config.dropout),
            nn.Linear(config.embedding_dim, config.num_pois)
        )

        # b) Spectral consistency prediction head (reconstructs spectral frequency representation)
        self.spectral_head = nn.Sequential(
            nn.Linear(config.embedding_dim, config.embedding_dim),
            nn.ReLU(),
            nn.Linear(config.embedding_dim, config.embedding_dim)
        )

        # c) Context dynamics prediction head (dwell time + travel time regression)
        self.context_head = nn.Sequential(
            nn.Linear(config.embedding_dim, config.embedding_dim // 2),
            nn.ReLU(),
            nn.Linear(config.embedding_dim // 2, 2)
        )

        # Optional node embedding table for global spectral convolution over POI graph
        self.poi_graph_nodes = nn.Parameter(
            torch.randn(config.num_pois, config.embedding_dim)
        )
        nn.init.xavier_uniform_(self.poi_graph_nodes)

        # Precomputed spectral basis buffers
        self.register_buffer("cached_eigenvalues", None)
        self.register_buffer("cached_eigenvectors", None)

    def precompute_spectral_basis(self, adjacency_matrix: torch.Tensor):
        """
        Precomputes and caches normalized Laplacian eigenvectors and eigenvalues
        for the POI graph to accelerate training and inference.
        """
        L = self.spectral_layers[0].compute_normalized_laplacian(adjacency_matrix)
        evals, evecs = self.spectral_layers[0].eigendecomposition(L)
        self.cached_eigenvalues = evals
        self.cached_eigenvectors = evecs

    def forward(
        self,
        poi_ids: torch.Tensor,
        categories: torch.Tensor,
        timestamps: torch.Tensor,
        dwell_times: Optional[torch.Tensor] = None,
        travel_times: Optional[torch.Tensor] = None,
        adjacency_matrix: Optional[torch.Tensor] = None
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Forward pass for ST-GSN.
        Args:
            poi_ids: LongTensor of shape (B, T)
            categories: LongTensor of shape (B, T)
            timestamps: FloatTensor of shape (B, T)
            dwell_times: FloatTensor of shape (B, T)
            travel_times: FloatTensor of shape (B, T)
            adjacency_matrix: FloatTensor of shape (num_pois, num_pois) (optional)
        Returns:
            poi_logits: (B, num_pois) Logits for next POI
            spectral_pred: (B, embedding_dim) Predicted spectral consistency vector
            context_pred: (B, 2) Predicted [dwell_time, travel_time]
        """
        B, T = poi_ids.shape
        device = poi_ids.device

        # Step 1: Compute multimodal trajectory representations
        seq_emb = self.poi_embedding(
            poi_ids=poi_ids,
            categories=categories,
            timestamps=timestamps,
            dwell_times=dwell_times,
            travel_times=travel_times
        )  # (B, T, embedding_dim)

        # Step 2: Spectral Graph Convolutions
        # Apply spectral conv over global POI graph or batch-level representations
        if adjacency_matrix is not None or self.cached_eigenvectors is not None:
            node_feats = self.poi_graph_nodes
            evecs = self.cached_eigenvectors
            evals = self.cached_eigenvalues

            for spectral_layer in self.spectral_layers:
                node_feats, _ = spectral_layer(
                    X=node_feats,
                    adjacency_matrix=adjacency_matrix,
                    eigenvectors=evecs,
                    eigenvalues=evals
                )

            # Gather spectral node representations for trajectory POIs
            # node_feats: (num_pois, D), poi_ids: (B, T)
            spectral_poi_emb = F.embedding(poi_ids, node_feats)
            # Combine sequence multimodal embedding with spectral graph convolution
            seq_emb = seq_emb + spectral_poi_emb

        # Step 3: Temporal Multi-Head Attention over trajectory sequence
        mask = (poi_ids != 0).long()
        attn_out = self.temporal_attention(
            X=seq_emb,
            timestamps=timestamps,
            mask=mask
        )  # (B, T, embedding_dim)

        # Step 4: Extract sequence representation for the last observed checkin
        # If padded, find the last non-zero token index for each sequence in batch
        seq_lengths = mask.sum(dim=-1).clamp(min=1)  # (B,)
        last_indices = (seq_lengths - 1).long()
        batch_idx = torch.arange(B, device=device)
        last_h = attn_out[batch_idx, last_indices, :]  # (B, embedding_dim)

        # Step 5: Multi-Task Prediction Heads
        # a) Next POI classification logits
        poi_logits = self.poi_head(last_h)  # (B, num_pois)

        # b) Spectral consistency prediction
        spectral_pred = self.spectral_head(last_h)  # (B, embedding_dim)

        # c) Context dynamics prediction (dwell time, travel time)
        context_pred = self.context_head(last_h)  # (B, 2)

        return poi_logits, spectral_pred, context_pred
