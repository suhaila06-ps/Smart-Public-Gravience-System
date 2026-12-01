"""
Reproducible evaluation script for the active TF-IDF + Multinomial Naive Bayes
grievance classification model.

Usage:
    python evaluate_model.py
"""

import os
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    confusion_matrix,
    precision_recall_fscore_support,
)

from ml_engine.classifier import clean_text

DATASET_PATH = "datasets/grievance_training_v2.csv"
TEXT_COL = "complaint_text"
LABEL_COL = "category"
MODELS_DIR = "ml_models/latest"
OUTPUT_DIR = "evaluation_outputs"


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 1. Load saved active model artifacts
    vec_path = os.path.join(MODELS_DIR, "vectorizer.joblib")
    model_path = os.path.join(MODELS_DIR, "model.joblib")
    metrics_path = os.path.join(MODELS_DIR, "metrics.joblib")

    vectorizer = joblib.load(vec_path)
    clf = joblib.load(model_path)
    saved_metrics = joblib.load(metrics_path)

    print("=== 1. DATASET & MODEL OVERVIEW ===")
    print(f"Active Model Version : {saved_metrics.get('version')}")
    print(f"Dataset Path         : {DATASET_PATH}")
    print(f"Text Column          : {TEXT_COL}")
    print(f"Label Column         : {LABEL_COL}")

    raw_df = pd.read_csv(DATASET_PATH)
    print(f"Raw CSV Rows         : {len(raw_df)}")

    df = raw_df.dropna(subset=[TEXT_COL, LABEL_COL]).copy()
    df[TEXT_COL] = df[TEXT_COL].astype(str)
    df[LABEL_COL] = df[LABEL_COL].astype(str)

    class_counts = df[LABEL_COL].value_counts()
    valid_classes = class_counts[class_counts >= 2].index.tolist()
    df = df[df[LABEL_COL].isin(valid_classes)].copy()

    df["cleaned_text"] = df[TEXT_COL].apply(clean_text)
    df = df[df["cleaned_text"].str.strip() != ""].copy()

    print(f"Usable Rows          : {len(df)}")
    print(f"Categories ({df[LABEL_COL].nunique()}):")
    for cat, cnt in df[LABEL_COL].value_counts().sort_index().items():
        print(f"  - {cat}: {cnt}")

    # 2. Reproduce exact 80/20 stratified train/test split
    X = df["cleaned_text"]
    y = df[LABEL_COL]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # Transform using the saved TF-IDF vectorizer (never refitting on test)
    X_train_vec = vectorizer.transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    print("\n=== 2. FEATURE MATRIX & INTEGRITY CHECKS ===")
    print(f"X_train_vec shape    : {X_train_vec.shape} (rows x TF-IDF features)")
    print(f"X_test_vec shape     : {X_test_vec.shape} (rows x TF-IDF features)")
    print(f"Vocabulary size      : {len(vectorizer.vocabulary_)}")

    # Check train/test index overlap
    idx_overlap = set(X_train.index).intersection(set(X_test.index))
    print(f"Split index overlap  : {len(idx_overlap)} rows (test rows held out: {len(idx_overlap) == 0})")

    # Check duplicate cleaned texts across split
    train_texts_set = set(X_train.tolist())
    test_texts_set = set(X_test.tolist())
    cross_split_dupes = train_texts_set.intersection(test_texts_set)
    print(f"Duplicate texts across train/test : {len(cross_split_dupes)}")

    # Check conflicting labels (same cleaned_text with >1 distinct category)
    label_per_text = df.groupby("cleaned_text")[LABEL_COL].nunique()
    conflicting = label_per_text[label_per_text > 1]
    print(f"Conflicting labels (same text, >1 category): {len(conflicting)}")

    # Check category name leakage in input text
    cat_leak_count = 0
    for _, row in df.iterrows():
        if row[LABEL_COL].lower() in row["cleaned_text"]:
            cat_leak_count += 1
    print(f"Exact category name found inside text     : {cat_leak_count} rows")

    # 3. Predict on both splits from the fitted pipeline
    y_train_pred = clf.predict(X_train_vec)
    y_test_pred = clf.predict(X_test_vec)
    y_test_probs = clf.predict_proba(X_test_vec)

    train_total = len(y_train)
    train_correct = int(np.sum(y_train.to_numpy() == y_train_pred))
    train_incorrect = int(np.sum(y_train.to_numpy() != y_train_pred))
    train_acc = (train_correct / train_total) * 100.0
    train_err = (train_incorrect / train_total) * 100.0

    test_total = len(y_test)
    test_correct = int(np.sum(y_test.to_numpy() == y_test_pred))
    test_incorrect = int(np.sum(y_test.to_numpy() != y_test_pred))
    test_acc = (test_correct / test_total) * 100.0
    test_err = (test_incorrect / test_total) * 100.0

    print("\n=== 3. SPLIT METRICS (FROM ACTUAL PREDICTIONS) ===")
    print(f"TRAINING : total={train_total}, correct={train_correct}, incorrect={train_incorrect}, "
          f"check={train_correct + train_incorrect == train_total}, "
          f"accuracy={train_acc:.4f}%, error_rate={train_err:.4f}%")
    print(f"TEST     : total={test_total}, correct={test_correct}, incorrect={test_incorrect}, "
          f"check={test_correct + test_incorrect == test_total}, "
          f"accuracy={test_acc:.4f}%, error_rate={test_err:.4f}%")

    # Verify exact match with saved metrics.joblib
    labels = sorted(list(set(y_test) | set(y_pred if False else y_test_pred)))
    cm = confusion_matrix(y_test, y_test_pred, labels=labels)
    diag_sum = int(np.trace(cm))
    print(f"\nConfusion matrix diagonal sum : {diag_sum} (equals test_correct={test_correct}: {diag_sum == test_correct})")
    print(f"Matches saved confusion_matrix: {cm.tolist() == saved_metrics.get('confusion_matrix')}")

    # 4. Export predictions.csv
    rows_out = []
    for idx, pred in zip(X_train.index, y_train_pred):
        actual = df.loc[idx, LABEL_COL]
        rows_out.append({
            "sample_id": int(idx) + 1,
            "split": "train",
            "grievance_text": df.loc[idx, TEXT_COL],
            "actual_category": actual,
            "predicted_category": pred,
            "correct_incorrect": "Correct" if actual == pred else "Incorrect",
        })
    for idx, pred in zip(X_test.index, y_test_pred):
        actual = df.loc[idx, LABEL_COL]
        rows_out.append({
            "sample_id": int(idx) + 1,
            "split": "test",
            "grievance_text": df.loc[idx, TEXT_COL],
            "actual_category": actual,
            "predicted_category": pred,
            "correct_incorrect": "Correct" if actual == pred else "Incorrect",
        })
    pred_df = pd.DataFrame(rows_out).sort_values(["split", "sample_id"])
    pred_path = os.path.join(OUTPUT_DIR, "predictions.csv")
    pred_df.to_csv(pred_path, index=False)

    # 5. Export labeled 12x12 test confusion matrix
    cm_df = pd.DataFrame(cm, index=labels, columns=labels)
    cm_df.index.name = "actual \\ predicted"
    cm_path = os.path.join(OUTPUT_DIR, "confusion_matrix_12x12.csv")
    cm_df.to_csv(cm_path)

    # 6. Export per-category precision, recall, F1, support
    prec, rec, f1, sup = precision_recall_fscore_support(
        y_test, y_test_pred, labels=labels, zero_division=0
    )
    per_cat_df = pd.DataFrame({
        "category": labels,
        "precision": np.round(prec, 4),
        "recall": np.round(rec, 4),
        "f1_score": np.round(f1, 4),
        "sample_count": sup.astype(int),
    })
    per_cat_path = os.path.join(OUTPUT_DIR, "per_category_metrics.csv")
    per_cat_df.to_csv(per_cat_path, index=False)

    # 7. Export misclassified test examples separately
    mis_rows = []
    for pos, (idx, pred) in enumerate(zip(X_test.index, y_test_pred)):
        actual = df.loc[idx, LABEL_COL]
        if actual != pred:
            conf = float(np.max(y_test_probs[pos]))
            mis_rows.append({
                "sample_id": int(idx) + 1,
                "grievance_text": df.loc[idx, TEXT_COL],
                "actual_category": actual,
                "predicted_category": pred,
                "predicted_confidence": round(conf, 4),
            })
    mis_df = pd.DataFrame(mis_rows)
    mis_path = os.path.join(OUTPUT_DIR, "misclassified_test_examples.csv")
    mis_df.to_csv(mis_path, index=False)

    # 8. Export sample from every category for manual label review
    sample_rows = []
    for cat in labels:
        cat_subset = df[df[LABEL_COL] == cat].head(2)
        for idx, row in cat_subset.iterrows():
            sample_rows.append({
                "sample_id": int(idx) + 1,
                "category": cat,
                "grievance_text": row[TEXT_COL],
            })
    sample_df = pd.DataFrame(sample_rows)
    sample_path = os.path.join(OUTPUT_DIR, "category_review_samples.csv")
    sample_df.to_csv(sample_path, index=False)

    print("\n=== 4. EXPORTED FILES ===")
    for p in [pred_path, cm_path, per_cat_path, mis_path, sample_path]:
        print(f"  - {p}")


if __name__ == "__main__":
    main()
