"""
Controlled Experiment: Description-Only Active Model vs. (title + " " + description) Candidate
Also evaluates the candidate when complaints are submitted without a title (title="").
Keeps ml_models/latest active and leaves dashboard metrics untouched.
"""

import json
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics import precision_recall_fscore_support
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

from ml_engine.classifier import (
    GrievanceClassifier,
    STOP_WORDS_PRESERVED,
    clean_text,
    load_csv_strict,
)

DATASET_PATH = os.path.join("datasets", "5f99b09a-64b5-45f0-ab18-4cf0a0cabf6d.csv")
LATEST_DIR = os.path.join("ml_models", "latest")
OUTPUT_DIR = "evaluation_outputs"


def calc_metrics(y_true, y_pred, labels):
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

    active_pipeline = joblib.load(os.path.join(LATEST_DIR, "pipeline.joblib"))
    active_classes = joblib.load(os.path.join(LATEST_DIR, "classes.joblib"))
    active_metrics = joblib.load(os.path.join(LATEST_DIR, "metrics.joblib"))
    split_records = joblib.load(os.path.join(LATEST_DIR, "split_records.joblib"))
    run_id = active_metrics["run_id"]

    raw_df, encoding_used = load_csv_strict(DATASET_PATH)
    clf = GrievanceClassifier(models_dir="ml_models")
    cleaned_df, _, _ = clf.prepare_real_dataset(
        raw_df, text_col="description", label_col="category_title"
    )
    if active_metrics.get("rare_categories_excluded"):
        cleaned_df = cleaned_df[
            ~cleaned_df["category_title"].isin(active_metrics["rare_categories_excluded"].keys())
        ].copy()

    cleaned_df["_title_desc_cleaned"] = (
        cleaned_df["title"].fillna("").astype(str) + " " + cleaned_df["description"].fillna("").astype(str)
    ).apply(clean_text)

    by_id = cleaned_df.set_index("_source_record_id")
    train_ids = [str(x) for x in split_records["train_record_ids"]]
    test_ids = [str(x) for x in split_records["test_record_ids"]]

    train_df = by_id.loc[train_ids]
    test_df = by_id.loc[test_ids]

    y_train = train_df["category_title"].tolist()
    y_test = test_df["category_title"].tolist()

    # 1. Description-only baseline predictions
    X_train_desc = train_df["_cleaned_text"].tolist()
    X_test_desc = test_df["_cleaned_text"].tolist()
    base_train_pred = active_pipeline.predict(X_train_desc)
    base_test_pred = active_pipeline.predict(X_test_desc)

    # 2. Train candidate on title + " " + description (same TfidfVectorizer + MultinomialNB config)
    X_train_td = train_df["_title_desc_cleaned"].tolist()
    X_test_td = test_df["_title_desc_cleaned"].tolist()

    custom_stop_words = list(ENGLISH_STOP_WORDS - STOP_WORDS_PRESERVED)
    td_pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                ngram_range=(1, 2),
                max_features=20000,
                min_df=2,
                max_df=0.85,
                sublinear_tf=True,
                stop_words=custom_stop_words,
            ),
        ),
        ("nb", MultinomialNB(alpha=0.25)),
    ])
    td_pipeline.fit(X_train_td, y_train)

    td_train_pred = td_pipeline.predict(X_train_td)
    td_test_pred = td_pipeline.predict(X_test_td)

    # 3. Evaluate title+description candidate when submitted WITHOUT a title (title="")
    td_notitle_test_pred = td_pipeline.predict(X_test_desc)

    # 4. Export row-level predictions CSV and calculate metrics FROM saved predictions
    rows = []
    for rid, yt, bp, tp in zip(train_ids, y_train, base_train_pred, td_train_pred):
        rows.append({
            "source_record_id": rid,
            "split": "Training",
            "recorded_category": yt,
            "desc_only_predicted": bp,
            "desc_only_correct": "Correct" if yt == bp else "Incorrect",
            "title_desc_predicted": tp,
            "title_desc_correct": "Correct" if yt == tp else "Incorrect",
            "title_desc_no_title_predicted": "",
            "title_desc_no_title_correct": "",
        })
    for rid, yt, bp, tp, ntp in zip(test_ids, y_test, base_test_pred, td_test_pred, td_notitle_test_pred):
        rows.append({
            "source_record_id": rid,
            "split": "Test",
            "recorded_category": yt,
            "desc_only_predicted": bp,
            "desc_only_correct": "Correct" if yt == bp else "Incorrect",
            "title_desc_predicted": tp,
            "title_desc_correct": "Correct" if yt == tp else "Incorrect",
            "title_desc_no_title_predicted": ntp,
            "title_desc_no_title_correct": "Correct" if yt == ntp else "Incorrect",
        })

    pred_csv = os.path.join(OUTPUT_DIR, "title_desc_experiment_predictions.csv")
    pd.DataFrame(rows).to_csv(pred_csv, index=False)

    # Read back saved predictions CSV and compute all metrics from it
    saved = pd.read_csv(pred_csv)
    tr = saved[saved["split"] == "Training"]
    te = saved[saved["split"] == "Test"]

    desc_train_m = calc_metrics(tr["recorded_category"], tr["desc_only_predicted"], active_classes)
    desc_test_m = calc_metrics(te["recorded_category"], te["desc_only_predicted"], active_classes)
    td_train_m = calc_metrics(tr["recorded_category"], tr["title_desc_predicted"], active_classes)
    td_test_m = calc_metrics(te["recorded_category"], te["title_desc_predicted"], active_classes)
    td_notitle_test_m = calc_metrics(te["recorded_category"], te["title_desc_no_title_predicted"], active_classes)

    summary = {
        "active_model_run_id": run_id,
        "encoding_used": encoding_used,
        "description_only": {"train": desc_train_m, "test": desc_test_m},
        "title_plus_description": {"train": td_train_m, "test": td_test_m},
        "title_plus_description_without_title": {"test": td_notitle_test_m},
        "additional_test_correct_with_title": int(td_test_m["correct"] - desc_test_m["correct"]),
        "test_diff_without_title_vs_desc_only": int(td_notitle_test_m["correct"] - desc_test_m["correct"]),
        "predictions_csv": os.path.abspath(pred_csv),
    }

    summary_path = os.path.join(OUTPUT_DIR, "title_desc_experiment_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("Active Model:", run_id)
    print("Description-Only Train:", desc_train_m)
    print("Description-Only Test :", desc_test_m)
    print("Title+Desc Train      :", td_train_m)
    print("Title+Desc Test       :", td_test_m)
    print("Title+Desc (No Title) Test:", td_notitle_test_m)
    print(f"Saved CSV: {os.path.abspath(pred_csv)}")


if __name__ == "__main__":
    main()
