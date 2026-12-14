import { ReportsPage } from '@/pages/ReportsPage'
import { Navigate, Route, Routes } from 'react-router'
import { AppLayout } from '@/components/layout/AppLayout'
import { AuthPage } from '@/features/auth/AuthPage'
import { ForgotPasswordPage } from '@/features/auth/ForgotPasswordPage'
import { ResetPasswordPage } from '@/features/auth/ResetPasswordPage'
import { ProfilePage } from '@/features/profile/ProfilePage'
import {
  AdminRoute,
  GuestRoute,
  ProtectedRoute,
} from '@/features/auth/RouteGuards'
import { UsersPage } from '@/features/users/UsersPage'
import { HomePage } from '@/pages/HomePage'
import { ProjectDetailPage } from '@/features/projects/ProjectDetailPage'
import { ProjectsPage } from '@/features/projects/ProjectsPage'
import { InviteAcceptPage } from '@/features/projects/InviteAcceptPage'
import { ProjectAdminRoute } from '@/features/projects/ProjectAdminRoute'
import { TaskDetailPage } from '@/features/tasks/TaskDetailPage'
import { NotificationsPage } from '@/features/notifications/NotificationsPage'

export default function App() {
  return (
    <Routes>
      <Route element={<GuestRoute />}>
        <Route path="/giris" element={<AuthPage />} />
        <Route path="/kayit" element={<AuthPage />} />
        <Route path="/sifremi-unuttum" element={<ForgotPasswordPage />} />
        <Route path="/sifre-yenile" element={<ResetPasswordPage />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="/projeler" element={<ProjectsPage />} />
          <Route
            path="/projeler/:projectId"
            element={<ProjectDetailPage />}
          />
          <Route path="/projeler/:projectId/:view" element={<ProjectDetailPage />} />
          <Route path="/davet/:token" element={<InviteAcceptPage />} />
          <Route path="/gorevler/:taskId" element={<TaskDetailPage />} />
          <Route path="/bildirimler" element={<NotificationsPage />} />
          <Route path="/profil" element={<ProfilePage />} />

          {/* #388: raporlar proje rolüne göre korunur */}
          <Route element={<ProjectAdminRoute />}>
            <Route path="/projeler/:projectId/raporlar" element={<ReportsPage />} />
          </Route>

          {/* Sistem rolü yalnızca Kullanıcılar sayfası için */}
          <Route element={<AdminRoute />}>
            <Route path="/kullanicilar" element={<UsersPage />} />
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
