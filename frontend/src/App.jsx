import { Link, Routes, Route } from 'react-router-dom'
import HomePage from './pages/HomePage.jsx'
import RegisterPage from './pages/RegisterPage.jsx'
import VerifyPage from './pages/VerifyPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import ChangePasswordPage from './pages/ChangePasswordPage.jsx'
import ForgotPasswordPage from './pages/ForgotPasswordPage.jsx'
import ResetPasswordPage from './pages/ResetPasswordPage.jsx'
import MagicLinkRequestPage from './pages/MagicLinkRequestPage.jsx'
import MagicLoginPage from './pages/MagicLoginPage.jsx'
import DrivePage from './pages/DrivePage.jsx'
import NotificationsPage from './pages/NotificationsPage.jsx'
import QuotaPage from './pages/QuotaPage.jsx'
import AdminPage from './pages/AdminPage.jsx'

function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1 className="app-title">
          <Link to="/">Google Drive Reference</Link>
        </h1>
      </header>
      <main className="app-content">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/verify" element={<VerifyPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/change-password" element={<ChangePasswordPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/magic-link" element={<MagicLinkRequestPage />} />
          <Route path="/magic-login" element={<MagicLoginPage />} />
          <Route path="/drive" element={<DrivePage />} />
          <Route path="/drive/:folderId" element={<DrivePage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/quota" element={<QuotaPage />} />
          <Route path="/admin" element={<AdminPage />} />
        </Routes>
      </main>
    </div>
  )
}

export default App