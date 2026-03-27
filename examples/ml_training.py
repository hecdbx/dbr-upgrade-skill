# Databricks notebook source
# ML Training Pipeline — Legacy DBR 12.2 ML Runtime
# Trains models using deprecated libraries and patterns

import os
import numpy as np
import pandas as pd
from distutils.version import LooseVersion

# ---------------------------------------------------------------------------
# MLflow with legacy API
# ---------------------------------------------------------------------------

import mlflow
from mlflow.tracking import MlflowClient

client = MlflowClient()

# Legacy model registry: stage-based transitions
client.transition_model_version_stage(
    name="revenue_predictor",
    version="3",
    stage="Production",
    archive_existing_versions=True,
)

client.transition_model_version_stage(
    name="churn_classifier",
    version="7",
    stage="Staging",
)

# Legacy model logging
with mlflow.start_run():
    mlflow.log_param("n_estimators", 100)
    mlflow.log_param("max_depth", 5)

    # Train model (simplified)
    from sklearn.ensemble import RandomForestClassifier
    model = RandomForestClassifier(n_estimators=100, max_depth=5)

    # Log with deprecated pattern
    mlflow.pyfunc.log_model(
        artifact_path="model",
        python_model=None,  # simplified
    )

# ---------------------------------------------------------------------------
# Deprecated ML libraries
# ---------------------------------------------------------------------------

# Petastorm for distributed data loading (deprecated in 15.4 ML)
from petastorm.spark import SparkDatasetConverter
from petastorm import make_batch_reader

converter = SparkDatasetConverter(
    cache_dir_url="/mnt/ml/petastorm_cache/"
)

# spark-tensorflow-distributor (deprecated in 15.4 ML)
from spark_tensorflow_distributor import MirroredStrategyRunner

def train_tf_model():
    import tensorflow as tf
    strategy = tf.distribute.MirroredStrategy()
    with strategy.scope():
        model = tf.keras.Sequential([
            tf.keras.layers.Dense(128, activation='relu'),
            tf.keras.layers.Dense(1, activation='sigmoid')
        ])
    return model

runner = MirroredStrategyRunner(num_slots=4)
runner.run(train_tf_model)

# ---------------------------------------------------------------------------
# Pandas operations with deprecated patterns
# ---------------------------------------------------------------------------

# Read training data from mount
train_pdf = pd.read_parquet("/dbfs/mnt/ml/training_data/features.parquet")
test_pdf = pd.read_parquet("/dbfs/mnt/ml/training_data/test.parquet")

# Deprecated .append()
combined = train_pdf.append(test_pdf, ignore_index=True)
combined = combined.append(
    pd.DataFrame({"feature_1": [0], "feature_2": [0], "label": [0]})
)

# inplace operations (CoW issue in pandas 2.x)
combined.drop("unnecessary_col", axis=1, inplace=True)
combined.fillna(0, inplace=True)
combined.rename(columns={"feature_1": "f1", "feature_2": "f2"}, inplace=True)

# numpy deprecated type aliases
feature_types = {
    "f1": np.float,
    "f2": np.int,
    "label": np.bool,
    "category": np.str,
    "complex_feature": np.complex,
    "object_col": np.object,
}

# Type checking with deprecated aliases
assert combined["f1"].dtype == np.float
assert combined["label"].dtype in [np.bool, np.int]

# ---------------------------------------------------------------------------
# RDD-based feature engineering
# ---------------------------------------------------------------------------

features_rdd = spark.createDataFrame(combined).rdd
normalized_rdd = features_rdd.map(
    lambda row: (row["f1"] / 100.0, row["f2"] / 50.0, row["label"])
)
normalized_df = normalized_rdd.toDF(["f1_norm", "f2_norm", "label"])

# Cache for iterative ML
normalized_df.cache()
normalized_df.count()

# ---------------------------------------------------------------------------
# Save model artifacts to mount
# ---------------------------------------------------------------------------

import pickle

model_path = "/dbfs/mnt/ml/models/revenue_predictor_v3.pkl"
with open(model_path, "wb") as f:
    pickle.dump(model, f)

# Environment-based model selection
model_version = os.environ.get("MODEL_VERSION", "latest")
serving_endpoint = os.environ["SERVING_ENDPOINT"]

# imp module usage
import imp
custom_transforms = imp.load_source("transforms", "/dbfs/mnt/ml/transforms.py")

# distutils for version comparison
if LooseVersion(mlflow.__version__) >= LooseVersion("2.0"):
    print("Using MLflow 2.x API")
else:
    print("Using MLflow 1.x API")
