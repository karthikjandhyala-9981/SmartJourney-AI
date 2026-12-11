"""
Dataset Preparation and Data Loaders for Next-POI Recommendation.
Supports:
- Foursquare NYC Dataset
- Foursquare Tokyo (TKY) Dataset
- Gowalla Dataset
- Synthetic checkin generator for instant zero-dependency testing

Features:
- Chronological splitting: 80% train, 10% val, 10% test
- Trajectory sequence extraction with sliding windows
- Calculation of dynamic dwell times and travel times
- PyTorch Dataset and DataLoader with dynamic padding
"""

import os
import math
import random
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Union, Any

import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset, DataLoader


class TrajectoryDataset(Dataset):
    """
    PyTorch Dataset yielding individual trajectory sequences for ST-GSN.
    """
    def __init__(self, sequences: List[Dict[str, Any]]):
        self.sequences = sequences

    def __len__(self) -> int:
        return len(self.sequences)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        seq = self.sequences[idx]
        return {
            "poi_ids": torch.tensor(seq["poi_ids"], dtype=torch.long),
            "categories": torch.tensor(seq["categories"], dtype=torch.long),
            "timestamps": torch.tensor(seq["timestamps"], dtype=torch.float32),
            "dwell_times": torch.tensor(seq["dwell_times"], dtype=torch.float32),
            "travel_times": torch.tensor(seq["travel_times"], dtype=torch.float32),
            "target_poi": torch.tensor(seq["target_poi"], dtype=torch.long),
            "target_dwell": torch.tensor(seq["target_dwell"], dtype=torch.float32),
            "target_travel": torch.tensor(seq["target_travel"], dtype=torch.float32),
        }


def pad_collate_fn(batch: List[Dict[str, torch.Tensor]]) -> Dict[str, torch.Tensor]:
    """
    Collate function to dynamically pad variable-length trajectory sequences.
    """
    batch_size = len(batch)
    max_len = max(item["poi_ids"].size(0) for item in batch)

    padded_poi_ids = torch.zeros(batch_size, max_len, dtype=torch.long)
    padded_categories = torch.zeros(batch_size, max_len, dtype=torch.long)
    padded_timestamps = torch.zeros(batch_size, max_len, dtype=torch.float32)
    padded_dwell_times = torch.zeros(batch_size, max_len, dtype=torch.float32)
    padded_travel_times = torch.zeros(batch_size, max_len, dtype=torch.float32)

    target_pois = torch.zeros(batch_size, dtype=torch.long)
    target_dwells = torch.zeros(batch_size, dtype=torch.float32)
    target_travels = torch.zeros(batch_size, dtype=torch.float32)

    for i, item in enumerate(batch):
        seq_len = item["poi_ids"].size(0)
        padded_poi_ids[i, :seq_len] = item["poi_ids"]
        padded_categories[i, :seq_len] = item["categories"]
        padded_timestamps[i, :seq_len] = item["timestamps"]
        padded_dwell_times[i, :seq_len] = item["dwell_times"]
        padded_travel_times[i, :seq_len] = item["travel_times"]

        target_pois[i] = item["target_poi"]
        target_dwells[i] = item["target_dwell"]
        target_travels[i] = item["target_travel"]

    return {
        "poi_ids": padded_poi_ids,
        "categories": padded_categories,
        "timestamps": padded_timestamps,
        "dwell_times": padded_dwell_times,
        "travel_times": padded_travel_times,
        "target_poi": target_pois,
        "target_dwell": target_dwells,
        "target_travel": target_travels,
    }


