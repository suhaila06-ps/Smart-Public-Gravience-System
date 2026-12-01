import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  FileText,
  Clock,
  TrendingUp,
  CheckCircle2,
  AlertTriangle,
  Flame,
  Building,
  RotateCcw,
  Sparkles,
  BrainCircuit
} from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar
} from 'recharts';

const COLORS = [
  '#2563eb', '#16a34a', '#ea580c', '#dc2626', '#8b5cf6', '#06b6d4',
  '#eab308', '#ec4899', '#14b8a6', '#f97316', '#6366f1', '#84cc16'
];

const PRIORITY_COLORS: Record<string, string> = {
  Critical: '#dc2626',
  High: '#ea580c',
  Medium: '#2563eb',
  Low: '#16a34a'
};

export const AdminDashboard: React.FC = () => {
  const { token, user } = useAuth();

  const [kpis, setKpis] = useState<any>({
    total: 0,
    pending: 0,
    in_progress: 0,
    resolved: 0,
    critical: 0,
    overdue: 0,
    resolution_rate: 0,
    avg_resolution_hours: 0
  });

  const [trends, setTrends] = useState<any[]>([]);
  const [categories, setCategories] = useState<any[]>([]);
  const [deptPerf, setDeptPerf] = useState<any[]>([]);
  const [priorities, setPriorities] = useState<any[]>([]);
  const [mlStatus, setMlStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  // Filters
  const [trendRange, setTrendRange] = useState('daily');
  const [selectedDept, setSelectedDept] = useState<string>('');

  const fetchDashboardData = async () => {
    if (!token) return;
    setLoading(true);
    try {
      const deptQuery = selectedDept ? `?department_id=${selectedDept}` : '';

      const [kpiRes, trendRes, catRes, deptRes, prioRes, mlRes] = await Promise.all([
        fetch(`/api/analytics/kpis${deptQuery}`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`/api/analytics/trends?range_type=${trendRange}${selectedDept ? `&department_id=${selectedDept}` : ''}`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`/api/analytics/category-distribution${deptQuery}`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch('/api/analytics/department-performance', { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`/api/analytics/priority-distribution${deptQuery}`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch('/api/ml/status', { headers: { Authorization: `Bearer ${token}` } }),
      ]);

      if (kpiRes.ok) setKpis(await kpiRes.json());
      if (trendRes.ok) setTrends(await trendRes.json());
      if (catRes.ok) setCategories(await catRes.json());
      if (deptRes.ok) setDeptPerf(await deptRes.json());
      if (prioRes.ok) setPriorities(await prioRes.json());
      if (mlRes.ok) setMlStatus(await mlRes.json());
    } catch (e) {
      console.error('Error fetching analytics:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();
  }, [trendRange, selectedDept, token]);

  const handleInjectDemo = async () => {
    try {
      const res = await fetch('/api/admin/inject-demo-data', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        fetchDashboardData();
      }
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Executive Grievance & ML Intelligence Dashboard
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Real-time public grievance monitoring, departmental SLAs, and automated Naive Bayes classification metrics.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {user?.role === 'admin' && (
            <button
              onClick={handleInjectDemo}
              className="px-3 py-1.5 bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 text-blue-600 dark:text-blue-300 rounded-lg text-xs font-semibold hover:bg-blue-100 transition flex items-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Sync Dataset Grievances (240)</span>
            </button>
          )}

          <button
            onClick={fetchDashboardData}
            className="p-2 bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 rounded-lg hover:bg-slate-200"
            title="Refresh Live Data"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* ML Model & Dataset Intelligence Summary */}
      {!mlStatus?.is_trained ? (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 flex items-center gap-3">
          <BrainCircuit className="w-5 h-5 flex-shrink-0" />
          <div>
            <div className="text-sm font-bold">Real-data evaluation pending.</div>
            <div className="text-xs opacity-90">
              Place Janaagraha&apos;s I Change My City CSV locally and run the real-data evaluation pipeline to populate model metrics.
            </div>
          </div>
        </div>
      ) : (
        <div className="p-4 rounded-xl bg-gradient-to-r from-slate-900 via-blue-950 to-indigo-950 text-white border border-blue-800/60 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-lg bg-blue-500/20 border border-blue-400/30">
              <BrainCircuit className="w-5 h-5 text-blue-300" />
            </div>
            <div>
              <div className="text-xs font-semibold text-blue-300 uppercase tracking-wider">
                Active Naive Bayes Pipeline ({mlStatus.current_version})
              </div>
              <div className="text-sm font-bold mt-0.5">
                {mlStatus.metrics?.dataset_name || 'Real Civic Complaints'} &bull; {(mlStatus.metrics?.train_samples || 0) + (mlStatus.metrics?.test_samples || 0)} split rows across {mlStatus.classes?.length || 0} categories
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
            <div className="px-3 py-1.5 rounded-lg bg-white/10">
              <div className="text-[10px] text-blue-200 uppercase">Training Accuracy</div>
              <div className="text-sm font-bold text-emerald-300">
                {((mlStatus.metrics?.train_accuracy ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-blue-200/80">
                {mlStatus.metrics?.train_correct ?? 0} / {mlStatus.metrics?.train_samples ?? 0}
              </div>
            </div>
            <div className="px-3 py-1.5 rounded-lg bg-white/10">
              <div className="text-[10px] text-blue-200 uppercase">Training Error Rate</div>
              <div className="text-sm font-bold text-rose-300">
                {((mlStatus.metrics?.train_error_rate ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-blue-200/80">
                {mlStatus.metrics?.train_errors ?? 0} / {mlStatus.metrics?.train_samples ?? 0}
              </div>
            </div>
            <div className="px-3 py-1.5 rounded-lg bg-white/10">
              <div className="text-[10px] text-blue-200 uppercase">Test Accuracy</div>
              <div className="text-sm font-bold text-emerald-300">
                {((mlStatus.metrics?.accuracy ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-blue-200/80">
                {mlStatus.metrics?.test_correct ?? ((mlStatus.metrics?.test_samples ?? 0) - (mlStatus.metrics?.misclassified_samples ?? 0))} / {mlStatus.metrics?.test_samples ?? 0}
              </div>
            </div>
            <div className="px-3 py-1.5 rounded-lg bg-white/10">
              <div className="text-[10px] text-blue-200 uppercase">Test Error Rate</div>
              <div className="text-sm font-bold text-rose-300">
                {((mlStatus.metrics?.error_rate ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-blue-200/80">
                {mlStatus.metrics?.misclassified_samples ?? 0} / {mlStatus.metrics?.test_samples ?? 0}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 8 Core KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Total Grievances</span>
            <FileText className="w-4 h-4 text-blue-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{kpis.total}</div>
          <div className="text-[10px] text-slate-400 mt-1">Live database count</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Pending Review</span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-amber-500 mt-1">{kpis.pending}</div>
          <div className="text-[10px] text-slate-400 mt-1">Submitted / Classified</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>In Progress</span>
            <TrendingUp className="w-4 h-4 text-blue-600" />
          </div>
          <div className="text-2xl font-bold text-blue-600 mt-1">{kpis.in_progress}</div>
          <div className="text-[10px] text-slate-400 mt-1">On-ground inspection</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Resolved</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-emerald-600 mt-1">{kpis.resolved}</div>
          <div className="text-[10px] text-emerald-600/80 mt-1">{kpis.resolution_rate}% Resolution Rate</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Critical Priority</span>
            <Flame className="w-4 h-4 text-red-600" />
          </div>
          <div className="text-2xl font-bold text-red-600 mt-1">{kpis.critical}</div>
          <div className="text-[10px] text-slate-400 mt-1">Emergency 24hr SLA</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Overdue Breaches</span>
            <AlertTriangle className="w-4 h-4 text-red-500" />
          </div>
          <div className="text-2xl font-bold text-red-500 mt-1">{kpis.overdue}</div>
          <div className="text-[10px] text-slate-400 mt-1">Exceeded target SLA</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Resolution Rate</span>
            <TrendingUp className="w-4 h-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{kpis.resolution_rate}%</div>
          <div className="text-[10px] text-slate-400 mt-1">Resolved vs Total</div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex justify-between items-center text-xs text-slate-500 font-medium">
            <span>Avg Resolution Time</span>
            <Clock className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
            {kpis.avg_resolution_hours} <span className="text-xs font-normal text-slate-500">hrs</span>
          </div>
          <div className="text-[10px] text-slate-400 mt-1">Turnaround average</div>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Grievance Inflow Trend */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">Grievance Submission Trends</h2>
              <p className="text-[11px] text-slate-400">Total lodged vs resolved over time</p>
            </div>
            <div className="flex gap-1 text-[11px]">
              {['daily', 'weekly', 'monthly'].map((r) => (
                <button
                  key={r}
                  onClick={() => setTrendRange(r)}
                  className={`px-2.5 py-1 rounded-lg capitalize font-medium transition ${trendRange === r
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                    }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trends}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: '#1e293b', borderRadius: '8px', color: '#fff', fontSize: '11px' }} />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line type="monotone" dataKey="total" name="Total Inflow" stroke="#2563eb" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="resolved" name="Resolved" stroke="#16a34a" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Category Distribution */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">Category Distribution</h2>
            <p className="text-[11px] text-slate-400">Breakdown of complaints classified by Naive Bayes</p>
          </div>

          <div className="h-64 flex items-center justify-center">
            {categories.length === 0 ? (
              <div className="text-xs text-slate-400">No category data recorded yet</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={categories}
                    dataKey="count"
                    nameKey="category"
                    cx="50%"
                    cy="50%"
                    label={(entry: any) => `${(entry.category || '').substring(0, 10)} (${((entry.percent || 0) * 100).toFixed(0)}%)`}
                  >
                    {categories.map((_, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ backgroundColor: '#1e293b', borderRadius: '8px', color: '#fff', fontSize: '11px' }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Chart 3: Department-wise Grievances */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">Department Workload & Resolution Performance</h2>
            <p className="text-[11px] text-slate-400">Total assigned, pending, resolved, and overdue complaints by department</p>
          </div>

          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={deptPerf}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: '#1e293b', borderRadius: '8px', color: '#fff', fontSize: '11px' }} />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="total" name="Total Complaints" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="resolved" name="Resolved" fill="#16a34a" radius={[4, 4, 0, 0]} />
                <Bar dataKey="pending" name="Pending" fill="#ea580c" radius={[4, 4, 0, 0]} />
                <Bar dataKey="overdue" name="Overdue" fill="#dc2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 4: Priority Distribution */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">Priority & Urgency Distribution</h2>
            <p className="text-[11px] text-slate-400">Complaints categorized by automated SLA urgency level</p>
          </div>

          <div className="h-72">
            {priorities.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No priority data recorded yet
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={priorities}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                  <XAxis dataKey="priority" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#1e293b', borderRadius: '8px', color: '#fff', fontSize: '11px' }} />
                  <Bar dataKey="count" name="Grievances" radius={[6, 6, 0, 0]}>
                    {priorities.map((entry, idx) => (
                      <Cell key={`prio-${idx}`} fill={PRIORITY_COLORS[entry.priority] || '#2563eb'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
