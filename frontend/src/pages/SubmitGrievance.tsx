import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Send,
  Sparkles,
  MapPin,
  Paperclip,
  AlertCircle,
  CheckCircle,
  Building,
  ShieldCheck
} from 'lucide-react';

const CATEGORIES = [
  'Roads and Infrastructure',
  'Water Supply',
  'Sanitation and Garbage',
  'Electricity and Streetlights',
  'Drainage and Sewage',
  'Healthcare',
  'Education',
  'Public Transport',
  'Food and Ration',
  'Public Safety',
  'Housing',
  'Other Public Services'
];

const NCR_DISTRICTS = [
  'Central Delhi',
  'East Delhi',
  'New Delhi',
  'North Delhi',
  'North East Delhi',
  'North West Delhi',
  'Shahdara',
  'South Delhi',
  'South East Delhi',
  'South West Delhi',
  'West Delhi',
  'Gurugram',
  'Faridabad',
  'Noida',
  'Ghaziabad'
];

export const SubmitGrievance: React.FC = () => {
  const { token, user } = useAuth();
  const navigate = useNavigate();

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [district, setDistrict] = useState(NCR_DISTRICTS[0]);
  const [city, setCity] = useState('Delhi NCR');
  const [locality, setLocality] = useState('');
  const [category, setCategory] = useState('');
  const [contactPhone, setContactPhone] = useState(user?.phone || '');
  const [file, setFile] = useState<File | null>(null);

  // Live AI Prediction Preview
  const [isPredicting, setIsPredicting] = useState(false);
  const [aiPreview, setAiPreview] = useState<any>(null);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successData, setSuccessData] = useState<any>(null);

  // Test live AI prediction as citizen types
  const handleDescriptionBlur = async () => {
    if (description.trim().length >= 15) {
      setIsPredicting(true);
      try {
        const res = await fetch('/api/ml/predict', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: `${title} ${description}` })
        });
        if (res.ok) {
          const data = await res.json();
          setAiPreview(data);
        }
      } catch (e) {
        console.error(e);
      } finally {
        setIsPredicting(false);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError('');
    setSubmitting(true);

    try {
      const res = await fetch('/api/grievances', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          title,
          description,
          district,
          city,
          locality,
          category: category || undefined,
          contact_phone: contactPhone,
          state: 'National Capital Region'
        })
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to submit grievance');
      }

      // If user selected a file, upload it
      if (file && data.grievance_id) {
        const formData = new FormData();
        formData.append('file', file);
        await fetch(`/api/grievances/${data.grievance_id}/attachments`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
          body: formData
        });
      }

      setSuccessData(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (successData) {
    return (
      <div className="max-w-2xl mx-auto bg-white dark:bg-[#111827] rounded-2xl p-8 border border-slate-200 dark:border-slate-800 shadow-xl text-center space-y-5">
        <div className="w-16 h-16 bg-emerald-100 dark:bg-emerald-950/40 text-emerald-600 rounded-full mx-auto flex items-center justify-center">
          <CheckCircle className="w-8 h-8" />
        </div>
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Grievance Lodged Successfully!</h2>
          <p className="text-sm text-slate-500 mt-1">
            Your complaint has been processed and automatically classified using the trained Naive Bayes model.
          </p>
        </div>

        <div className="p-4 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700 text-left space-y-2 text-sm">
          <div className="flex justify-between items-center py-1 border-b border-slate-200 dark:border-slate-700">
            <span className="text-slate-500">Tracking Reference ID:</span>
            <span className="font-mono font-bold text-blue-600 text-base">{successData.tracking_id}</span>
          </div>
          <div className="flex justify-between items-center py-1 border-b border-slate-200 dark:border-slate-700">
            <span className="text-slate-500">Predicted Category:</span>
            <span className="font-semibold">{successData.predicted_category}</span>
          </div>
          <div className="flex justify-between items-center py-1 border-b border-slate-200 dark:border-slate-700">
            <span className="text-slate-500">Assigned Department:</span>
            <span className="font-semibold text-blue-600">{successData.department}</span>
          </div>
          <div className="flex justify-between items-center py-1 border-b border-slate-200 dark:border-slate-700">
            <span className="text-slate-500">Priority Level:</span>
            <span className={`font-semibold ${
              successData.priority === 'Critical' ? 'text-red-500' : 'text-amber-500'
            }`}>
              {successData.priority}
            </span>
          </div>
          <div className="flex justify-between items-center py-1">
            <span className="text-slate-500">AI Confidence:</span>
            <span className="font-medium text-emerald-600">
              {(successData.confidence * 100).toFixed(1)}%
            </span>
          </div>
        </div>

        <div className="flex justify-center gap-3">
          <button
            onClick={() => navigate(`/citizen/grievance/${successData.grievance_id}`)}
            className="px-5 py-2.5 bg-blue-600 text-white text-sm font-semibold rounded-xl hover:bg-blue-700 transition"
          >
            Track Grievance Status
          </button>
          <button
            onClick={() => {
              setSuccessData(null);
              setTitle('');
              setDescription('');
              setLocality('');
              setFile(null);
              setAiPreview(null);
            }}
            className="px-5 py-2.5 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 text-sm font-semibold rounded-xl hover:bg-slate-200 dark:hover:bg-slate-700 transition"
          >
            Lodge Another Grievance
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Lodge Public Grievance</h1>
        <p className="text-xs text-slate-500 mt-1">
          Provide complete and factual details. The Multinomial Naive Bayes AI engine will automatically analyze the complaint and dispatch it to the responsible department.
        </p>
      </div>

      {error && (
        <div className="p-3 bg-red-50 dark:bg-red-950/30 text-red-600 border border-red-200 dark:border-red-900 rounded-xl text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 p-6 md:p-8 space-y-5 shadow-sm">
        <div>
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
            Grievance Title / Subject *
          </label>
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Broken water pipeline leaking near main market road"
            className="w-full px-3.5 py-2.5 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Detailed Description *
            </label>
            <span className="text-[11px] text-slate-400">
              Include specific details, duration, and severity
            </span>
          </div>
          <textarea
            required
            rows={5}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            onBlur={handleDescriptionBlur}
            placeholder="Describe the issue in detail. For example: Piped water supply has been contaminated with sewer leakage for the last 3 days in Block B..."
            className="w-full px-3.5 py-2.5 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {/* Live AI Classification Preview Pill */}
        {isPredicting && (
          <div className="p-3 bg-blue-50 dark:bg-blue-950/20 border border-blue-200 dark:border-blue-800 rounded-xl text-xs text-blue-600 dark:text-blue-400 flex items-center gap-2 animate-pulse">
            <Sparkles className="w-4 h-4" />
            <span>Analyzing grievance text with Naive Bayes classification model...</span>
          </div>
        )}

        {aiPreview && aiPreview.success && (
          <div className="p-3.5 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-blue-950/30 dark:to-indigo-950/30 border border-blue-200 dark:border-blue-800 rounded-xl">
            <div className="flex items-center gap-2 text-xs font-bold text-blue-700 dark:text-blue-300 mb-1">
              <Sparkles className="w-4 h-4 text-blue-600" />
              <span>AI Classification Preview (Multinomial Naive Bayes)</span>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs mt-2">
              <div>
                <span className="text-slate-500 block text-[10px]">Predicted Category</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200">{aiPreview.category}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px]">Target Department</span>
                <span className="font-semibold text-blue-600">{aiPreview.department}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px]">Model Confidence</span>
                <span className="font-semibold text-emerald-600">{(aiPreview.confidence * 100).toFixed(1)}%</span>
              </div>
            </div>
          </div>
        )}

        {/* Location Details */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              District *
            </label>
            <select
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              {NCR_DISTRICTS.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              City / Zone *
            </label>
            <input
              type="text"
              required
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="e.g. Delhi NCR"
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Locality / Street / Landmark *
            </label>
            <input
              type="text"
              required
              value={locality}
              onChange={(e) => setLocality(e.target.value)}
              placeholder="e.g. Sector 14, Main Road"
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>
        </div>

        {/* Optional Category & File Upload */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Citizen Category Hint <span className="text-slate-400 font-normal">(Optional)</span>
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Let AI Auto-Determine</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Contact Phone Number
            </label>
            <input
              type="tel"
              value={contactPhone}
              onChange={(e) => setContactPhone(e.target.value)}
              placeholder="+91 9876543210"
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
            Supporting Evidence / Photo <span className="text-slate-400 font-normal">(Optional)</span>
          </label>
          <div className="flex items-center gap-3">
            <input
              type="file"
              accept="image/*,.pdf,.doc,.docx"
              onChange={(e) => setFile(e.target.files ? e.target.files[0] : null)}
              className="text-xs text-slate-500 file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-blue-50 file:text-blue-600 dark:file:bg-blue-950/40 dark:file:text-blue-300 hover:file:bg-blue-100"
            />
          </div>
        </div>

        <div className="pt-2">
          <button
            type="submit"
            disabled={submitting}
            className="w-full py-3 px-6 bg-blue-600 hover:bg-blue-700 text-white font-bold text-sm rounded-xl shadow-md transition flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
            <span>{submitting ? 'Processing Grievance & ML Classification...' : 'Submit Grievance to Government'}</span>
          </button>
        </div>
      </form>
    </div>
  );
};
