import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  FileText,
  Clock,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  TrendingUp,
  ShieldCheck,
  Building
} from 'lucide-react';

export const CitizenDashboard: React.FC = () => {
  const { user, token } = useAuth();
  const [grievances, setGrievances] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchGrievances = async () => {
      if (!token) return;
      try {
        const res = await fetch('/api/grievances?limit=5', {
          headers: { Authorization: `Bearer ${token}` }
        });
        if (res.ok) {
          const data = await res.json();
          setGrievances(data.items || []);
        }
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchGrievances();
  }, [token]);

  const total = grievances.length;
  const pending = grievances.filter(g => ['Submitted', 'AI Classified', 'Assigned'].includes(g.status)).length;
  const inProgress = grievances.filter(g => ['Under Investigation', 'In Progress'].includes(g.status)).length;
  const resolved = grievances.filter(g => g.status === 'Resolved').length;

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="p-6 rounded-2xl bg-gradient-to-r from-blue-900 to-indigo-900 text-white shadow-lg relative overflow-hidden">
        <div className="relative z-10">
          <div className="text-xs uppercase tracking-widest font-semibold text-blue-300 mb-1">
            Official Citizen Grievance Portal
          </div>
          <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight">
            Welcome back, {user?.full_name}
          </h1>
          <p className="text-sm text-blue-100 max-w-xl mt-1">
            Submit civic complaints and track automatic AI department routing, SLA deadlines, and on-ground resolutions in real time.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link
              to="/citizen/submit"
              className="px-4 py-2 bg-blue-500 hover:bg-blue-600 font-semibold text-xs rounded-xl shadow transition flex items-center gap-2"
            >
              <span>+ Lodge New Grievance</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              to="/citizen/grievances"
              className="px-4 py-2 bg-white/10 hover:bg-white/20 font-semibold text-xs rounded-xl backdrop-blur transition"
            >
              View Grievance History
            </Link>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Total Lodged</div>
            <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{total}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 dark:bg-blue-950/40 text-blue-600">
            <FileText className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Pending Review</div>
            <div className="text-2xl font-bold text-amber-500 mt-1">{pending}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 text-amber-500">
            <Clock className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">In Progress</div>
            <div className="text-2xl font-bold text-blue-600 mt-1">{inProgress}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 dark:bg-blue-950/40 text-blue-600">
            <TrendingUp className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Resolved</div>
            <div className="text-2xl font-bold text-emerald-600 mt-1">{resolved}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Recent Grievances List */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">Recent Grievance Submissions</h2>
            <p className="text-xs text-slate-500">Track latest status and AI department assignments</p>
          </div>
          <Link to="/citizen/grievances" className="text-xs font-semibold text-blue-600 hover:underline">
            View All →
          </Link>
        </div>

        {loading ? (
          <div className="py-8 text-center text-xs text-slate-500">Loading grievances...</div>
        ) : grievances.length === 0 ? (
          <div className="py-8 text-center">
            <AlertCircle className="w-8 h-8 text-slate-400 mx-auto mb-2" />
            <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">No grievances lodged yet</p>
            <p className="text-xs text-slate-500 mt-0.5">Report any civil or municipal issue to have it resolved promptly.</p>
            <Link
              to="/citizen/submit"
              className="inline-block mt-3 px-4 py-2 bg-blue-600 text-white rounded-lg text-xs font-semibold"
            >
              Lodge First Grievance
            </Link>
          </div>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {grievances.map((g) => (
              <div key={g.id} className="py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-xs font-bold text-blue-600 dark:text-blue-400">
                      {g.tracking_id}
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded-full font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                      {g.category}
                    </span>
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full font-semibold ${
                        g.priority === 'Critical'
                          ? 'bg-red-100 text-red-700 dark:bg-red-950/40 dark:text-red-400'
                          : g.priority === 'High'
                          ? 'bg-orange-100 text-orange-700 dark:bg-orange-950/40 dark:text-orange-400'
                          : 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400'
                      }`}
                    >
                      {g.priority}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white line-clamp-1">
                    {g.title}
                  </h3>
                  <div className="flex items-center gap-3 text-xs text-slate-500 mt-1">
                    <span className="flex items-center gap-1">
                      <Building className="w-3.5 h-3.5" />
                      {g.department_name}
                    </span>
                    <span>•</span>
                    <span>{g.district}, {g.city}</span>
                    <span>•</span>
                    <span>{new Date(g.created_at).toLocaleDateString()}</span>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span
                    className={`text-xs px-2.5 py-1 rounded-lg font-semibold ${
                      g.status === 'Resolved'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400'
                        : g.status === 'In Progress' || g.status === 'Under Investigation'
                        ? 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400'
                        : 'bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400'
                    }`}
                  >
                    {g.status}
                  </span>
                  <Link
                    to={`/citizen/grievance/${g.id}`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-blue-600 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
                  >
                    <ArrowRight className="w-4 h-4" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
