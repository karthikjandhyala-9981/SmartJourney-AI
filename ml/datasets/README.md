# SmartJourney AI - ST-GSN Datasets

This directory houses the benchmark check-in datasets used to train and evaluate the **ST-GSN (Spatio-Temporal Graph Spectral Network)** next-POI recommendation model.

---

## 1. Supported Benchmark Datasets

### A. Foursquare NYC Dataset
- **Description**: Longitudinal check-in records collected from Foursquare in the New York City metropolitan area from April 2012 to February 2013.
- **Reference**: Dingqi Yang et al., *"Spatio-Temporal Information Modeling for Next POI Recommendation"*, IEEE Transactions on Big Data.
- **Source**: [Dingqi Yang's Public Research Datasets](https://sites.google.com/site/yangdingqi/home/foursquare-dataset)
- **Target File**: `ml/datasets/foursquare_nyc.csv`

### B. Foursquare Tokyo (TKY) Dataset
- **Description**: Check-in records collected in Tokyo containing high-density urban mobility trajectories.
- **Source**: [Dingqi Yang's Public Research Datasets](https://sites.google.com/site/yangdingqi/home/foursquare-dataset)
- **Target File**: `ml/datasets/foursquare_tky.csv`

### C. Gowalla Dataset
- **Description**: Worldwide check-in data from the location-based social network Gowalla between February 2009 and October 2010.
- **Reference**: Eunjoon Cho et al., *"Friendship and Mobility: User Movement in Location-Based Social Networks"*, ACM SIGKDD.
- **Source**: [Stanford Network Analysis Project (SNAP)](https://snap.stanford.edu/data/loc-gowalla.html)
- **Target File**: `ml/datasets/gowalla.csv`

---

## 2. Expected Directory Structure

```text
ml/
├── datasets/
│   ├── README.md                 # This file
│   ├── foursquare_nyc.csv        # Foursquare NYC check-ins
│   ├── foursquare_tky.csv        # Foursquare Tokyo check-ins
│   └── gowalla.csv               # Gowalla check-ins
├── checkpoints/
│   └── best_model.pt             # Trained ST-GSN model weights
├── models/
│   ├── stgsn.py                  # Core PyTorch ST-GSN model
│   └── loss.py                   # Multi-task loss
├── preprocessing/
│   ├── data_loader.py            # Dataset split & sequence builders
│   └── graph_builder.py          # Spatial, temporal & semantic graphs
├── training/
│   └── train.py                  # Training pipeline & early stopping
├── evaluation/
│   ├── metrics.py                # HR@K, NDCG@K
│   └── evaluate.py               # Evaluation CLI
└── inference/
    └── predict.py                # STGSNPredictor inference engine
```

---

## 3. Data Schema and Format

Check-in files can be provided in comma-separated (`.csv`) or tab-separated (`.tsv`) format with the following standard columns:

| Column | Type | Description | Example |
| :--- | :--- | :--- | :--- |
| `user_id` | String / Int | Unique identifier of the user | `U_1042` |
| `poi_id` | String / Int | Unique identifier of the venue / POI | `POI_4a3b` |
| `category` | String | POI semantic category name | `Coffee Shop` |
| `lat` | Float | Venue latitude | `40.7580` |
| `lon` | Float | Venue longitude | `-73.9855` |
| `timestamp` | Float / String | Unix epoch timestamp (seconds) or ISO 8601 string | `1357024800` |

### Sample CSV Lines:
```csv
user_id,poi_id,category,lat,lon,timestamp
U_101,POI_54,Italian Restaurant,40.7505,-73.9934,1357038000
U_101,POI_88,Coffee Shop,40.7521,-73.9812,1357041600
U_101,POI_12,Art Museum,40.7794,-73.9632,1357048800
```

---

## 4. Zero-Dependency Synthetic Data Generation

When running the pipeline for the first time without raw files downloaded, `ml/preprocessing/data_loader.py` **automatically synthesizes** a realistic spatial-temporal check-in dataset matching the NYC metropolitan distribution. This ensures that training, validation, testing, and inference can be executed and verified out-of-the-box.

---

## 5. Usage Commands

### Train ST-GSN
```bash
python ml/training/train.py --dataset foursquare_nyc --epochs 30 --batch_size 64 --lr 0.001
```

### Evaluate Checkpoint
```bash
python ml/evaluation/evaluate.py --checkpoint_path ml/checkpoints/best_model.pt --dataset foursquare_nyc
```

### Python Inference Example
```python
from ml.inference.predict import STGSNPredictor

predictor = STGSNPredictor("ml/checkpoints/best_model.pt")
recommendations = predictor.predict_next_pois([
    {"poi_id": "POI_10", "category": "Metro Station", "timestamp": 1672531200},
    {"poi_id": "POI_25", "category": "Coffee Shop", "timestamp": 1672534800}
], top_k=5)

for rec in recommendations:
    print(f"Rank {rec['rank']}: POI {rec['poi_id']} (Score: {rec['score']})")
```
