"""
Controlled Experiment: Active MultinomialNB Pipeline vs. ComplementNB (Word + Char TF-IDF)
Keeps ml_models/latest active and leaves the dashboard and database untouched.
"""

import json
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import precision_recall_fscore_support, classification_report
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline

from ml_engine.classifier import GrievanceClassifier, load_csv_strict

DATASET_PATH = os.path.join("datasets", "5f99b09a-64b5-45f0-ab18-4cf0a0cabf6d.csv")
LATEST_DIR = os.path.join("ml_models", "latest")
OUTPUT_DIR = "evaluation_outputs"


def compute_split_metrics(y_true, y_pred, labels):
    total = int(len(y_true))
    correct = int(np.sum(np.asarray(y_true) == np.asarray(y_pred)))
    incorrect = total - correct
    acc_pct = 100.0 * correct / total
    err_pct = 100.0 * incorrect / total
    _, _, macro_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average="macro", zero_division=0
    )
    return {
        "total": total,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy_pct": round(acc_pct, 2),
        "error_rate_pct": round(err_pct, 2),
        "macro_f1_pct": round(float(macro_f1) * 100.0, 2),
    }


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 1. Load active 35-category model, metrics, and saved train/test split IDs
    active_pipeline = joblib.load(os.path.join(LATEST_DIR, "pipeline.joblib"))
    active_classes = joblib.load(os.path.join(LATEST_DIR, "classes.joblib"))
    active_metrics = joblib.load(os.path.join(LATEST_DIR, "metrics.joblib"))
    split_records = joblib.load(os.path.join(LATEST_DIR, "split_records.joblib"))

    run_id = active_metrics["run_id"]
    print(f"Loaded active model: {run_id} ({len(active_classes)} classes)")

    raw_df, encoding_used = load_csv_strict(DATASET_PATH)
    clf = GrievanceClassifier(models_dir="ml_models")
    cleaned_df, _, _ = clf.prepare_real_dataset(
        raw_df, text_col="description", label_col="category_title"
    )
    if active_metrics.get("rare_categories_excluded"):
        cleaned_df = cleaned_df[
            ~cleaned_df["category_title"].isin(active_metrics["rare_categories_excluded"].keys())
        ].copy()

    # Reconstruct exact saved train/test split using saved source record IDs
    by_id = cleaned_df.set_index("_source_record_id")
    train_ids = [str(x) for x in split_records["train_record_ids"]]
    test_ids = [str(x) for x in split_records["test_record_ids"]]

    train_df = by_id.loc[train_ids]
    test_df = by_id.loc[test_ids]

    # Verify zero duplicate normalized complaints across train and test
    cross_overlap = len(set(train_df["_norm_desc"]) & set(test_df["_norm_desc"]))
    assert cross_overlap == 0, f"Found {cross_overlap} cross-split duplicates!"
    print(f"Verified saved split: Train={len(train_df)}, Test={len(test_df)}, Cross-split duplicates={cross_overlap}")

    X_train = train_df["_cleaned_text"].tolist()
    y_train = train_df["category_title"].tolist()
    X_test = test_df["_cleaned_text"].tolist()
    y_test = test_df["category_title"].tolist()

    # Verify active model metrics from its predictions on identical records
    base_train_pred = active_pipeline.predict(X_train)
    base_test_pred = active_pipeline.predict(X_test)

    base_train_m = compute_split_metrics(y_train, base_train_pred, active_classes)
    base_test_m = compute_split_metrics(y_test, base_test_pred, active_classes)

    assert base_train_m["correct"] == active_metrics["train_correct"]
    assert base_test_m["correct"] == active_metrics["test_correct"]
    print(f"Verified baseline predictions match saved metrics: Train={base_train_m['accuracy_pct']}%, Test={base_test_m['accuracy_pct']}%")

    # 2. Build and fit ComplementNB candidate ONLY on training data
    features = FeatureUnion(
        transformer_list=[
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=30000,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=2,
                    max_features=50000,
                ),
            ),
        ],
        transformer_weights={"word": 1.0, "char": 0.6},
    )
    cand_pipeline = Pipeline([
        ("features", features),
        ("cnb", ComplementNB(alpha=0.01, norm=True)),
    ])
    cand_pipeline.fit(X_train, y_train)

    cand_train_pred = cand_pipeline.predict(X_train)
    cand_test_pred = cand_pipeline.predict(X_test)

    cand_train_m = compute_split_metrics(y_train, cand_train_pred, active_classes)
    cand_test_m = compute_split_metrics(y_test, cand_test_pred, active_classes)

    # 3. Export row-level predictions and independently recount
    rows = []
    for split_name, rec_ids, y_true, b_pred, c_pred in [
        ("Training", train_ids, y_train, base_train_pred, cand_train_pred),
        ("Test", test_ids, y_test, base_test_pred, cand_test_pred),
    ]:
        for rid, yt, bp, cp in zip(rec_ids, y_true, b_pred, c_pred):
            rows.append({
                "source_record_id": rid,
                "split": split_name,
                "recorded_category": yt,
                "baseline_predicted": bp,
                "baseline_correct": "Correct" if yt == bp else "Incorrect",
                "candidate_predicted": cp,
                "candidate_correct": "Correct" if yt == cp else "Incorrect",
            })

    pred_csv = os.path.join(OUTPUT_DIR, "controlled_experiment_predictions.csv")
    pd.DataFrame(rows).to_csv(pred_csv, index=False)

    recount = pd.read_csv(pred_csv)
    for split_name, bm, cm in [("Training", base_train_m, cand_train_m), ("Test", base_test_m, cand_test_m)]:
        sub = recount[recount["split"] == split_name]
        assert len(sub) == bm["total"] == cm["total"]
        assert int((sub["baseline_correct"] == "Correct").sum()) == bm["correct"]
        assert int((sub["candidate_correct"] == "Correct").sum()) == cm["correct"]
    print("Independent CSV recount verified for both models and both splits.")

    # 4. Per-category & head-to-head comparison on Test split
    base_rep = classification_report(y_test, base_test_pred, labels=active_classes, output_dict=True, zero_division=0)
    cand_rep = classification_report(y_test, cand_test_pred, labels=active_classes, output_dict=True, zero_division=0)

    cat_diffs = []
    for cat in active_classes:
        b_f1 = base_rep[cat]["f1-score"] * 100.0
        c_f1 = cand_rep[cat]["f1-score"] * 100.0
        b_rec = base_rep[cat]["recall"] * 100.0
        c_rec = cand_rep[cat]["recall"] * 100.0
        supp = int(base_rep[cat]["support"])
        cat_diffs.append({
            "category": cat,
            "support": supp,
            "baseline_f1_pct": round(b_f1, 2),
            "candidate_f1_pct": round(c_f1, 2),
            "f1_delta_pct": round(c_f1 - b_f1, 2),
            "baseline_recall_pct": round(b_rec, 2),
            "candidate_recall_pct": round(c_rec, 2),
        })

    improved = sorted([d for d in cat_diffs if d["f1_delta_pct"] > 0], key=lambda x: x["f1_delta_pct"], reverse=True)
    worsened = sorted([d for d in cat_diffs if d["f1_delta_pct"] < 0], key=lambda x: x["f1_delta_pct"])
    unchanged = [d for d in cat_diffs if d["f1_delta_pct"] == 0]

    y_test_arr = np.asarray(y_test)
    b_ok = (y_test_arr == np.asarray(base_test_pred))
    c_ok = (y_test_arr == np.asarray(cand_test_pred))

    summary = {
        "active_model_run_id": run_id,
        "encoding_used": encoding_used,
        "cross_split_duplicates": cross_overlap,
        "baseline": {"train": base_train_m, "test": base_test_m},
        "candidate": {"train": cand_train_m, "test": cand_test_m},
        "additional_test_correct": int(cand_test_m["correct"] - base_test_m["correct"]),
        "both_correct": int(np.sum(b_ok & c_ok)),
        "only_candidate_correct": int(np.sum(~b_ok & c_ok)),
        "only_baseline_correct": int(np.sum(b_ok & ~c_ok)),
        "both_incorrect": int(np.sum(~b_ok & ~c_ok)),
        "improved_categories": improved,
        "worsened_categories": worsened,
        "unchanged_categories_count": len(unchanged),
        "predictions_csv": os.path.abspath(pred_csv),
    }

    summary_path = os.path.join(OUTPUT_DIR, "controlled_experiment_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== SIDE-BY-SIDE RESULTS ===")
    print(f"Active Baseline ({run_id}):")
    print(f"  Train: {base_train_m}")
    print(f"  Test : {base_test_m}")
    print("Candidate (Word+Char TF-IDF + ComplementNB):")
    print(f"  Train: {cand_train_m}")
    print(f"  Test : {cand_test_m}")
    print(f"\nNet additional test complaints correct: {summary['additional_test_correct']:+d}")
    print(f"Head-to-head: Both right={summary['both_correct']}, Only Candidate={summary['only_candidate_correct']}, Only Baseline={summary['only_baseline_correct']}, Both wrong={summary['both_incorrect']}")
    print(f"Improved categories ({len(improved)}): {[(d['category'], d['f1_delta_pct']) for d in improved]}")
    print(f"Worsened categories ({len(worsened)}): {[(d['category'], d['f1_delta_pct']) for d in worsened]}")
    print(f"Saved Predictions CSV: {os.path.abspath(pred_csv)}")
    print(f"Saved Summary JSON   : {os.path.abspath(summary_path)}")


if __name__ == "__main__":
    main()
