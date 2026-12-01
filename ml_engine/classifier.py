import os
import re
import hashlib
import joblib
import numpy as np
import pandas as pd
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.naive_bayes import MultinomialNB, ComplementNB
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    precision_recall_fscore_support,
    classification_report,
    confusion_matrix,
)
from sklearn.metrics.pairwise import cosine_similarity

# Negation words preserved for complaint context
STOP_WORDS_PRESERVED = {
    "not", "no", "nor", "neither", "never", "without", "hardly", "scarcely", "barely"
}

REAL_DATASET_URL = (
    "https://data.opencity.in/dataset/i-change-my-city-data/resource/"
    "a60abf5c-3a15-4967-af32-c3074248580f"
)
REAL_DATASET_LICENSE = "Creative Commons Attribution 4.0 International (CC BY 4.0) - OpenCity / Janaagraha"


def clean_text(text: str) -> str:
    """
    Normalizes complaint text:
    - Lowercase
    - Removes URLs and HTML tags
    - Removes punctuation except alphanumeric characters and whitespace
    - Collapses repeated whitespace
    """
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"https?://\S+|www\.\S+", "", text)
    text = re.sub(r"<.*?>", "", text)
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_for_dedup(text: str) -> str:
    """Normalizes case and whitespace for duplicate detection."""
    if not isinstance(text, str):
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


def compute_file_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_csv_strict(
    filepath: str,
    explicit_encoding: Optional[str] = None,
) -> Tuple[pd.DataFrame, str]:
    """
    Shared strict CSV reader used by upload validation, preview, row counting, and training.
    1. If explicit_encoding is provided, decodes strictly with that encoding.
    2. Otherwise tries strict utf-8-sig (UTF-8 with BOM support) first.
    3. If decoding fails, tests strict cp1252 (Windows-1252) and validates headers & sample rows.
    4. Never silently drops bad bytes or skips malformed rows.
    """
    if explicit_encoding:
        try:
            df = pd.read_csv(filepath, encoding=explicit_encoding)
            if len(df.columns) == 0:
                raise ValueError(f"CSV has no header columns when decoded as {explicit_encoding}.")
            return df, explicit_encoding
        except UnicodeDecodeError as e:
            raise ValueError(
                f"Failed to decode CSV strictly as '{explicit_encoding}': {e}. "
                "Try another encoding such as 'utf-8-sig', 'cp1252', or 'latin-1'."
            ) from e
        except pd.errors.EmptyDataError as e:
            raise ValueError("CSV file is completely empty (no header row found).") from e
        except Exception as e:
            raise ValueError(f"CSV parse error with encoding '{explicit_encoding}': {e}") from e

    # Step 1: Strict UTF-8 with BOM support
    utf8_err = None
    try:
        df = pd.read_csv(filepath, encoding="utf-8-sig")
        if len(df.columns) == 0:
            raise ValueError("CSV has no header columns.")
        return df, "utf-8-sig"
    except UnicodeDecodeError as e:
        utf8_err = e
    except pd.errors.EmptyDataError as e:
        raise ValueError("CSV file is completely empty (no header row found).") from e
    except pd.errors.ParserError as e:
        raise ValueError(f"CSV structure/parse error under UTF-8: {e}") from e

    # Step 2: Strict Windows-1252 fallback with header & sample validation
    try:
        df = pd.read_csv(filepath, encoding="cp1252")
        cols = [str(c).strip() for c in df.columns]
        if len(cols) < 2 or any(not c or "\ufffd" in c for c in cols):
            raise ValueError("Decoded Windows-1252 headers look invalid or incomplete.")
        if len(df) > 0:
            sample_vals = df.head(5).astype(str).values.flatten()
            if any("\ufffd" in v for v in sample_vals):
                raise ValueError("Decoded Windows-1252 sample complaints contain invalid characters.")
        return df, "cp1252"
    except UnicodeDecodeError as cp_err:
        raise ValueError(
            f"Ambiguous or unsupported CSV encoding. UTF-8 failed ({utf8_err}) and Windows-1252 failed ({cp_err}). "
            "Please select an explicit encoding (e.g., 'latin-1') or re-save the CSV as UTF-8."
        ) from cp_err
    except pd.errors.ParserError as e:
        raise ValueError(f"CSV structure/parse error under Windows-1252: {e}") from e


