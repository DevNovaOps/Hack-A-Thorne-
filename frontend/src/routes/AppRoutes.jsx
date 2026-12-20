import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedRoute from './ProtectedRoute';
import LoadingAnimation from '../common/components/LoadingAnimation/LoadingAnimation';

const LandingPage = lazy(() => import('../pages/landing/LandingPage.jsx'));
const Features = lazy(() => import('../pages/features/Features.jsx'));
const HowItWorks = lazy(() => import('../pages/how-it-works/HowItWorks.jsx'));
const Modules = lazy(() => import('../pages/modules/Modules.jsx'));
const Login = lazy(() => import('../pages/login/Login.jsx'));
const ForgotPassword = lazy(() => import('../pages/forgot-password/ForgotPassword.jsx'));
const ResetPassword = lazy(() => import('../pages/reset-password/ResetPassword.jsx'));
const Dashboard = lazy(() => import('../pages/dashboard/Dashboard.jsx'));
const NewScreening = lazy(() => import('../pages/new-screening/NewScreening.jsx'));
const DocumentPreview = lazy(() => import('../pages/document-preview/DocumentPreview.jsx'));
const OCRResults = lazy(() => import('../pages/ocr-results/OCRResults.jsx'));
const DocumentValidation = lazy(() => import('../pages/document-validation/DocumentValidation.jsx'));
const TamperingDetection = lazy(() => import('../pages/tampering-detection/TamperingDetection.jsx'));
const FaceVerification = lazy(() => import('../pages/face-verification/FaceVerification.jsx'));
const RiskAssessment = lazy(() => import('../pages/risk-assessment/RiskAssessment.jsx'));
const ScreeningReport = lazy(() => import('../pages/screening-report/ScreeningReport.jsx'));
const ScreeningHistory = lazy(() => import('../pages/screening-history/ScreeningHistory.jsx'));
const Cases = lazy(() => import('../pages/cases/Cases.jsx'));
const CaseDetails = lazy(() => import('../pages/case-details/CaseDetails.jsx'));
const Analytics = lazy(() => import('../pages/analytics/Analytics.jsx'));
const Watchlist = lazy(() => import('../pages/watchlist/Watchlist.jsx'));
const Profile = lazy(() => import('../pages/profile/Profile.jsx'));

export default function AppRoutes() {
  return (
    <Suspense
      fallback={
        <div style={{ minHeight: '100dvh', display: 'grid', placeItems: 'center' }}>
          <LoadingAnimation label="Loading VeriShield AI..." />
        </div>
      }
    >
      <Routes>
        {/* Public & Auth Routes */}
        <Route path="/" element={<LandingPage />} />
        <Route path="/features" element={<Features />} />
        <Route path="/how-it-works" element={<HowItWorks />} />
        <Route path="/modules" element={<Modules />} />
        <Route path="/login" element={<Login key="signin" initialMode="signin" />} />
        <Route path="/signup" element={<Login key="signup" initialMode="signup" />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />

        {/* Protected Officer Workspace Routes */}
        <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
        <Route path="/screening/new" element={<ProtectedRoute><NewScreening /></ProtectedRoute>} />
        <Route path="/screening/preview" element={<ProtectedRoute><DocumentPreview /></ProtectedRoute>} />
        <Route path="/screening/ocr" element={<ProtectedRoute><OCRResults /></ProtectedRoute>} />
        <Route path="/screening/validation" element={<ProtectedRoute><DocumentValidation /></ProtectedRoute>} />
        <Route path="/screening/tampering" element={<ProtectedRoute><TamperingDetection /></ProtectedRoute>} />
        <Route path="/screening/face-verification" element={<ProtectedRoute><FaceVerification /></ProtectedRoute>} />
        <Route path="/screening/risk-assessment" element={<ProtectedRoute><RiskAssessment /></ProtectedRoute>} />
        <Route path="/screening/report" element={<ProtectedRoute><ScreeningReport /></ProtectedRoute>} />
        <Route path="/history" element={<ProtectedRoute><ScreeningHistory /></ProtectedRoute>} />
        <Route path="/cases" element={<ProtectedRoute><Cases /></ProtectedRoute>} />
        <Route path="/cases/:id" element={<ProtectedRoute><CaseDetails /></ProtectedRoute>} />
        <Route path="/analytics" element={<ProtectedRoute><Analytics /></ProtectedRoute>} />
        <Route path="/watchlist" element={<ProtectedRoute><Watchlist /></ProtectedRoute>} />
        <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />

        {/* Catch-all fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
