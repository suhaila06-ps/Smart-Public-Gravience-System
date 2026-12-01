import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  BrainCircuit,
  Upload,
  Play,
  CheckCircle,
  AlertCircle,
  FileSpreadsheet,
  Activity,
  History,
  RotateCcw
} from 'lucide-react';

export const MLTraining: React.FC = () => {
  const { token } = useAuth();

  const [status, setStatus] = useState<any>(null);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [selectedDataset, setSelectedDataset] = useState('ichangemycity_complaints_2019_2022.csv');
  const [textCol, setTextCol] = useState('description');
  const [targetCol, setTargetCol] = useState('category_title');
  const [testSize, setTestSize] = useState('0.2');
  const [versionLabel, setVersionLabel] = useState('');

  // Uploading
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadEncoding, setUploadEncoding] = useState<string>('');
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [uploadInfo, setUploadInfo] = useState<any>(null);

  // Training
  const [isTraining, setIsTraining] = useState(false);
  const [trainResult, setTrainResult] = useState<any>(null);
  const [trainError, setTrainError] = useState('');

  // Live Test Classifier
  const [sampleTitle, setSampleTitle] = useState('');
  const [sampleText, setSampleText] = useState('There are massive potholes on the ring road flyover causing bike skids and accidents');
  const [prediction, setPrediction] = useState<any>(null);
  const [isPredicting, setIsPredicting] = useState(false);

  const fetchStatus = async () => {
    if (!token) return;
    try {
      const res = await fetch('/api/ml/status', {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        setStatus(await res.json());
      }
    } catch (e) {
      console.error(e);
    }
  };

  const fetchDatasets = async () => {
    if (!token) return;
    try {
      const res = await fetch('/api/datasets', {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        const list = await res.json();
        setDatasets(list);
        if (list.length > 0 && !list.some((d: any) => d.filename === selectedDataset)) {
          setSelectedDataset(list[0].filename);
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    fetchStatus();
    fetchDatasets();
  }, [token]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile || !token) return;
    setIsUploading(true);
    setUploadError('');
    setUploadInfo(null);
    try {
      const formData = new FormData();
      formData.append('file', uploadFile);
      if (uploadEncoding) {
        formData.append('encoding', uploadEncoding);
      }
      const res = await fetch('/api/datasets/upload', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: formData
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'CSV upload failed');
      }
      setUploadInfo(data);
      setSelectedDataset(data.filename);
      setUploadFile(null);
      await fetchDatasets();
    } catch (err: any) {
      setUploadError(err.message || 'CSV upload failed');
    } finally {
      setIsUploading(false);
    }
  };

  const activeDatasetMeta = datasets.find((d) => d.filename === selectedDataset) || uploadInfo;

  const handleTrain = async () => {
    if (!token) return;
    setIsTraining(true);
    setTrainError('');
    setTrainResult(null);
    try {
      const res = await fetch('/api/ml/train', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          dataset_name: selectedDataset,
          text_column: textCol,
          target_column: targetCol,
          test_size: parseFloat(testSize),
          version_label: versionLabel || undefined,
          expected_checksum: activeDatasetMeta?.checksum || undefined,
          encoding: uploadEncoding || activeDatasetMeta?.encoding || undefined
        })
      });
      const data = await res.json();
      if (!res.ok) {
        await fetchStatus();
        throw new Error(data.detail || 'Training failed');
      }
      setTrainResult(data.metrics);
      await fetchStatus();
    } catch (err: any) {
      setTrainError(err.message);
    } finally {
      setIsTraining(false);
    }
  };

  const handlePredictTest = async () => {
    const combinedText = sampleTitle.trim() ? `${sampleTitle.trim()} ${sampleText.trim()}` : sampleText.trim();
    if (!combinedText) return;
    setIsPredicting(true);
    try {
      const res = await fetch('/api/ml/predict', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: combinedText })
      });
      if (res.ok) {
        setPrediction(await res.json());
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsPredicting(false);
    }
  };

  const metrics = status?.metrics || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <BrainCircuit className="w-6 h-6 text-blue-600" />
          <span>Multinomial Naive Bayes Model & Training Engine</span>
        </h1>
        <p className="text-xs text-slate-500 mt-1">
          Genuinely train, evaluate, test, and persist TF-IDF vectorizer and Naive Bayes classifiers with train/test splits.
        </p>
      </div>

      {/* Model Active Status Card */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className={`w-3 h-3 rounded-full ${status?.is_trained ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'}`} />
              <span className="font-bold text-slate-900 dark:text-white text-base">
                {status?.is_trained ? 'Real-Data Pipeline Active & Loaded in Memory' : (status?.evaluation_status || 'Real-data evaluation pending.')}
              </span>
              <span className="font-mono text-xs px-2 py-0.5 rounded bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
                {status?.current_version}
              </span>
            </div>
            <div className="text-xs text-slate-500 mt-1">
              Last trained: {status?.last_trained_at ? new Date(status.last_trained_at).toLocaleString() : 'Never'}
            </div>
          </div>

          {status?.is_trained && (
            <div className="flex flex-wrap gap-3 text-xs">
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-24">
                <div className="text-[10px] text-slate-400">Test Accuracy</div>
                <div className="text-base font-extrabold text-blue-600">{((metrics.accuracy || 0) * 100).toFixed(2)}%</div>
                <div className="text-[10px] text-slate-500 font-medium">
                  {(metrics.test_samples ?? 0) - (metrics.misclassified_samples ?? 0)} / {metrics.test_samples ?? 0}
                </div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-28">
                <div className="text-[10px] text-slate-400">Test Error Rate</div>
                <div className="text-base font-extrabold text-rose-600">
                  {((metrics.error_rate ?? 0) * 100).toFixed(2)}%
                </div>
                <div className="text-[10px] text-slate-500 font-medium">
                  {metrics.misclassified_samples ?? 0} / {metrics.test_samples ?? 0}
                </div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-24">
                <div className="text-[10px] text-slate-400">Training Accuracy</div>
                <div className="text-base font-extrabold text-indigo-600">
                  {((metrics.train_accuracy ?? (1 - (metrics.train_error_rate ?? 0))) * 100).toFixed(2)}%
                </div>
                <div className="text-[10px] text-slate-500 font-medium">
                  {(metrics.train_samples ?? 0) - (metrics.train_errors ?? 0)} / {metrics.train_samples ?? 0}
                </div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-28">
                <div className="text-[10px] text-slate-400">Training Error Rate</div>
                <div className="text-base font-extrabold text-amber-600">
                  {((metrics.train_error_rate ?? 0) * 100).toFixed(2)}%
                </div>
                <div className="text-[10px] text-slate-500 font-medium">
                  {metrics.train_errors ?? 0} / {metrics.train_samples ?? 0}
                </div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-24">
                <div className="text-[10px] text-slate-400">Macro Precision</div>
                <div className="text-base font-extrabold text-cyan-600">{((metrics.precision_macro || 0) * 100).toFixed(2)}%</div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-24">
                <div className="text-[10px] text-slate-400">Macro Recall</div>
                <div className="text-base font-extrabold text-teal-600">{((metrics.recall_macro || 0) * 100).toFixed(2)}%</div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-24">
                <div className="text-[10px] text-slate-400">Macro F1</div>
                <div className="text-base font-extrabold text-emerald-600">{((metrics.f1_macro || 0) * 100).toFixed(2)}%</div>
              </div>
              <div className="text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 min-w-20">
                <div className="text-[10px] text-slate-400">Classes</div>
                <div className="text-base font-extrabold text-slate-700 dark:text-slate-300">{status?.classes?.length || 0}</div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Training & Live Testing Split */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Dataset Selection & Training Execution */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Upload className="w-4 h-4 text-blue-600" />
              <span>Dataset & Model Retraining</span>
            </h2>
          </div>

          {trainError && (
            <div className="p-3 bg-red-50 text-red-600 rounded-lg text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{trainError}</span>
            </div>
          )}

          {/* Upload New CSV Dataset */}
          <form onSubmit={handleUpload} className="p-3 bg-slate-50 dark:bg-slate-800/40 rounded-xl space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-700 dark:text-slate-300">Upload New Dataset (.csv)</span>
              <select
                value={uploadEncoding}
                onChange={(e) => setUploadEncoding(e.target.value)}
                className="p-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-[11px]"
                title="CSV Encoding"
              >
                <option value="">Auto (UTF-8-BOM → Windows-1252)</option>
                <option value="utf-8-sig">UTF-8 (with BOM)</option>
                <option value="cp1252">Windows-1252 (cp1252)</option>
                <option value="latin-1">Latin-1 (iso-8859-1)</option>
              </select>
            </div>
            <div className="flex gap-2">
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setUploadFile(e.target.files ? e.target.files[0] : null)}
                className="text-xs file:py-1 file:px-3 file:rounded file:border-0 file:bg-blue-600 file:text-white"
              />
              <button
                type="submit"
                disabled={!uploadFile || isUploading}
                className="px-3 py-1 bg-slate-800 text-white rounded text-xs font-semibold hover:bg-slate-900 disabled:opacity-50"
              >
                {isUploading ? 'Uploading...' : 'Upload'}
              </button>
            </div>
            {uploadError && (
              <div className="p-2 bg-red-50 text-red-600 rounded text-[11px] flex items-center gap-1.5">
                <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
                <span>Parse / Upload Error: {uploadError}</span>
              </div>
            )}
          </form>

          {/* Retrain Parameters */}
          <div className="space-y-3 text-xs">
            <div>
              <label className="block text-slate-500 font-semibold mb-1">Select Training CSV</label>
              <select
                value={selectedDataset}
                onChange={(e) => setSelectedDataset(e.target.value)}
                className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                {datasets.map((d) => (
                  <option key={d.filename} value={d.filename}>
                    {d.filename} ({d.parse_error ? 'PARSE ERROR' : `${d.raw_rows ?? d.rows} raw / ${d.usable_rows ?? d.rows} usable rows`}, {d.size_kb} KB)
                  </option>
                ))}
              </select>
            </div>

            {activeDatasetMeta && (
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700 space-y-2 text-[11px]">
                {activeDatasetMeta.parse_error ? (
                  <div className="text-red-600 font-semibold">
                    CSV Parse Error: {activeDatasetMeta.parse_error}
                  </div>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-600 dark:text-slate-300">
                      <span><strong>ID:</strong> <code className="font-mono">{activeDatasetMeta.dataset_id}</code></span>
                      <span><strong>Encoding:</strong> {activeDatasetMeta.encoding}</span>
                      <span><strong>Raw rows:</strong> {activeDatasetMeta.raw_rows?.toLocaleString?.() ?? activeDatasetMeta.raw_rows}</span>
                      <span><strong>Usable rows:</strong> {activeDatasetMeta.usable_rows?.toLocaleString?.() ?? activeDatasetMeta.usable_rows}</span>
                    </div>
                    {activeDatasetMeta.raw_rows === 0 && (
                      <div className="text-amber-600 font-semibold">
                        This CSV parsed cleanly with 0 data rows.
                      </div>
                    )}
                    {activeDatasetMeta.preview && activeDatasetMeta.preview.length > 0 && (
                      <div className="overflow-x-auto max-h-28 border border-slate-200 dark:border-slate-700 rounded">
                        <table className="w-full text-left text-[10px]">
                          <thead className="bg-slate-100 dark:bg-slate-800 text-slate-500">
                            <tr>
                              {Object.keys(activeDatasetMeta.preview[0]).slice(0, 4).map((col) => (
                                <th key={col} className="px-2 py-1 font-semibold">{col}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                            {activeDatasetMeta.preview.slice(0, 3).map((row: any, rIdx: number) => (
                              <tr key={rIdx}>
                                {Object.keys(activeDatasetMeta.preview[0]).slice(0, 4).map((col) => (
                                  <td key={col} className="px-2 py-1 truncate max-w-[160px]">{String(row[col] ?? '')}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-slate-500 font-semibold mb-1">Text Column</label>
                <input
                  type="text"
                  value={textCol}
                  onChange={(e) => setTextCol(e.target.value)}
                  className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block text-slate-500 font-semibold mb-1">Target Category Column</label>
                <input
                  type="text"
                  value={targetCol}
                  onChange={(e) => setTargetCol(e.target.value)}
                  className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-slate-500 font-semibold mb-1">Holdout Test Split</label>
                <select
                  value={testSize}
                  onChange={(e) => setTestSize(e.target.value)}
                  className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                >
                  <option value="0.15">15% Test Split</option>
                  <option value="0.2">20% Test Split (Default)</option>
                  <option value="0.25">25% Test Split</option>
                  <option value="0.3">30% Test Split</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-500 font-semibold mb-1">Version Label (Optional)</label>
                <input
                  type="text"
                  value={versionLabel}
                  onChange={(e) => setVersionLabel(e.target.value)}
                  placeholder="e.g. v2_expanded"
                  className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                />
              </div>
            </div>

            <button
              onClick={handleTrain}
              disabled={isTraining}
              className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl shadow transition flex items-center justify-center gap-2 disabled:opacity-50 mt-2"
            >
              <Play className="w-4 h-4" />
              <span>{isTraining ? 'Extracting TF-IDF Features & Fitting Naive Bayes...' : 'Train Naive Bayes Model'}</span>
            </button>
          </div>

          {trainResult && (
            <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900 rounded-xl text-xs space-y-1">
              <div className="font-bold text-emerald-700 dark:text-emerald-400">Model Successfully Trained!</div>
              <div>Version: {trainResult.version}</div>
              <div>Test Accuracy: {(trainResult.accuracy * 100).toFixed(2)}%</div>
              <div>Test Error Rate: {((trainResult.error_rate ?? 0) * 100).toFixed(2)}% ({trainResult.misclassified_samples ?? 0} / {trainResult.test_samples ?? 0})</div>
              <div>Training Error Rate: {((trainResult.train_error_rate ?? 0) * 100).toFixed(2)}% ({trainResult.train_errors ?? 0} / {trainResult.train_samples ?? 0})</div>
              <div>Train Samples: {trainResult.train_samples} | Test Samples: {trainResult.test_samples}</div>
            </div>
          )}
        </div>

        {/* Right: Live Interactive Naive Bayes Classification Playground */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <h2 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Activity className="w-4 h-4 text-emerald-600" />
            <span>Live Naive Bayes Classification Tester</span>
          </h2>

          <div className="space-y-3 text-xs">
            <div>
              <label className="block text-slate-500 font-semibold mb-1">
                Complaint Title (Optional)
              </label>
              <input
                type="text"
                value={sampleTitle}
                onChange={(e) => setSampleTitle(e.target.value)}
                placeholder="Optional short complaint title..."
                className="w-full p-2.5 text-xs rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-slate-500 font-semibold mb-1">
                Enter Sample Public Grievance Description
              </label>
              <textarea
                rows={4}
                value={sampleText}
                onChange={(e) => setSampleText(e.target.value)}
                placeholder="Type any civic issue to test live Naive Bayes prediction..."
                className="w-full p-3 text-xs rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>

            <button
              onClick={handlePredictTest}
              disabled={isPredicting || !sampleText.trim()}
              className="w-full py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-xl text-xs transition disabled:opacity-50"
            >
              {isPredicting ? 'Classifying...' : 'Predict Department & Probabilities'}
            </button>

            {prediction && (
              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-3">
                <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
                  <span className="font-semibold text-slate-500">Predicted Category:</span>
                  <span className="font-bold text-blue-600 text-sm">{prediction.category}</span>
                </div>
                <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
                  <span className="font-semibold text-slate-500">Target Department:</span>
                  <span className="font-semibold text-slate-800 dark:text-slate-200">{prediction.department}</span>
                </div>
                <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
                  <span className="font-semibold text-slate-500">Model score for this complaint:</span>
                  <span className="font-bold text-emerald-600">{(prediction.confidence * 100).toFixed(1)}%</span>
                </div>
                <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
                  <span className="font-semibold text-slate-500">Active Pipeline Run ID:</span>
                  <span className="font-mono text-[11px] text-blue-600">{prediction.model_version}</span>
                </div>

                <div>
                  <div className="font-semibold text-slate-500 mb-1.5">Top 5 Posterior Probabilities:</div>
                  <div className="space-y-1.5">
                    {prediction.probabilities?.map((p: any, idx: number) => (
                      <div key={idx} className="flex items-center justify-between text-[11px]">
                        <span className="truncate pr-2">{p.category}</span>
                        <span className="font-mono font-medium">{(p.probability * 100).toFixed(1)}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Model History Table */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-3">
        <h2 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <History className="w-4 h-4 text-blue-600" />
          <span>Model Training History & Version Registry</span>
        </h2>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold uppercase tracking-wider">
              <tr>
                <th className="py-2.5 px-3">Version</th>
                <th className="py-2.5 px-3">Dataset</th>
                <th className="py-2.5 px-3">Samples</th>
                <th className="py-2.5 px-3">Accuracy</th>
                <th className="py-2.5 px-3">Macro F1</th>
                <th className="py-2.5 px-3">Trained At</th>
                <th className="py-2.5 px-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {status?.history?.map((h: any) => (
                <tr key={h.version} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="py-2.5 px-3 font-mono font-bold text-blue-600">{h.version}</td>
                  <td className="py-2.5 px-3">{h.dataset_name}</td>
                  <td className="py-2.5 px-3">{h.total_samples}</td>
                  <td className="py-2.5 px-3 font-semibold text-emerald-600">{(h.accuracy * 100).toFixed(1)}%</td>
                  <td className="py-2.5 px-3 font-semibold text-blue-600">{(h.f1_macro * 100).toFixed(1)}%</td>
                  <td className="py-2.5 px-3 text-slate-400">{new Date(h.trained_at).toLocaleString()}</td>
                  <td className="py-2.5 px-3">
                    {h.status === 'failed' ? (
                      <span
                        title={h.error || 'Retraining failed'}
                        className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-700 font-bold text-[10px]"
                      >
                        Failed
                      </span>
                    ) : h.is_active ? (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold text-[10px]">
                        Active
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 text-[10px]">
                        Archived
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
