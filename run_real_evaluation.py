"""
Real-Data Evaluation & PowerPoint Generator for Smart Public Grievance Classification.

Loads Janaagraha's "I Change My City Complaints Log - 2019-2022" CSV
(locally from datasets/ichangemycity_complaints_2019_2022.csv or via --csv),
cleans & deduplicates records, creates an 80/20 stratified split (random_state=42),
fits Pipeline(TfidfVectorizer + MultinomialNB) on training rows only,
verifies all metrics by recounting predictions.csv, and generates
Real_Data_Naive_Bayes_Performance.pptx.

Usage:
    python run_real_evaluation.py
    python run_real_evaluation.py --csv path/to/ichangemycity.csv
"""

import argparse
import json
import os
import sys
import urllib.request
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from ml_engine.classifier import (
    GrievanceClassifier,
    REAL_DATASET_URL,
    REAL_DATASET_LICENSE,
    compute_file_sha256,
    load_csv_strict,
)

DEFAULT_CSV_PATH = os.path.join("datasets", "ichangemycity_complaints_2019_2022.csv")
OUTPUT_DIR = "evaluation_outputs"
PPTX_PATH = "Real_Data_Naive_Bayes_Performance.pptx"


def try_download_csv(dest_path: str) -> bool:
    """Attempts automatic download; returns False if gated or unreachable."""
    try:
        req = urllib.request.Request(
            REAL_DATASET_URL,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "text/csv" not in ctype.lower():
                return False
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with open(dest_path, "wb") as f:
                f.write(resp.read())
            return True
    except Exception:
        return False


def generate_pptx(metrics: dict, output_path: str):
    """Generates a single 16:9 slide with an editable grouped bar chart."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)

    # Dark navy blue background (#0F172A)
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(15, 23, 42)

    # Title
    title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.75))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Training and Test Performance on Real Civic Complaints"
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = RGBColor(248, 250, 252)
    p.alignment = PP_ALIGN.CENTER

    # Editable grouped bar chart
    train_acc = float(metrics["results_table"][0]["accuracy_exact"])
    train_err = float(metrics["results_table"][0]["error_rate_exact"])
    test_acc = float(metrics["results_table"][1]["accuracy_exact"])
    test_err = float(metrics["results_table"][1]["error_rate_exact"])

    chart_data = CategoryChartData()
    chart_data.categories = ["Training", "Test"]
    chart_data.add_series("Accuracy", (round(train_acc, 2), round(test_acc, 2)))
    chart_data.add_series("Error rate", (round(train_err, 2), round(test_err, 2)))

    chart_frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(1.1),
        Inches(1.25),
        Inches(11.1),
        Inches(4.5),
        chart_data,
    )
    chart = chart_frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.TOP
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(13)
    chart.legend.font.color.rgb = RGBColor(226, 232, 240)

    # Vertical axis 0-100%
    value_axis = chart.value_axis
    value_axis.minimum_scale = 0.0
    value_axis.maximum_scale = 100.0
    value_axis.has_major_gridlines = True
    value_axis.major_gridlines.format.line.color.rgb = RGBColor(51, 65, 85)
    value_axis.tick_labels.font.size = Pt(12)
    value_axis.tick_labels.font.color.rgb = RGBColor(203, 213, 225)
    value_axis.has_title = True
    value_axis.axis_title.text_frame.text = "Percentage (0-100%)"
    value_axis.axis_title.text_frame.paragraphs[0].font.size = Pt(13)
    value_axis.axis_title.text_frame.paragraphs[0].font.color.rgb = RGBColor(203, 213, 225)

    cat_axis = chart.category_axis
    cat_axis.tick_labels.font.size = Pt(14)
    cat_axis.tick_labels.font.bold = True
    cat_axis.tick_labels.font.color.rgb = RGBColor(248, 250, 252)

    # Series colors: Teal (#14B8A6) for Accuracy, Coral (#FB7185) for Error rate
    plot = chart.plots[0]
    plot.gap_width = 120
    plot.overlap = -20
    plot.series[0].format.fill.solid()
    plot.series[0].format.fill.fore_color.rgb = RGBColor(20, 184, 166)
    plot.series[1].format.fill.solid()
    plot.series[1].format.fill.fore_color.rgb = RGBColor(251, 113, 133)

    # Data labels on all four bars (including 0.00%)
    plot.has_data_labels = True
    for series in plot.series:
        series.has_data_labels = True
        dl = series.data_labels
        dl.position = XL_LABEL_POSITION.OUTSIDE_END
        dl.number_format = "0.00\"%\""
        dl.font.size = Pt(12)
        dl.font.bold = True
        dl.font.color.rgb = RGBColor(248, 250, 252)

    # Counts summary below chart
    tr_row = metrics["results_table"][0]
    te_row = metrics["results_table"][1]
    counts_box = slide.shapes.add_textbox(Inches(0.8), Inches(5.9), Inches(11.7), Inches(0.8))
    ctf = counts_box.text_frame
    ctf.word_wrap = True
    cp = ctf.paragraphs[0]
    cp.text = (
        f"Training Split:  Correct = {tr_row['Correct']:,}  |  Incorrect = {tr_row['Incorrect']:,}  |  Total = {tr_row['Total']:,}"
        f"        •        "
        f"Test Split:  Correct = {te_row['Correct']:,}  |  Incorrect = {te_row['Incorrect']:,}  |  Total = {te_row['Total']:,}"
    )
    cp.font.size = Pt(14)
    cp.font.bold = True
    cp.font.color.rgb = RGBColor(226, 232, 240)
    cp.alignment = PP_ALIGN.CENTER

    # Footer with dataset name and run ID
    footer_box = slide.shapes.add_textbox(Inches(0.6), Inches(6.9), Inches(12.1), Inches(0.4))
    ftf = footer_box.text_frame
    fp = ftf.paragraphs[0]
    fp.text = (
        f"Dataset: {metrics['dataset_name']}  |  Run ID: {metrics['run_id']}  |  "
        f"SHA-256: {metrics['dataset_checksum'][:12]}...  |  Features: {metrics['feature_count']:,}"
    )
    fp.font.size = Pt(10)
    fp.font.color.rgb = RGBColor(148, 163, 184)
    fp.alignment = PP_ALIGN.CENTER

    prs.save(output_path)


def main():
    parser = argparse.ArgumentParser(description="Run real-data Naive Bayes evaluation and generate PPTX.")
    parser.add_argument("--csv", default=DEFAULT_CSV_PATH, help="Path to local Janaagraha I Change My City CSV")
    args = parser.parse_args()

    csv_path = args.csv
    if not os.path.exists(csv_path):
        print(f"Local CSV not found at '{csv_path}'. Attempting automatic download from OpenCity...")
        if not try_download_csv(csv_path):
            print("\n[BLOCKED] Automatic download from OpenCity failed (Cloudflare anti-bot challenge / HTTP 403).")
            print("Please download the CSV manually in your browser from:")
            print(f"  {REAL_DATASET_URL}")
            print(f"Save it to:\n  {os.path.abspath(csv_path)}")
            print("Then re-run:\n  python run_real_evaluation.py")
            sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    checksum = compute_file_sha256(csv_path)
    raw_df, encoding_used = load_csv_strict(csv_path)
    print(f"Loaded CSV strictly with encoding: {encoding_used} (SHA-256: {checksum[:12]}...)")

    classifier = GrievanceClassifier(models_dir="ml_models")
    metrics = classifier.train(
        df=raw_df,
        text_col="description",
        target_col="category_title",
        test_size=0.2,
        dataset_name=os.path.basename(csv_path),
        dataset_checksum=checksum,
        source_url=REAL_DATASET_URL,
        license_name=REAL_DATASET_LICENSE,
    )
    export_evaluation_and_pptx(classifier, raw_df, metrics, OUTPUT_DIR, PPTX_PATH)


def export_evaluation_and_pptx(
    classifier: GrievanceClassifier,
    raw_df: pd.DataFrame,
    metrics: dict,
    output_dir: str = OUTPUT_DIR,
    pptx_path: str = PPTX_PATH,
) -> dict:
    """Exports verified predictions, results table, confusion matrix, metadata, and PPTX."""
    os.makedirs(output_dir, exist_ok=True)
    run_id = metrics["run_id"]
    text_col = metrics.get("text_column", "description")
    target_col = metrics.get("label_column", "category_title")
    cleaned_df, conflicting_df, _ = classifier.prepare_real_dataset(
        raw_df, text_col=text_col, label_col=target_col
    )
    if metrics.get("rare_categories_excluded"):
        cleaned_df = cleaned_df[
            ~cleaned_df[target_col].isin(metrics["rare_categories_excluded"].keys())
        ].copy()

    X_train, X_test, y_train, y_test = train_test_split(
        cleaned_df["_cleaned_text"],
        cleaned_df[target_col],
        test_size=metrics.get("test_size", 0.2),
        random_state=42,
        stratify=cleaned_df[target_col],
    )

    y_train_pred = classifier.pipeline.predict(X_train)
    y_test_pred = classifier.pipeline.predict(X_test)

    # Export predictions.csv
    pred_rows = []
    for idx, pred in zip(X_train.index, y_train_pred):
        rec = cleaned_df.loc[idx, target_col]
        pred_rows.append({
            "run_id": run_id,
            "source_record_id": cleaned_df.loc[idx, "_source_record_id"],
            "split": "Training",
            "recorded_category": rec,
            "predicted_category": pred,
            "correct_incorrect": "Correct" if rec == pred else "Incorrect",
        })
    for idx, pred in zip(X_test.index, y_test_pred):
        rec = cleaned_df.loc[idx, target_col]
        pred_rows.append({
            "run_id": run_id,
            "source_record_id": cleaned_df.loc[idx, "_source_record_id"],
            "split": "Test",
            "recorded_category": rec,
            "predicted_category": pred,
            "correct_incorrect": "Correct" if rec == pred else "Incorrect",
        })
    pred_df = pd.DataFrame(pred_rows)
    pred_csv_path = os.path.join(output_dir, "predictions.csv")
    pred_df.to_csv(pred_csv_path, index=False)

    # Independently recount predictions.csv
    recount = pd.read_csv(pred_csv_path)
    for split_name, expected_row in [("Training", metrics["results_table"][0]), ("Test", metrics["results_table"][1])]:
        sub = recount[recount["split"] == split_name]
        c = int((sub["correct_incorrect"] == "Correct").sum())
        ic = int((sub["correct_incorrect"] == "Incorrect").sum())
        tot = len(sub)
        assert tot == expected_row["Total"]
        assert c == expected_row["Correct"]
        assert ic == expected_row["Incorrect"]

    # Export results_table.csv
    results_df = pd.DataFrame([
        {k: v for k, v in row.items() if k not in ("accuracy_exact", "error_rate_exact")}
        for row in metrics["results_table"]
    ])
    results_csv_path = os.path.join(output_dir, "results_table.csv")
    results_df.to_csv(results_csv_path, index=False)

    # Export labeled confusion_matrix.csv & verify diagonal sum
    labels = metrics["classes"]
    cm = confusion_matrix(y_test, y_test_pred, labels=labels)
    assert int(np.trace(cm)) == metrics["test_correct"], "Confusion matrix diagonal mismatch!"
    cm_df = pd.DataFrame(cm, index=labels, columns=labels)
    cm_df.index.name = "recorded \\ predicted"
    cm_csv_path = os.path.join(output_dir, "confusion_matrix.csv")
    cm_df.to_csv(cm_csv_path)

    # Export per_category_metrics.csv
    if metrics.get("per_category_metrics"):
        pd.DataFrame(metrics["per_category_metrics"]).to_csv(
            os.path.join(output_dir, "per_category_metrics.csv"), index=False
        )

    # Export conflicting_duplicates.csv
    conf_csv_path = os.path.join(output_dir, "conflicting_duplicates.csv")
    conflicting_df.to_csv(conf_csv_path, index=False)

    # Verify live prediction matches held-out test record
    sample_idx = X_test.index[0]
    sample_input = (
        f"{cleaned_df.loc[sample_idx, 'title']} {cleaned_df.loc[sample_idx, text_col]}"
        if "title" in cleaned_df.columns and text_col == "description"
        else cleaned_df.loc[sample_idx, text_col]
    )
    live_res = classifier.predict(sample_input)
    assert live_res["category"] == y_test_pred[0]

    # Save metadata JSON
    meta_path = os.path.join(output_dir, "evaluation_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    # Generate PowerPoint slide ONLY after evaluation & verification succeed
    generate_pptx(metrics, pptx_path)

    print(f"Run ID: {run_id}")
    print(f"Selected Config: {metrics.get('selected_config')}")
    print(results_df.to_string(index=False))
    print(f"Majority Baseline ({metrics.get('majority_class')}): {metrics.get('majority_baseline_pct')}% | Test Macro F1: {round(metrics.get('f1_macro', 0)*100, 2)}%")
    print(f"\nSaved PowerPoint: {os.path.abspath(pptx_path)}")
    print(f"Saved Pipeline  : {os.path.abspath(os.path.join('ml_models', run_id, 'pipeline.joblib'))}")
    print(f"Saved Predictions: {os.path.abspath(pred_csv_path)}")
    print(f"Saved Results   : {os.path.abspath(results_csv_path)}")
    print(f"Saved ConfMatrix: {os.path.abspath(cm_csv_path)}")
    return {
        "pptx_path": os.path.abspath(pptx_path),
        "predictions_csv": os.path.abspath(pred_csv_path),
        "results_csv": os.path.abspath(results_csv_path),
        "confusion_matrix_csv": os.path.abspath(cm_csv_path),
    }


if __name__ == "__main__":
    main()
