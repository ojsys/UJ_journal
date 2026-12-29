import { createBrowserRouter, Navigate } from 'react-router'
import AdminLayout from './admin/AdminLayout'
import JournalsPage from './admin/pages/Journals'
import JournalContentPage from './admin/pages/JournalContent'
import IssuesPage from './admin/pages/Issues'
import UsersPage from './admin/pages/Users'
import Pending from './admin/pages/Pending'
import DashboardPage from './admin/pages/Dashboard'
import BoardPage from './admin/pages/Board'
import ReviewersPage from './admin/pages/Reviewers'
import EmailsPage from './admin/pages/Emails'
import FeesPage from './admin/pages/Fees'
import SitePagesPage from './admin/pages/SitePages'
import SettingsPage from './admin/pages/Settings'
import ArticlesPage from './admin/pages/Articles'
import SubmissionsPage from './admin/pages/Submissions'
import SubmissionDetailPage from './admin/pages/SubmissionDetail'

// The React app owns /console/* today. Public, author and reviewer areas are
// added here as they are rebuilt, and Django routes their paths to the shell.
export const router = createBrowserRouter([
  {
    path: '/console',
    element: <AdminLayout />,
    children: [
      { index: true, element: <Navigate to="dashboard" replace /> },
      { path: 'dashboard', element: <DashboardPage /> },
      { path: 'journals', element: <JournalsPage /> },
      { path: 'journals/:id', element: <JournalContentPage /> },
      { path: 'issues', element: <IssuesPage /> },
      { path: 'articles', element: <ArticlesPage /> },
      { path: 'submissions', element: <SubmissionsPage /> },
      { path: 'submissions/:id', element: <SubmissionDetailPage /> },
      { path: 'reviewers', element: <ReviewersPage /> },
      { path: 'board', element: <BoardPage /> },
      { path: 'users', element: <UsersPage /> },
      { path: 'emails', element: <EmailsPage /> },
      { path: 'fees', element: <FeesPage /> },
      { path: 'pages', element: <SitePagesPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: '*', element: <Pending title="Page not found" /> },
    ],
  },
  { path: '*', element: <Navigate to="/console" replace /> },
])