def inspect_csv_dataset(
    filepath: str,
    text_col: str = "description",
    label_col: str = "category_title",
    explicit_encoding: Optional[str] = None,
) -> Dict[str, Any]:
    """Validates, counts, and previews a CSV file using load_csv_strict."""
    filename = os.path.basename(filepath)
    size_kb = round(os.path.getsize(filepath) / 1024, 2)
    checksum = compute_file_sha256(filepath)
    dataset_id = checksum[:12]

    try:
        df, encoding_used = load_csv_strict(filepath, explicit_encoding=explicit_encoding)
        raw_rows = int(len(df))
        if text_col in df.columns and label_col in df.columns:
            t_ok = df[text_col].fillna("").astype(str).str.strip() != ""
            l_ok = df[label_col].fillna("").astype(str).str.strip() != ""
            usable_rows = int((t_ok & l_ok).sum())
        else:
            usable_rows = int(df.dropna(how="all").shape[0])

        preview_cols = list(df.columns)
        if text_col in df.columns and label_col in df.columns:
            key_cols = [c for c in ["created_at", "title", text_col, label_col, "ward_title"] if c in df.columns]
            prev_df = df[key_cols].head(5).fillna("")
        else:
            prev_df = df.head(5).fillna("")

        preview = []
        for rec in prev_df.to_dict(orient="records"):
            preview.append({
                str(k): (str(v)[:140] + "..." if len(str(v)) > 140 else str(v))
                for k, v in rec.items()
            })

        return {
            "filename": filename,
            "dataset_id": dataset_id,
            "checksum": checksum,
            "size_kb": size_kb,
            "encoding": encoding_used,
            "raw_rows": raw_rows,
            "rows": raw_rows,
            "usable_rows": usable_rows,
            "columns": preview_cols,
            "preview": preview,
            "parse_error": None,
        }
    except Exception as e:
        return {
            "filename": filename,
            "dataset_id": dataset_id,
            "checksum": checksum,
            "size_kb": size_kb,
            "encoding": None,
            "raw_rows": None,
            "rows": 0,
            "usable_rows": 0,
            "columns": [],
            "preview": [],
            "parse_error": str(e),
        }


