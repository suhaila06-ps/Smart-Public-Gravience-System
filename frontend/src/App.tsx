import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { NotificationProvider } from './context/NotificationContext';
import { Layout } from './components/Layout';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { CitizenDashboard } from './pages/CitizenDashboard';
import { SubmitGrievance } from './pages/SubmitGrievance';
import { GrievanceList } from './pages/GrievanceList';
import { GrievanceDetail } from './pages/GrievanceDetail';
import { AdminDashboard } from './pages/AdminDashboard';
import { MLTraining } from './pages/MLTraining';
import { Departments } from './pages/Departments';
import { Officers } from './pages/Officers';
import { GeoMap } from './pages/GeoMap';
import { Reports } from './pages/Reports';
import { AuditLogs } from './pages/AuditLogs';
import { SettingsPage } from './pages/SettingsPage';

// Protected Route wrapper with role validation
const ProtectedRoute: React.FC<{
  children: React.ReactNode;
  allowedRoles?: string[];
}> = ({ children, allowedRoles }) => {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-[#0b0f19] text-xs text-slate-500">
        Loading session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    if (user.role === 'citizen') {
      return <Navigate to="/citizen/dashboard" replace />;
    } else {
      return <Navigate to="/admin/dashboard" replace />;
    }
  }

  return <>{children}</>;
};

// Root index redirect based on user role
const RootRedirect: React.FC = () => {
  const { user, isLoading } = useAuth();
  if (isLoading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return user.role === 'citizen' ? (
    <Navigate to="/citizen/dashboard" replace />
  ) : (
    <Navigate to="/admin/dashboard" replace />
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <NotificationProvider>
          <BrowserRouter>
            <Routes>
              {/* Public Auth Routes */}
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />

              {/* Protected Citizen Routes */}
              <Route
                path="/citizen/dashboard"
                element={
                  <ProtectedRoute allowedRoles={['citizen']}>
                    <Layout>
                      <CitizenDashboard />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/citizen/submit"
                element={
                  <ProtectedRoute allowedRoles={['citizen']}>
                    <Layout>
                      <SubmitGrievance />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/citizen/grievances"
                element={
                  <ProtectedRoute allowedRoles={['citizen']}>
                    <Layout>
                      <GrievanceList isCitizenView={true} />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/citizen/grievance/:id"
                element={
                  <ProtectedRoute allowedRoles={['citizen']}>
                    <Layout>
                      <GrievanceDetail />
                    </Layout>
                  </ProtectedRoute>
                }
              />

              {/* Protected Government Staff & Admin Routes */}
              <Route
                path="/admin/dashboard"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin', 'officer']}>
                    <Layout>
                      <AdminDashboard />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/grievances"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin', 'officer']}>
                    <Layout>
                      <GrievanceList isCitizenView={false} />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/grievance/:id"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin', 'officer']}>
                    <Layout>
                      <GrievanceDetail />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/ml-training"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <Layout>
                      <MLTraining />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/departments"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <Layout>
                      <Departments />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/officers"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin']}>
                    <Layout>
                      <Officers />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/geo-map"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin']}>
                    <Layout>
                      <GeoMap />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/reports"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'dept_admin']}>
                    <Layout>
                      <Reports />
                    </Layout>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/audit-logs"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <Layout>
                      <AuditLogs />
                    </Layout>
                  </ProtectedRoute>
                }
              />

              {/* Settings for all logged-in roles */}
              <Route
                path="/settings"
                element={
                  <ProtectedRoute>
                    <Layout>
                      <SettingsPage />
                    </Layout>
                  </ProtectedRoute>
                }
              />

              {/* Root Fallback */}
              <Route path="/" element={<RootRedirect />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </NotificationProvider>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
