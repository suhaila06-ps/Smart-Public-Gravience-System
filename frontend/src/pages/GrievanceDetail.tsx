import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  CheckCircle2,
  Clock,
  Building,
  Brain,
  AlertTriangle,
  Send,
  Star,
  RotateCcw,
  ShieldAlert,
  ArrowLeft
} from 'lucide-react';

export const GrievanceDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { token, user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Remarks submission
  const [remarkText, setRemarkText] = useState('');
  const [isInternal, setIsInternal] = useState(false);
  const [submittingRemark, setSubmittingRemark] = useState(false);

  // Status update (Admin/Officer)
  const [newStatus, setNewStatus] = useState('');
  const [statusComment, setStatusComment] = useState('');

  // Feedback (Citizen)
  const [rating, setRating] = useState(5);
  const [feedbackComment, setFeedbackComment] = useState('');
  const [requestReopen, setRequestReopen] = useState(false);
  const [submittingFeedback, setSubmittingFeedback] = useState(false);

  const fetchDetail = async () => {
    if (!token || !id) return;
    try {
      const res = await fetch(`/api/grievances/${id}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!res.ok) {
        throw new Error('Failed to load grievance details');
      }
      const json = await res.json();
      setData(json);
      setNewStatus(json.status);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDetail();
  }, [id, token]);

  const handleRemarkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!remarkText.trim() || !token) return;
    setSubmittingRemark(true);
    try {
      const res = await fetch(`/api/grievances/${id}/remarks`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          remark: remarkText,
          is_internal_only: isInternal
        })
      });
      if (res.ok) {
        setRemarkText('');
        fetchDetail();
      }
    } catch (e) {
      console.error(e);
    } finally {
      setSubmittingRemark(false);
    }
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    try {
      const res = await fetch(`/api/grievances/${id}/status`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          status: newStatus,
          remarks: statusComment
        })
      });
      if (res.ok) {
        setStatusComment('');
        fetchDetail();
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleFeedbackSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmittingFeedback(true);
    try {
      const res = await fetch(`/api/grievances/${id}/feedback`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          rating,
          comments: feedbackComment,
          is_satisfied: rating >= 3,
          request_reopen: requestReopen
        })
      });
      if (res.ok) {
        fetchDetail();
      }
    } catch (e) {
      console.error(e);
    } finally {
      setSubmittingFeedback(false);
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading grievance details...</div>;
  }

  if (error || !data) {
    return (
      <div className="p-6 bg-red-50 text-red-600 rounded-xl text-center">
        <p className="font-semibold">{error || 'Grievance not found'}</p>
        <Link to="/" className="text-xs text-blue-600 underline mt-2 inline-block">Return to dashboard</Link>
      </div>
    );
  }

  const isStaff = ['admin', 'dept_admin', 'officer'].includes(user?.role || '');

  return (
    <div className="space-y-6">
      {/* Top Bar with Tracking ID */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <Link
            to={user?.role === 'citizen' ? '/citizen/grievances' : '/admin/grievances'}
            className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
          >
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-lg font-extrabold text-blue-600 dark:text-blue-400">
                {data.tracking_id}
              </span>
              <span
                className={`text-xs px-2.5 py-0.5 rounded-full font-bold ${
                  data.priority === 'Critical'
                    ? 'bg-red-100 text-red-700 dark:bg-red-950/40 dark:text-red-400'
                    : data.priority === 'High'
                    ? 'bg-orange-100 text-orange-700 dark:bg-orange-950/40 dark:text-orange-400'
                    : 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400'
                }`}
              >
                {data.priority} Priority
              </span>
              {data.is_escalated && (
                <span className="text-xs px-2.5 py-0.5 rounded-full font-bold bg-purple-100 text-purple-700 flex items-center gap-1">
                  <ShieldAlert className="w-3.5 h-3.5" /> Escalated
                </span>
              )}
            </div>
            <h1 className="text-lg md:text-xl font-bold text-slate-900 dark:text-white mt-1">
              {data.title}
            </h1>
          </div>
        </div>

        <div className="text-right">
          <span
            className={`text-xs px-3 py-1.5 rounded-xl font-bold uppercase tracking-wider inline-block ${
              data.status === 'Resolved'
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400'
                : data.status === 'In Progress' || data.status === 'Under Investigation'
                ? 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400'
                : 'bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400'
            }`}
          >
            Status: {data.status}
          </span>
          {data.deadline && (
            <div className="text-[11px] text-slate-500 mt-1 flex items-center justify-end gap-1">
              <Clock className="w-3.5 h-3.5" />
              SLA Deadline: {new Date(data.deadline).toLocaleString()}
            </div>
          )}
        </div>
      </div>

      {/* Main Grid: Details & AI Model breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Description, Location, History, Timeline */}
        <div className="lg:col-span-2 space-y-6">
          {/* Complaint Description */}
          <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">
              Grievance Description & Context
            </h2>
            <p className="text-sm text-slate-800 dark:text-slate-200 whitespace-pre-line leading-relaxed">
              {data.description}
            </p>

            <div className="pt-3 border-t border-slate-100 dark:border-slate-800 grid grid-cols-2 md:grid-cols-3 gap-3 text-xs">
              <div>
                <span className="text-slate-500 block">District</span>
                <span className="font-semibold">{data.district}</span>
              </div>
              <div>
                <span className="text-slate-500 block">Locality / Address</span>
                <span className="font-semibold">{data.locality}, {data.city}</span>
              </div>
              <div>
                <span className="text-slate-500 block">Submitted On</span>
                <span className="font-semibold">{new Date(data.created_at).toLocaleString()}</span>
              </div>
              <div>
                <span className="text-slate-500 block">Assigned Officer</span>
                <span className="font-semibold text-blue-600">
                  {data.assigned_officer_name || 'Pending Officer Assignment'}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block">Citizen Contact</span>
                <span className="font-semibold">{data.citizen_name} ({data.citizen_phone || 'N/A'})</span>
              </div>
            </div>

            {/* Attachments */}
            {data.attachments && data.attachments.length > 0 && (
              <div className="pt-3 border-t border-slate-100 dark:border-slate-800">
                <span className="text-xs font-semibold text-slate-500 block mb-2">Supporting Attachments</span>
                <div className="flex flex-wrap gap-2">
                  {data.attachments.map((att: any) => (
                    <a
                      key={att.id}
                      href={att.file_path}
                      target="_blank"
                      rel="noreferrer"
                      className="px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-xs text-blue-600 hover:underline flex items-center gap-1.5"
                    >
                      <span>📎 {att.filename}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Verification Timeline */}
          <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">
              Audit Status History & Lifecycle
            </h2>
            <div className="space-y-4 relative before:absolute before:inset-0 before:left-3.5 before:w-0.5 before:bg-slate-200 dark:before:bg-slate-800">
              {data.history?.map((h: any, idx: number) => (
                <div key={idx} className="relative flex items-start gap-4 pl-8">
                  <div className="absolute left-1.5 top-1 w-4 h-4 rounded-full bg-blue-600 ring-4 ring-white dark:ring-[#111827]" />
                  <div className="flex-1 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900 dark:text-white">
                        {h.new_status}
                      </span>
                      <span className="text-[11px] text-slate-400">
                        {new Date(h.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="text-slate-500 mt-0.5">By: {h.action_by}</div>
                    {h.comments && (
                      <div className="mt-1 p-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-slate-700 dark:text-slate-300">
                        {h.comments}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Remarks & Notes Thread */}
          <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">
              Official Remarks & Citizen Communications
            </h2>
            <div className="space-y-3">
              {data.remarks?.length === 0 ? (
                <div className="text-xs text-slate-400 py-2">No remarks logged yet.</div>
              ) : (
                data.remarks?.map((r: any) => (
                  <div
                    key={r.id}
                    className={`p-3 rounded-xl border text-xs space-y-1 ${
                      r.is_internal_only
                        ? 'bg-amber-50/50 dark:bg-amber-950/20 border-amber-200 dark:border-amber-900'
                        : 'bg-slate-50 dark:bg-slate-800/40 border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-800 dark:text-slate-200">
                        {r.author_name}{' '}
                        <span className="text-[10px] text-slate-500 font-normal capitalize">
                          ({r.author_role.replace('_', ' ')})
                        </span>
                      </span>
                      <span className="text-[10px] text-slate-400">
                        {new Date(r.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="text-slate-700 dark:text-slate-300">{r.remark}</p>
                    {r.is_internal_only && (
                      <span className="inline-block text-[10px] font-semibold text-amber-600">
                        🔒 Internal Department Note
                      </span>
                    )}
                  </div>
                ))
              )}
            </div>

            {/* Post Remark */}
            <form onSubmit={handleRemarkSubmit} className="pt-2 flex flex-col gap-2">
              <textarea
                rows={2}
                value={remarkText}
                onChange={(e) => setRemarkText(e.target.value)}
                placeholder="Add a remark or update note..."
                className="w-full p-2.5 text-xs rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <div className="flex items-center justify-between">
                {isStaff && (
                  <label className="flex items-center gap-1.5 text-xs text-slate-500 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isInternal}
                      onChange={(e) => setIsInternal(e.target.checked)}
                      className="rounded"
                    />
                    <span>Internal department only (Hidden from citizen)</span>
                  </label>
                )}
                <button
                  type="submit"
                  disabled={submittingRemark || !remarkText.trim()}
                  className="ml-auto px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>Post Remark</span>
                </button>
              </div>
            </form>
          </div>
        </div>

        {/* Right 1 Col: AI Details, Staff Controls, Feedback */}
        <div className="space-y-6">
          {/* AI Naive Bayes Classification Diagnostics */}
          <div className="bg-white dark:bg-[#111827] rounded-xl border border-blue-200 dark:border-blue-900/60 p-5 shadow-sm space-y-4">
            <div className="flex items-center gap-2">
              <Brain className="w-5 h-5 text-blue-600" />
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Naive Bayes AI Diagnostics
              </h2>
            </div>

            <div className="space-y-3 text-xs">
              <div className="p-3 bg-blue-50/60 dark:bg-blue-950/30 rounded-xl space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-slate-500">Predicted Class:</span>
                  <span className="font-bold text-slate-900 dark:text-white">{data.predicted_category}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Target Department:</span>
                  <span className="font-semibold text-blue-600">{data.department_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Classification Confidence:</span>
                  <span className="font-bold text-emerald-600">
                    {(data.ml_confidence * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Model Artifact Version:</span>
                  <span className="font-mono text-slate-700 dark:text-slate-300">{data.ml_model_version}</span>
                </div>
              </div>

              {/* Class Probability Distribution */}
              {data.ml_probabilities && data.ml_probabilities.length > 0 && (
                <div>
                  <div className="font-semibold text-slate-600 dark:text-slate-400 mb-2">
                    Top Posterior Probabilities
                  </div>
                  <div className="space-y-2">
                    {data.ml_probabilities.map((item: any, i: number) => (
                      <div key={i} className="space-y-1">
                        <div className="flex justify-between text-[11px]">
                          <span className="truncate pr-2">{item.category}</span>
                          <span className="font-mono text-slate-500">{(item.probability * 100).toFixed(1)}%</span>
                        </div>
                        <div className="w-full bg-slate-100 dark:bg-slate-800 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="bg-blue-600 h-full rounded-full"
                            style={{ width: `${Math.min(100, item.probability * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Government Staff Actions Card */}
          {isStaff && (
            <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">
                Staff Resolution Controls
              </h2>

              <form onSubmit={handleStatusUpdate} className="space-y-3 text-xs">
                <div>
                  <label className="block text-slate-500 mb-1 font-semibold">Change Lifecycle Status</label>
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value)}
                    className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                  >
                    <option value="Submitted">Submitted</option>
                    <option value="AI Classified">AI Classified</option>
                    <option value="Assigned">Assigned to Officer</option>
                    <option value="Under Investigation">Under Investigation</option>
                    <option value="In Progress">In Progress (Field Work)</option>
                    <option value="Resolved">Mark as Resolved</option>
                    <option value="Rejected">Reject with Reason</option>
                  </select>
                </div>

                <div>
                  <label className="block text-slate-500 mb-1 font-semibold">Action Remarks / Evidence Details</label>
                  <textarea
                    rows={2}
                    value={statusComment}
                    onChange={(e) => setStatusComment(e.target.value)}
                    placeholder="Provide details on action taken or reason for status change..."
                    className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                  />
                </div>

                <button
                  type="submit"
                  className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg text-xs transition"
                >
                  Update Grievance Status
                </button>
              </form>
            </div>
          )}

          {/* Citizen Resolution Feedback */}
          {user?.role === 'citizen' && data.status === 'Resolved' && (
            <div className="bg-white dark:bg-[#111827] rounded-xl border border-emerald-200 dark:border-emerald-900/60 p-5 shadow-sm space-y-4">
              <div className="flex items-center gap-2 text-emerald-600">
                <CheckCircle2 className="w-5 h-5" />
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                  Citizen Resolution Feedback
                </h2>
              </div>

              {data.feedback ? (
                <div className="p-3 bg-emerald-50/50 dark:bg-emerald-950/20 rounded-xl text-xs space-y-2">
                  <div className="flex items-center gap-1 text-amber-500">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <Star
                        key={star}
                        className={`w-4 h-4 ${star <= data.feedback.rating ? 'fill-amber-400' : 'text-slate-300'}`}
                      />
                    ))}
                    <span className="font-bold ml-1 text-slate-700 dark:text-slate-300">{data.feedback.rating} / 5</span>
                  </div>
                  <p className="text-slate-600 dark:text-slate-400 italic">"{data.feedback.comments}"</p>
                  <span className="text-[10px] text-slate-400 block">
                    Submitted on {new Date(data.feedback.created_at).toLocaleDateString()}
                  </span>
                </div>
              ) : (
                <form onSubmit={handleFeedbackSubmit} className="space-y-3 text-xs">
                  <div>
                    <label className="block text-slate-500 mb-1 font-semibold">Satisfaction Rating (1-5)</label>
                    <div className="flex gap-2">
                      {[1, 2, 3, 4, 5].map((s) => (
                        <button
                          key={s}
                          type="button"
                          onClick={() => setRating(s)}
                          className={`w-8 h-8 rounded-lg font-bold flex items-center justify-center border transition ${
                            rating === s
                              ? 'bg-amber-400 text-white border-amber-400'
                              : 'bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'
                          }`}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="block text-slate-500 mb-1 font-semibold">Feedback Comments</label>
                    <textarea
                      rows={2}
                      value={feedbackComment}
                      onChange={(e) => setFeedbackComment(e.target.value)}
                      placeholder="Was the problem genuinely resolved on ground?"
                      className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                    />
                  </div>

                  <label className="flex items-center gap-2 text-slate-600 dark:text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={requestReopen}
                      onChange={(e) => setRequestReopen(e.target.checked)}
                      className="rounded"
                    />
                    <span>Issue persists! Request to reopen complaint.</span>
                  </label>

                  <button
                    type="submit"
                    disabled={submittingFeedback}
                    className="w-full py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-lg text-xs transition"
                  >
                    Submit Resolution Feedback
                  </button>
                </form>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