class GrievanceClassifier:
    def __init__(self, models_dir: str = "ml_models"):
        self.models_dir = models_dir
        os.makedirs(models_dir, exist_ok=True)
        self.pipeline: Optional[Pipeline] = None
        self.classes: List[str] = []
        self.category_dept_map: Dict[str, str] = {}
        self.current_version: str = "pending"
        self.metrics: Dict[str, Any] = {}
        self.last_trained_at: Optional[str] = None
        self.load_latest()

    def is_trained(self) -> bool:
        return self.pipeline is not None and len(self.classes) > 0

    def prepare_real_dataset(
        self,
        df: pd.DataFrame,
        text_col: str = "description",
        label_col: str = "category_title",
        id_col: Optional[str] = None,
    ) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
        """
        Cleans and deduplicates real complaint records:
        1. Drops rows with blank text or blank label.
        2. Normalizes case and whitespace to detect duplicate descriptions.
        3. Keeps one copy when labels agree; sets aside ALL copies of conflicting duplicates.
        Returns: (cleaned_df, conflicting_df, cleaning_report)
        """
        raw_count = len(df)
        work = df.copy()

        # Assign or preserve source record IDs
        if id_col and id_col in work.columns:
            work["_source_record_id"] = work[id_col].astype(str)
        elif "id" in work.columns:
            work["_source_record_id"] = work["id"].astype(str)
        elif "complaint_id" in work.columns:
            work["_source_record_id"] = work["complaint_id"].astype(str)
        else:
            work["_source_record_id"] = (work.index + 1).astype(str)

        work[text_col] = work[text_col].fillna("").astype(str)
        work[label_col] = work[label_col].fillna("").astype(str)

        # Step 1: Remove blank descriptions or blank labels
        non_blank_mask = (work[text_col].str.strip() != "") & (work[label_col].str.strip() != "")
        removed_blank = int((~non_blank_mask).sum())
        work = work[non_blank_mask].copy()

        # Clean text and check if anything becomes empty after cleaning
        work["_norm_desc"] = work[text_col].apply(normalize_for_dedup)
        if "title" in work.columns and text_col == "description":
            combined_series = work["title"].fillna("").astype(str) + " " + work[text_col]
            work["_cleaned_text"] = combined_series.apply(clean_text)
        else:
            work["_cleaned_text"] = work[text_col].apply(clean_text)
        valid_cleaned_mask = work["_cleaned_text"].str.strip() != ""
        removed_empty_after_clean = int((~valid_cleaned_mask).sum())
        work = work[valid_cleaned_mask].copy()

        # Step 2: Detect duplicate descriptions
        label_counts_per_desc = work.groupby("_norm_desc")[label_col].nunique()
        conflicting_descs = set(label_counts_per_desc[label_counts_per_desc > 1].index)

        conflicting_df = work[work["_norm_desc"].isin(conflicting_descs)].copy()
        removed_conflicting = len(conflicting_df)

        non_conflicting_df = work[~work["_norm_desc"].isin(conflicting_descs)].copy()
        before_dedup = len(non_conflicting_df)
        cleaned_df = non_conflicting_df.drop_duplicates(subset=["_norm_desc"], keep="first").copy()
        removed_agreeing_duplicates = before_dedup - len(cleaned_df)

        report = {
            "raw_row_count": raw_count,
            "removed_blank_rows": removed_blank,
            "removed_empty_after_cleaning": removed_empty_after_clean,
            "removed_conflicting_duplicate_rows": removed_conflicting,
            "conflicting_unique_descriptions": len(conflicting_descs),
            "removed_agreeing_duplicate_rows": removed_agreeing_duplicates,
            "cleaned_row_count": len(cleaned_df),
            "category_counts_raw": work[label_col].value_counts().to_dict(),
            "category_counts_cleaned": cleaned_df[label_col].value_counts().to_dict(),
        }
        return cleaned_df, conflicting_df, report

    def train(
        self,
        df: pd.DataFrame,
        text_col: str = "description",
        target_col: str = "category_title",
        test_size: float = 0.2,
        version: Optional[str] = None,
        dataset_name: str = "ichangemycity_complaints_2019_2022.csv",
        dataset_checksum: Optional[str] = None,
        source_url: str = REAL_DATASET_URL,
        license_name: str = REAL_DATASET_LICENSE,
        id_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cleans real complaints, splits 80/20 stratified (random_state=42),
        fits a scikit-learn Pipeline(TfidfVectorizer + MultinomialNB) on training rows only,
        evaluates both splits from actual predictions, and persists artifacts.
        """
        if text_col not in df.columns or target_col not in df.columns:
            raise ValueError(
                f"Required columns '{text_col}' and '{target_col}' not found. "
                f"Available columns: {list(df.columns)}"
            )

        cleaned_df, conflicting_df, clean_report = self.prepare_real_dataset(
            df, text_col=text_col, label_col=target_col, id_col=id_col
        )

        # Handle rare categories (< 2 samples) that prevent stratified splitting
        cat_counts = cleaned_df[target_col].value_counts()
        rare_categories = cat_counts[cat_counts < 2].to_dict()
        if rare_categories:
            rare_handling = (
                f"Excluded {len(rare_categories)} rare categories with <2 samples "
                f"({sum(rare_categories.values())} rows) so 80/20 stratified split succeeds."
            )
            cleaned_df = cleaned_df[~cleaned_df[target_col].isin(rare_categories.keys())].copy()
        else:
            rare_handling = "None required; all categories had >= 2 samples."

        if len(cleaned_df) < 10 or cleaned_df[target_col].nunique() < 2:
            raise ValueError(
                f"Insufficient cleaned data for training: {len(cleaned_df)} rows across "
                f"{cleaned_df[target_col].nunique()} categories."
            )

        X = cleaned_df["_cleaned_text"]
        y = cleaned_df[target_col]

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=42, stratify=y
        )

        # Verify zero normalized overlap between train and test splits
        train_norms = set(cleaned_df.loc[X_train.index, "_norm_desc"])
        test_norms = set(cleaned_df.loc[X_test.index, "_norm_desc"])
        cross_split_overlap = len(train_norms & test_norms)

        # Build and compare candidate Naive Bayes configurations on a training-only validation split
        custom_stop_words = list(ENGLISH_STOP_WORDS - STOP_WORDS_PRESERVED)

        def build_candidate_pipeline(kind: str):
            if kind == "mnb_600":
                return Pipeline([
                    ("tfidf", TfidfVectorizer(ngram_range=(1, 1), max_features=600, min_df=2, max_df=0.9, stop_words=custom_stop_words)),
                    ("nb", MultinomialNB(alpha=1.0, fit_prior=True)),
                ])
            if kind == "mnb_20000":
                return Pipeline([
                    ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=20000, min_df=2, max_df=0.85, sublinear_tf=True, stop_words=custom_stop_words)),
                    ("nb", MultinomialNB(alpha=0.25, fit_prior=True)),
                ])
            return Pipeline([
                ("features", FeatureUnion(
                    transformer_list=[
                        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=40000, sublinear_tf=True, stop_words=custom_stop_words)),
                        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=50000, sublinear_tf=True)),
                    ],
                    transformer_weights={"word": 1.0, "char": 0.6},
                )),
                ("nb", ComplementNB(alpha=0.1, norm=False)),
            ])

        candidates = [
            {"kind": "mnb_600", "name": "MultinomialNB (600-feature cap, unigram, alpha=1.0, fit_prior=True)", "max_features": 600, "ngram_range": "1-1", "alpha": 1.0},
            {"kind": "mnb_20000", "name": "MultinomialNB (20000 features, 1-2gram, alpha=0.25, fit_prior=True)", "max_features": 20000, "ngram_range": "1-2", "alpha": 0.25},
            {"kind": "cnb_tuned", "name": "ComplementNB (Word 40k + Char 50k sublinear=True, alpha=0.1, norm=False)", "max_features": 90000, "ngram_range": "word(1-2)+char(3-5)", "alpha": 0.1},
        ]

        val_strat = y_train if y_train.value_counts().min() >= 2 else None
        X_tr_sub, X_val_sub, y_tr_sub, y_val_sub = train_test_split(
            X_train, y_train, test_size=0.2, random_state=42, stratify=val_strat
        )

        validation_comparison = []
        best_cfg = candidates[0]
        best_score = (-1.0, -1.0)
        for cfg in candidates:
            cand_pipe = build_candidate_pipeline(cfg["kind"])
            cand_pipe.fit(X_tr_sub, y_tr_sub)
            y_val_pred = cand_pipe.predict(X_val_sub)
            val_acc = float(np.mean(y_val_sub.to_numpy() == y_val_pred))
            _, _, val_f1_macro, _ = precision_recall_fscore_support(
                y_val_sub, y_val_pred, average="macro", zero_division=0
            )
            val_f1_macro = float(val_f1_macro)
            if "features" in cand_pipe.named_steps:
                vocab_size = sum(len(t.vocabulary_) for _, t in cand_pipe.named_steps["features"].transformer_list)
            else:
                vocab_size = len(cand_pipe.named_steps["tfidf"].vocabulary_)
            validation_comparison.append({
                "name": cfg["name"],
                "max_features_cap": cfg["max_features"],
                "actual_vocab_size": vocab_size,
                "ngram_range": cfg["ngram_range"],
                "alpha": cfg["alpha"],
                "val_accuracy_pct": round(val_acc * 100.0, 2),
                "val_macro_f1_pct": round(val_f1_macro * 100.0, 2),
            })
            score_key = (val_acc, val_f1_macro)
            if score_key > best_score:
                best_score = score_key
                best_cfg = cfg

        # Refit ONLY the selected configuration on the full training split
        pipeline = build_candidate_pipeline(best_cfg["kind"])
        pipeline.fit(X_train, y_train)

        if "features" in pipeline.named_steps:
            actual_feature_count = sum(len(t.vocabulary_) for _, t in pipeline.named_steps["features"].transformer_list)
        else:
            actual_feature_count = len(pipeline.named_steps["tfidf"].vocabulary_)

        # Predict on training and test splits separately
        y_train_pred = pipeline.predict(X_train)
        y_test_pred = pipeline.predict(X_test)

        train_total = len(y_train)
        train_correct = int(np.sum(y_train.to_numpy() == y_train_pred))
        train_incorrect = int(np.sum(y_train.to_numpy() != y_train_pred))
        train_acc_pct = 100.0 * train_correct / train_total
        train_err_pct = 100.0 * train_incorrect / train_total

        test_total = len(y_test)
        test_correct = int(np.sum(y_test.to_numpy() == y_test_pred))
        test_incorrect = int(np.sum(y_test.to_numpy() != y_test_pred))
        test_acc_pct = 100.0 * test_correct / test_total
        test_err_pct = 100.0 * test_incorrect / test_total

        # Majority-class baseline on test split (majority class determined from training split)
        majority_class = str(y_train.value_counts().idxmax())
        majority_test_correct = int((y_test == majority_class).sum())
        majority_baseline_pct = round(100.0 * majority_test_correct / test_total, 2)

        precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
            y_test, y_test_pred, average="macro", zero_division=0
        )
        precision_weighted, recall_weighted, f1_weighted, _ = precision_recall_fscore_support(
            y_test, y_test_pred, average="weighted", zero_division=0
        )

        labels = sorted(list(set(y_test) | set(y_test_pred)))
        cm_arr = confusion_matrix(y_test, y_test_pred, labels=labels)
        cm = cm_arr.tolist()
        cls_rep = classification_report(y_test, y_test_pred, output_dict=True, zero_division=0)

        per_category_metrics = []
        zero_correct_categories = []
        for idx, cat in enumerate(labels):
            cat_stats = cls_rep.get(cat, {})
            tp = int(cm_arr[idx, idx])
            supp = int(cat_stats.get("support", 0))
            per_category_metrics.append({
                "category": cat,
                "precision": round(float(cat_stats.get("precision", 0.0)), 4),
                "recall": round(float(cat_stats.get("recall", 0.0)), 4),
                "f1": round(float(cat_stats.get("f1-score", 0.0)), 4),
                "support": supp,
                "correct": tp,
            })
            if supp > 0 and tp == 0:
                zero_correct_categories.append({"category": cat, "support": supp})

        # Top off-diagonal confusions
        confusions = []
        for i, rec_lbl in enumerate(labels):
            for j, pred_lbl in enumerate(labels):
                if i != j and cm_arr[i, j] > 0:
                    confusions.append({
                        "recorded": rec_lbl,
                        "predicted": pred_lbl,
                        "count": int(cm_arr[i, j]),
                    })
        confusions.sort(key=lambda x: x["count"], reverse=True)
        top_confusions = confusions[:10]

        # Inspect "Street lighting" vs "Streetlights" overlap (preserving original labels)
        sl_a, sl_b = "Street lighting", "Streetlights"
        sl_overlap = {"preserved_original_labels": True}
        if sl_a in labels and sl_b in labels:
            ia, ib = labels.index(sl_a), labels.index(sl_b)
            sl_overlap.update({
                "street_lighting_test_support": int(cm_arr[ia].sum()),
                "streetlights_test_support": int(cm_arr[ib].sum()),
                "street_lighting_predicted_as_streetlights": int(cm_arr[ia, ib]),
                "streetlights_predicted_as_street_lighting": int(cm_arr[ib, ia]),
                "street_lighting_correct": int(cm_arr[ia, ia]),
                "streetlights_correct": int(cm_arr[ib, ib]),
            })

        run_id = version or datetime.now().strftime("run_%Y%m%d_%H%M%S")
        trained_at = datetime.now().isoformat()

        results_table = [
            {
                "Split": "Training",
                "Total": train_total,
                "Correct": train_correct,
                "Incorrect": train_incorrect,
                "Accuracy (%)": round(train_acc_pct, 2),
                "Error rate (%)": round(train_err_pct, 2),
                "accuracy_exact": train_acc_pct,
                "error_rate_exact": train_err_pct,
            },
            {
                "Split": "Test",
                "Total": test_total,
                "Correct": test_correct,
                "Incorrect": test_incorrect,
                "Accuracy (%)": round(test_acc_pct, 2),
                "Error rate (%)": round(test_err_pct, 2),
                "accuracy_exact": test_acc_pct,
                "error_rate_exact": test_err_pct,
            },
        ]

        metrics_result = {
            "version": run_id,
            "run_id": run_id,
            "dataset_name": dataset_name,
            "dataset_checksum": dataset_checksum or "N/A",
            "source_url": source_url,
            "license": license_name,
            "text_column": text_col,
            "label_column": target_col,
            "test_size": test_size,
            "feature_count": actual_feature_count,
            "accuracy": round(test_acc_pct / 100.0, 6),
            "error_rate": round(test_err_pct / 100.0, 6),
            "train_accuracy": round(train_acc_pct / 100.0, 6),
            "train_error_rate": round(train_err_pct / 100.0, 6),
            "train_accuracy_pct": round(train_acc_pct, 2),
            "train_error_rate_pct": round(train_err_pct, 2),
            "test_accuracy_pct": round(test_acc_pct, 2),
            "test_error_rate_pct": round(test_err_pct, 2),
            "train_samples": train_total,
            "train_correct": train_correct,
            "train_errors": train_incorrect,
            "test_samples": test_total,
            "test_correct": test_correct,
            "misclassified_samples": test_incorrect,
            "precision_macro": round(float(precision_macro), 4),
            "recall_macro": round(float(recall_macro), 4),
            "f1_macro": round(float(f1_macro), 4),
            "precision_weighted": round(float(precision_weighted), 4),
            "recall_weighted": round(float(recall_weighted), 4),
            "f1_weighted": round(float(f1_weighted), 4),
            "averaging_method": "macro and weighted (sklearn precision_recall_fscore_support)",
            "classes": labels,
            "confusion_matrix": cm,
            "classification_report": cls_rep,
            "results_table": results_table,
            "selected_config": best_cfg["name"],
            "validation_comparison": validation_comparison,
            "majority_class": majority_class,
            "majority_baseline_pct": majority_baseline_pct,
            "per_category_metrics": per_category_metrics,
            "zero_correct_categories": zero_correct_categories,
            "top_confusions": top_confusions,
            "street_lighting_overlap": sl_overlap,
            "cleaning_report": clean_report,
            "rare_categories_excluded": rare_categories,
            "rare_category_handling": rare_handling,
            "cross_split_normalized_overlap": cross_split_overlap,
            "trained_at": trained_at,
        }

        split_records = {
            "run_id": run_id,
            "train_record_ids": cleaned_df.loc[X_train.index, "_source_record_id"].tolist(),
            "test_record_ids": cleaned_df.loc[X_test.index, "_source_record_id"].tolist(),
            "X_train_index": X_train.index.tolist(),
            "X_test_index": X_test.index.tolist(),
        }

        self._save_artifacts(pipeline, labels, run_id, metrics_result, split_records)

        self.pipeline = pipeline
        self.classes = labels
        self.current_version = run_id
        self.metrics = metrics_result
        self.last_trained_at = trained_at

        return metrics_result

    def _save_artifacts(
        self,
        pipeline: Pipeline,
        classes: List[str],
        version: str,
        metrics: Dict[str, Any],
        split_records: Dict[str, Any],
    ):
        for target_dir in [
            os.path.join(self.models_dir, version),
            os.path.join(self.models_dir, "latest"),
        ]:
            os.makedirs(target_dir, exist_ok=True)
            joblib.dump(pipeline, os.path.join(target_dir, "pipeline.joblib"))
            joblib.dump(classes, os.path.join(target_dir, "classes.joblib"))
            joblib.dump(metrics, os.path.join(target_dir, "metrics.joblib"))
            joblib.dump(split_records, os.path.join(target_dir, "split_records.joblib"))

    def load_latest(self) -> bool:
        latest_dir = os.path.join(self.models_dir, "latest")
        pipe_path = os.path.join(latest_dir, "pipeline.joblib")
        if not os.path.exists(pipe_path):
            self.pipeline = None
            self.classes = []
            self.metrics = {}
            self.current_version = "pending"
            self.last_trained_at = None
            return False
        try:
            self.pipeline = joblib.load(pipe_path)
            self.classes = joblib.load(os.path.join(latest_dir, "classes.joblib"))
            self.metrics = joblib.load(os.path.join(latest_dir, "metrics.joblib"))
            self.current_version = self.metrics.get("version", "latest")
            self.last_trained_at = self.metrics.get("trained_at")
            return True
        except Exception as e:
            print(f"Error loading latest pipeline: {e}")
            return False

    def load_version(self, version: str) -> bool:
        ver_dir = os.path.join(self.models_dir, version)
        pipe_path = os.path.join(ver_dir, "pipeline.joblib")
        if not os.path.exists(pipe_path):
            return False
        try:
            self.pipeline = joblib.load(pipe_path)
            self.classes = joblib.load(os.path.join(ver_dir, "classes.joblib"))
            self.metrics = joblib.load(os.path.join(ver_dir, "metrics.joblib"))
            self.current_version = version
            self.last_trained_at = self.metrics.get("trained_at")
            return True
        except Exception as e:
            print(f"Error loading pipeline version {version}: {e}")
            return False

    def predict(self, text: str) -> Dict[str, Any]:
        """Predicts category, confidence, and top-5 probabilities using the saved Pipeline."""
        if not self.is_trained():
            return {
                "success": False,
                "error": "Real-data evaluation pending. No trained real-data pipeline loaded.",
                "category": "Unclassified",
                "department": "Municipal Administration",
                "confidence": 0.0,
                "probabilities": [],
                "model_version": "pending",
            }

        cleaned = clean_text(text)
        if not cleaned:
            return {
                "success": False,
                "error": "Empty or invalid complaint text.",
                "category": "Unclassified",
                "department": "Municipal Administration",
                "confidence": 0.0,
                "probabilities": [],
                "model_version": self.current_version,
            }

        probs = self.pipeline.predict_proba([cleaned])[0]
        classes = self.pipeline.classes_

        top_indices = np.argsort(probs)[::-1]
        top_category = str(classes[top_indices[0]])
        top_confidence = float(probs[top_indices[0]])

        all_probs = [
            {"category": str(classes[i]), "probability": round(float(probs[i]), 4)}
            for i in top_indices[:5]
        ]

        department = self.category_dept_map.get(top_category, top_category)

        return {
            "success": True,
            "category": top_category,
            "department": department,
            "confidence": round(top_confidence, 4),
            "probabilities": all_probs,
            "model_version": self.current_version,
            "is_uncertain": bool(top_confidence < 0.45),
        }

    def compute_similarity(self, text1: str, text2: str) -> float:
        """Calculates cosine similarity using the fitted TF-IDF step of the Pipeline."""
        if not self.is_trained():
            v = TfidfVectorizer(ngram_range=(1, 2))
            try:
                m = v.fit_transform([clean_text(text1), clean_text(text2)])
                return float(cosine_similarity(m[0:1], m[1:2])[0][0])
            except Exception:
                return 0.0

        vectorizer = self.pipeline.named_steps.get("features") or self.pipeline.named_steps.get("tfidf")
        vecs = vectorizer.transform([clean_text(text1), clean_text(text2)])
        sim = cosine_similarity(vecs[0:1], vecs[1:2])[0][0]
        return float(sim)


# Singleton ML engine instance
ml_engine = GrievanceClassifier()
