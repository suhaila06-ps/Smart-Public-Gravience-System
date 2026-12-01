import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { FileText, Download, FileSpreadsheet } from 'lucide-react';

export const Reports: React.FC = () => {
  const { token } = useAuth();
  const [format, setFormat] = useState('pdf');
  const [status, setStatus] = useState('All');
  const [category, setCategory] = useState('All');
  const [priority, setPriority] = useState('All');

  const handleDownload = () => {
    const params = new URLSearchParams({ format });
    if (status !== 'All') params.append('status', status);
    if (category !== 'All') params.append('category', category);
    if (priority !== 'All') params.append('priority', priority);

    // Trigger download
    const url = `/api/reports/download?${params.toString()}`;
    const a = document.createElement('a');
    a.href = url;
    a.setAttribute('download', '');
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <FileText className="w-6 h-6 text-blue-600" />
          <span>Official Reports & Data Exports</span>
        </h1>
        <p className="text-xs text-slate-500 mt-1">
          Export filtered live grievance data into executive PDF summaries, CSV files, or Excel spreadsheets.
        </p>
      </div>

      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-5">
        <h2 className="text-sm font-bold text-slate-900 dark:text-white uppercase tracking-wider">
          Configure Export Filters
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div>
            <label className="block text-slate-500 mb-1 font-semibold">Lifecycle Status</label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="All">All Statuses</option>
              <option value="Submitted">Submitted</option>
              <option value="Assigned">Assigned</option>
              <option value="In Progress">In Progress</option>
              <option value="Resolved">Resolved</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-500 mb-1 font-semibold">Priority Level</label>
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="All">All Priorities</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-500 mb-1 font-semibold">Export File Format</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 font-semibold text-blue-600"
            >
              <option value="pdf">Official PDF Executive Report</option>
              <option value="excel">Microsoft Excel Workbook (.xlsx)</option>
              <option value="csv">Comma-Separated Values (.csv)</option>
            </select>
          </div>
        </div>

        <div className="pt-3 border-t border-slate-100 dark:border-slate-800">
          <button
            onClick={handleDownload}
            className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-md transition flex items-center gap-2"
          >
            <Download className="w-4 h-4" />
            <span>Generate & Download {format.toUpperCase()} Report</span>
          </button>
        </div>
      </div>
    </div>
  );
};
