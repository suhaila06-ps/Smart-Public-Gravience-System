"""
Reproducible Stratified CV Audit & MultinomialNB Tuning Experiment
Uses ONLY the saved 12,160 training rows from run_20261129_222702.
Keeps the 3,041 held-out test set untouched until final selection.
"""

import json
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics import classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from ml_engine.classifier import (
    GrievanceClassifier,
    STOP_WORDS_PRESERVED,
    clean_text,
    load_csv_strict,
)

DATASET_PATH = os.path.join("datasets", "5f99b09a-64b5-45f0-ab18-4cf0a0cabf6d.csv")
LATEST_DIR = os.path.join("ml_models", "latest")
OUTPUT_DIR = "evaluation_outputs"


def eval_cv(pipe_factory, X_list, y_arr, cv, labels):
    """Runs stratified CV fitting TF-IDF strictly inside each training fold."""
    oof_pred = np.empty(len(y_arr), dtype=object)
    fold_f1s = []
    fold_accs = []

    for tr_idx, va_idx in cv.split(X_list, y_arr):
        X_tr = [X_list[i] for i in tr_idx]
        y_tr = y_arr[tr_idx]
        X_va = [X_list[i] for i in va_idx]
        y_va = y_arr[va_idx]

        pipe = pipe_factory()
        pipe.fit(X_tr, y_tr)
        preds = pipe.predict(X_va)
        oof_pred[va_idx] = preds

        acc = float(np.mean(y_va == preds))
        _, _, f1_m, _ = precision_recall_fscore_support(
            y_va, preds, labels=labels, average="macro", zero_division=0
        )
        fold_accs.append(acc * 100.0)
        fold_f1s.append(float(f1_m) * 100.0)

    return {
        "mean_val_macro_f1": round(float(np.mean(fold_f1s)), 2),
        "std_val_macro_f1": round(float(np.std(fold_f1s)), 2),
        "mean_val_accuracy": round(float(np.mean(fold_accs)), 2),
        "oof_pred": oof_pred,
    }


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    active_classes = joblib.load(os.path.join(LATEST_DIR, "classes.joblib"))
    active_metrics = joblib.load(os.path.join(LATEST_DIR, "metrics.joblib"))
    split_records = joblib.load(os.path.join(LATEST_DIR, "split_records.joblib"))

    raw_df, encoding_used = load_csv_strict(DATASET_PATH)
    clf = GrievanceClassifier(models_dir="ml_models")
    cleaned_df, conflicting_df, clean_report = clf.prepare_real_dataset(
        raw_df, text_col="description", label_col="category_title"
    )
    if active_metrics.get("rare_categories_excluded"):
        cleaned_df = cleaned_df[
            ~cleaned_df["category_title"].isin(active_metrics["rare_categories_excluded"].keys())
        ].copy()

    cleaned_df["_desc_cleaned"] = cleaned_df["description"].fillna("").astype(str).apply(clean_text)
    cleaned_df["_td_cleaned"] = (
        cleaned_df["title"].fillna("").astype(str) + " " + cleaned_df["description"].fillna("").astype(str)
    ).apply(clean_text)

    by_id = cleaned_df.set_index("_source_record_id")
    train_ids = [str(x) for x in split_records["train_record_ids"]]
    test_ids = [str(x) for x in split_records["test_record_ids"]]
    train_df = by_id.loc[train_ids]
    test_df = by_id.loc[test_ids]

    # Audit duplicates & label leakage
    train_dups = int(train_df["_norm_desc"].duplicated().sum())
    cross_dups = int(len(set(train_df["_norm_desc"]) & set(test_df["_norm_desc"])))

    y_train = train_df["category_title"].to_numpy()
    X_desc = train_df["_desc_cleaned"].tolist()
    X_td = train_df["_td_cleaned"].tolist()

    min_class_count = int(pd.Series(y_train).value_counts().min())
    n_splits = min(5, min_class_count)
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    print(f"Using {n_splits}-fold StratifiedKFold on {len(y_train)} training rows (min class count={min_class_count})")
    print(f"Data audit: train_dups={train_dups}, cross_split_dups={cross_dups}, conflicting_removed={clean_report['removed_conflicting_duplicate_rows']}")

    custom_stop_words = list(ENGLISH_STOP_WORDS - STOP_WORDS_PRESERVED)

    # 1. Baseline CV (current active model architecture: FeatureUnion + ComplementNB on title+desc)
    def make_active_baseline():
        return Pipeline([
            ("features", FeatureUnion(
                transformer_list=[
                    ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30000)),
                    ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000)),
                ],
                transformer_weights={"word": 1.0, "char": 0.6},
            )),
            ("nb", ComplementNB(alpha=0.01, norm=True)),
        ])

    base_cv = eval_cv(make_active_baseline, X_td, y_train, cv, active_classes)
    print(f"Active Baseline CV: Macro F1={base_cv['mean_val_macro_f1']}% | Acc={base_cv['mean_val_accuracy']}%")

    # Weakest categories from OOF validation predictions
    oof = base_cv["oof_pred"]
    rep = classification_report(y_train, oof, labels=active_classes, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_train, oof, labels=active_classes)

    cat_rows = []
    for idx, cat in enumerate(active_classes):
        st = rep[cat]
        row_cm = cm[idx].copy()
        row_cm[idx] = 0
        top_conf_idx = np.argsort(row_cm)[::-1][:2]
        confused_with = [
            {"category": active_classes[j], "count": int(row_cm[j])}
            for j in top_conf_idx if row_cm[j] > 0
        ]
        cat_rows.append({
            "category": cat,
            "support": int(st["support"]),
            "precision": round(float(st["precision"]) * 100.0, 2),
            "recall": round(float(st["recall"]) * 100.0, 2),
            "f1": round(float(st["f1-score"]) * 100.0, 2),
            "confused_with": confused_with,
        })
    weakest = sorted(cat_rows, key=lambda x: (x["f1"], x["support"]))

    # 2. Controlled TF-IDF + MultinomialNB experiments on identical CV folds
    experiments = []

    def run_exp(name, X_in, factory):
        res = eval_cv(factory, X_in, y_train, cv, active_classes)
        rec = {
            "name": name,
            "mean_val_macro_f1": res["mean_val_macro_f1"],
            "std_val_macro_f1": res["std_val_macro_f1"],
            "mean_val_accuracy": res["mean_val_accuracy"],
        }
        experiments.append(rec)
        print(f"  {name}: Val Macro F1={rec['mean_val_macro_f1']}% (±{rec['std_val_macro_f1']}) | Val Acc={rec['mean_val_accuracy']}%")

    print("\n--- Running Controlled CV Comparisons (TF-IDF + MultinomialNB) ---")
    # A. Description-only vs Title+Description
    run_exp("1a. Desc only | Word (1,2) min_df=2 sublinear=True | MNB(alpha=0.25, fit_prior=True)", X_desc, lambda: Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=30000, min_df=2, sublinear_tf=True, stop_words=custom_stop_words)),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))
    run_exp("1b. Title+Desc | Word (1,2) min_df=2 sublinear=True | MNB(alpha=0.25, fit_prior=True)", X_td, lambda: Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=30000, min_df=2, sublinear_tf=True, stop_words=custom_stop_words)),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))

    # B. N-gram comparison: unigrams vs bigrams vs word+char
    run_exp("2a. Title+Desc | Word (1,1) | MNB(alpha=0.25, fit_prior=True)", X_td, lambda: Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 1), max_features=30000, min_df=2, sublinear_tf=True, stop_words=custom_stop_words)),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))
    run_exp("2b. Title+Desc | Word (1,2)+Char_wb(3,5) | MNB(alpha=0.25, fit_prior=True)", X_td, lambda: Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30000, sublinear_tf=True, stop_words=custom_stop_words)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000, sublinear_tf=True)),
        ], transformer_weights={"word": 1.0, "char": 0.6})),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))

    # C. Tune TF-IDF min_df & sublinear_tf
    run_exp("3a. Title+Desc | Word (1,2)+Char_wb(3,5) min_df=1 sublinear=True | MNB(alpha=0.25, fit_prior=True)", X_td, lambda: Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=40000, sublinear_tf=True, stop_words=custom_stop_words)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000, sublinear_tf=True)),
        ], transformer_weights={"word": 1.0, "char": 0.6})),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))
    run_exp("3b. Title+Desc | Word (1,2)+Char_wb(3,5) min_df=2 sublinear=False | MNB(alpha=0.25, fit_prior=True)", X_td, lambda: Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30000, sublinear_tf=False, stop_words=custom_stop_words)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000, sublinear_tf=False)),
        ], transformer_weights={"word": 1.0, "char": 0.6})),
        ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
    ]))

    # D. Tune MultinomialNB alpha and fit_prior
    for alpha in [1.0, 0.5, 0.1, 0.05, 0.01]:
        for fp in [True, False]:
            run_exp(
                f"4. Title+Desc | Word(1,2)+Char_wb(3,5) min_df=1 sublinear=True | MNB(alpha={alpha}, fit_prior={fp})",
                X_td,
                lambda a=alpha, f=fp: Pipeline([
                    ("features", FeatureUnion([
                        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=40000, sublinear_tf=True, stop_words=custom_stop_words)),
                        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000, sublinear_tf=True)),
                    ], transformer_weights={"word": 1.0, "char": 0.6})),
                    ("nb", MultinomialNB(alpha=a, fit_prior=f)),
                ]),
            )

    best_exp = max(experiments, key=lambda x: x["mean_val_macro_f1"])
    report_out = {
        "n_splits": n_splits,
        "train_rows": int(len(y_train)),
        "test_rows": int(len(test_df)),
        "data_audit": {
            "train_normalized_duplicates": train_dups,
            "cross_split_normalized_duplicates": cross_dups,
            "conflicting_duplicate_rows_removed": clean_report["removed_conflicting_duplicate_rows"],
            "agreeing_duplicate_rows_removed": clean_report["removed_agreeing_duplicate_rows"],
            "answer_revealing_fields_excluded": ["category_id", "sub_category_id", "sub_category_title", "civic_agency_id", "civic_agency_title"],
        },
        "active_baseline_cv": {
            "mean_val_macro_f1": base_cv["mean_val_macro_f1"],
            "std_val_macro_f1": base_cv["std_val_macro_f1"],
            "mean_val_accuracy": base_cv["mean_val_accuracy"],
        },
        "weakest_categories_baseline_cv": weakest[:10],
        "experiments": experiments,
        "best_experiment": best_exp,
    }

    out_path = os.path.join(OUTPUT_DIR, "cv_tuning_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report_out, f, indent=2)

    print(f"\nBEST CV CONFIG: {best_exp['name']}")
    print(f"Saved CV report to: {os.path.abspath(out_path)}")


if __name__ == "__main__":
    main()