class BasePOIDataset:
    """
    Base class for POI check-in dataset loading, filtering, feature calculation,
    and chronological sequence extraction.
    """
    def __init__(
        self,
        data_path: Optional[str] = None,
        min_user_checkins: int = 5,
        min_poi_checkins: int = 5,
        max_seq_len: int = 20,
        min_seq_len: int = 3,
        train_ratio: float = 0.8,
        val_ratio: float = 0.1,
        test_ratio: float = 0.1,
        seed: int = 42
    ):
        self.data_path = data_path
        self.min_user_checkins = min_user_checkins
        self.min_poi_checkins = min_poi_checkins
        self.max_seq_len = max_seq_len
        self.min_seq_len = min_seq_len
        self.train_ratio = train_ratio
        self.val_ratio = val_ratio
        self.test_ratio = test_ratio
        self.seed = seed

        self.df: pd.DataFrame = pd.DataFrame()
        self.user_mapping: Dict[Any, int] = {}
        self.poi_mapping: Dict[Any, int] = {}
        self.category_mapping: Dict[Any, int] = {}
        self.pois_df: pd.DataFrame = pd.DataFrame()

        self.train_sequences: List[Dict[str, Any]] = []
        self.val_sequences: List[Dict[str, Any]] = []
        self.test_sequences: List[Dict[str, Any]] = []

    def _generate_synthetic_data(self, num_users: int = 200, num_pois: int = 300, num_checkins: int = 6000) -> pd.DataFrame:
        """Generates realistic synthetic checkin data when dataset files are absent."""
        np.random.seed(self.seed)
        random.seed(self.seed)

        user_ids = [f"U_{i}" for i in range(1, num_users + 1)]
        poi_ids = [f"POI_{i}" for i in range(1, num_pois + 1)]
        categories = [f"Category_{i % 15}" for i in range(num_pois)]

        # NYC approximate center coordinates
        base_lat, base_lon = 40.7580, -73.9855
        poi_lats = base_lat + np.random.normal(0, 0.05, num_pois)
        poi_lons = base_lon + np.random.normal(0, 0.05, num_pois)
        poi_meta = {
            poi_ids[i]: (categories[i], poi_lats[i], poi_lons[i])
            for i in range(num_pois)
        }

        records = []
        base_timestamp = 1357000000  # Jan 2013

        for u in user_ids:
            num_user_visits = random.randint(20, 50)
            cur_time = base_timestamp + random.randint(0, 86400 * 30)
            user_fav_pois = random.sample(poi_ids, k=min(15, num_pois))

            for _ in range(num_user_visits):
                poi = random.choice(user_fav_pois)
                cat, lat, lon = poi_meta[poi]
                records.append({
                    "user_id": u,
                    "poi_id": poi,
                    "category": cat,
                    "lat": lat,
                    "lon": lon,
                    "timestamp": cur_time
                })
                # Increment time (dwell time + travel time: 30 mins to 4 hours)
                cur_time += random.randint(1800, 14400)

        df = pd.DataFrame(records)
        return df

    def _filter_and_remap(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filters sparse users and POIs, and remaps identifiers to 1-indexed integers (0 for padding)."""
        # Iterative filtering
        filtered = df.copy()
        for _ in range(3):
            user_counts = filtered["user_id"].value_counts()
            filtered = filtered[filtered["user_id"].isin(user_counts[user_counts >= self.min_user_checkins].index)]
            poi_counts = filtered["poi_id"].value_counts()
            filtered = filtered[filtered["poi_id"].isin(poi_counts[poi_counts >= self.min_poi_checkins].index)]

        # Remap POIs (1 to N, 0 is padding)
        unique_pois = sorted(filtered["poi_id"].unique())
        self.poi_mapping = {poi: idx + 1 for idx, poi in enumerate(unique_pois)}
        filtered["poi_id_idx"] = filtered["poi_id"].map(self.poi_mapping)

        # Remap Categories (1 to C, 0 is padding)
        unique_cats = sorted(filtered["category"].astype(str).unique())
        self.category_mapping = {cat: idx + 1 for idx, cat in enumerate(unique_cats)}
        filtered["category_idx"] = filtered["category"].astype(str).map(self.category_mapping)

        # Remap Users
        unique_users = sorted(filtered["user_id"].unique())
        self.user_mapping = {u: idx + 1 for idx, u in enumerate(unique_users)}
        filtered["user_id_idx"] = filtered["user_id"].map(self.user_mapping)

        # Construct POI metadata dataframe
        poi_meta = filtered.groupby("poi_id_idx").agg({
            "lat": "mean",
            "lon": "mean",
            "category_idx": "first"
        }).reset_index()
        self.pois_df = poi_meta

        return filtered

    def _compute_dwell_and_travel_times(self, user_df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculates dwell times and travel times between consecutive check-ins.
        Dwell time: duration at current POI (normalized in hours, clipped).
        Travel time: transit time to next POI (normalized in hours, clipped).
        """
        user_df = user_df.sort_values("timestamp").copy()
        timestamps = user_df["timestamp"].values

        # Time differences in seconds
        time_diffs = np.diff(timestamps, prepend=timestamps[0])
        # Convert to hours and clip to reasonable bounds (0.1h to 24.0h)
        time_diffs_hours = np.clip(time_diffs / 3600.0, 0.0, 24.0)

        # Dwell time estimate (time spent until transition)
        dwell_times = np.roll(time_diffs_hours, -1)
        dwell_times[-1] = 1.0  # Default 1 hour for last checkin
        dwell_times = np.clip(dwell_times, 0.1, 12.0)

        user_df["travel_time"] = time_diffs_hours
        user_df["dwell_time"] = dwell_times
        return user_df

    def _build_sequences(self, df: pd.DataFrame):
        """
        Extracts sliding window trajectory sequences and splits them chronologically
        per user into Train (80%), Val (10%), and Test (10%).
        """
        train_seqs, val_seqs, test_seqs = [], [], []

        for user_idx, user_group in df.groupby("user_id_idx"):
            user_group = self._compute_dwell_and_travel_times(user_group)
            pois = user_group["poi_id_idx"].values
            cats = user_group["category_idx"].values
            ts = user_group["timestamp"].values
            dwells = user_group["dwell_time"].values
            travels = user_group["travel_time"].values

            n = len(pois)
            if n < self.min_seq_len:
                continue

            user_trajectories = []
            # Sliding window of max length
            for i in range(1, n):
                start_idx = max(0, i - self.max_seq_len)
                seq_pois = pois[start_idx:i]
                seq_cats = cats[start_idx:i]
                seq_ts = ts[start_idx:i]
                seq_dwells = dwells[start_idx:i]
                seq_travels = travels[start_idx:i]

                target_poi = pois[i]
                target_dwell = dwells[i]
                target_travel = travels[i]

                user_trajectories.append({
                    "poi_ids": seq_pois,
                    "categories": seq_cats,
                    "timestamps": seq_ts,
                    "dwell_times": seq_dwells,
                    "travel_times": seq_travels,
                    "target_poi": target_poi,
                    "target_dwell": target_dwell,
                    "target_travel": target_travel
                })

            # Chronological split per user
            num_trajs = len(user_trajectories)
            train_end = int(num_trajs * self.train_ratio)
            val_end = int(num_trajs * (self.train_ratio + self.val_ratio))

            train_seqs.extend(user_trajectories[:train_end])
            val_seqs.extend(user_trajectories[train_end:val_end])
            test_seqs.extend(user_trajectories[val_end:])

        self.train_sequences = train_seqs
        self.val_sequences = val_seqs
        self.test_sequences = test_seqs

    @property
    def num_pois(self) -> int:
        return len(self.poi_mapping) + 1  # +1 for 0-padding

    @property
    def num_categories(self) -> int:
        return len(self.category_mapping) + 1  # +1 for 0-padding


class FoursquareNYCDataset(BasePOIDataset):
    """
    Foursquare NYC check-in dataset loader.
    Expected columns: user_id, poi_id, category, lat, lon, timestamp.
    """
    def __init__(self, data_path: Optional[str] = None, **kwargs):
        super().__init__(data_path=data_path, **kwargs)
        if data_path and os.path.exists(data_path):
            self.load_data(data_path)
        else:
            print(f"[FoursquareNYCDataset] '{data_path}' not found. Generating synthetic dataset.")
            self.df = self._generate_synthetic_data()
            self.df = self._filter_and_remap(self.df)
            self._build_sequences(self.df)

    def load_data(self, path: str):
        # Handle TSV or CSV
        sep = "\t" if path.endswith(".tsv") or path.endswith(".txt") else ","
        df = pd.read_csv(path, sep=sep)
        # Normalize column names
        cols = {c.lower(): c for c in df.columns}
        rename_dict = {}
        for target, aliases in [
            ("user_id", ["user_id", "userid", "user"]),
            ("poi_id", ["poi_id", "venueid", "venue_id", "poi"]),
            ("category", ["category", "venue_category_name", "category_name", "cat"]),
            ("lat", ["lat", "latitude"]),
            ("lon", ["lon", "longitude", "lng"]),
            ("timestamp", ["timestamp", "time", "utc_time"])
        ]:
            for a in aliases:
                if a in cols:
                    rename_dict[cols[a]] = target
                    break

        df = df.rename(columns=rename_dict)
        # Ensure timestamp is numeric (convert datetime string to unix epoch if needed)
        if not np.issubdtype(df["timestamp"].dtype, np.number):
            df["timestamp"] = pd.to_datetime(df["timestamp"]).astype(int) / 10**9

        self.df = self._filter_and_remap(df)
        self._build_sequences(self.df)


class FoursquareTKYDataset(BasePOIDataset):
    """
    Foursquare Tokyo (TKY) check-in dataset loader.
    """
    def __init__(self, data_path: Optional[str] = None, **kwargs):
        super().__init__(data_path=data_path, **kwargs)
        if data_path and os.path.exists(data_path):
            self.load_data(data_path)
        else:
            print(f"[FoursquareTKYDataset] '{data_path}' not found. Generating synthetic dataset.")
            self.df = self._generate_synthetic_data()
            self.df = self._filter_and_remap(self.df)
            self._build_sequences(self.df)

    def load_data(self, path: str):
        sep = "\t" if path.endswith(".tsv") or path.endswith(".txt") else ","
        df = pd.read_csv(path, sep=sep)
        self.df = self._filter_and_remap(df)
        self._build_sequences(self.df)


class GowallaDataset(BasePOIDataset):
    """
    Gowalla check-in dataset loader.
    """
    def __init__(self, data_path: Optional[str] = None, **kwargs):
        super().__init__(data_path=data_path, **kwargs)
        if data_path and os.path.exists(data_path):
            self.load_data(data_path)
        else:
            print(f"[GowallaDataset] '{data_path}' not found. Generating synthetic dataset.")
            self.df = self._generate_synthetic_data()
            self.df = self._filter_and_remap(self.df)
            self._build_sequences(self.df)

    def load_data(self, path: str):
        # Gowalla standard tab-separated format: [user, checkin-time, lat, lon, location-id]
        df = pd.read_csv(
            path,
            sep="\t",
            header=None,
            names=["user_id", "timestamp", "lat", "lon", "poi_id"]
        )
        # Assign dummy category if absent
        df["category"] = "General"
        if not np.issubdtype(df["timestamp"].dtype, np.number):
            df["timestamp"] = pd.to_datetime(df["timestamp"]).astype(int) / 10**9

        self.df = self._filter_and_remap(df)
        self._build_sequences(self.df)


def create_dataloaders(
    dataset_name: str = "foursquare_nyc",
    data_dir: str = "ml/datasets",
    batch_size: int = 64,
    max_seq_len: int = 20,
    seed: int = 42,
    num_workers: int = 0
) -> Tuple[DataLoader, DataLoader, DataLoader, BasePOIDataset]:
    """
    Factory function to prepare datasets and return DataLoader instances.
    """
    dataset_name_lower = dataset_name.lower()
    path_map = {
        "foursquare_nyc": os.path.join(data_dir, "foursquare_nyc.csv"),
        "foursquare_tky": os.path.join(data_dir, "foursquare_tky.csv"),
        "gowalla": os.path.join(data_dir, "gowalla.csv")
    }
    data_path = path_map.get(dataset_name_lower, os.path.join(data_dir, f"{dataset_name}.csv"))

    if "nyc" in dataset_name_lower:
        dataset = FoursquareNYCDataset(data_path=data_path, max_seq_len=max_seq_len, seed=seed)
    elif "tky" in dataset_name_lower or "tokyo" in dataset_name_lower:
        dataset = FoursquareTKYDataset(data_path=data_path, max_seq_len=max_seq_len, seed=seed)
    elif "gowalla" in dataset_name_lower:
        dataset = GowallaDataset(data_path=data_path, max_seq_len=max_seq_len, seed=seed)
    else:
        dataset = FoursquareNYCDataset(data_path=None, max_seq_len=max_seq_len, seed=seed)

    train_ds = TrajectoryDataset(dataset.train_sequences)
    val_ds = TrajectoryDataset(dataset.val_sequences)
    test_ds = TrajectoryDataset(dataset.test_sequences)

    train_loader = DataLoader(
        train_ds, batch_size=batch_size, shuffle=True, collate_fn=pad_collate_fn, num_workers=num_workers
    )
    val_loader = DataLoader(
        val_ds, batch_size=batch_size, shuffle=False, collate_fn=pad_collate_fn, num_workers=num_workers
    )
    test_loader = DataLoader(
        test_ds, batch_size=batch_size, shuffle=False, collate_fn=pad_collate_fn, num_workers=num_workers
    )

    return train_loader, val_loader, test_loader, dataset
