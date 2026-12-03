import { createBrowserRouter } from 'react-router'
import SiteLayout from './SiteLayout'
import HomePage from './pages/Home'
import JournalsPage from './pages/Journals'
import JournalLayout from './pages/JournalLayout'
import JournalHomePage from './pages/JournalHome'
import BoardPage from './pages/Board'
import IssuesPage from './pages/Issues'
import IssuePage from './pages/Issue'
import PolicyPage from './pages/Policy'
import ArticlePage from './pages/Article'
import SearchPage from './pages/Search'
import ArchivesPage from './pages/Archives'
import NotFound from './pages/NotFound'
import { LoginPage, PasswordResetConfirmPage, PasswordResetPage, RegisterPage } from './account/Auth'
import DashboardPage, { MyReviewsPage, MySubmissionsPage } from './account/Dashboard'
import NewSubmissionPage from './account/NewSubmission'
import AuthorSubmissionPage from './account/AuthorSubmission'
import ReviewPage, { GuestHomePage } from './account/Review'
import ApplyPage from './account/Apply'
import ProfilePage from './account/Profile'
import { RequireUser } from './account/parts'

// Same paths as the old Django pages, so existing links and search results still work.
export const router = createBrowserRouter([
  {
    element: <SiteLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/journals', element: <JournalsPage /> },
      {
        path: '/journals/:slug', element: <JournalLayout />,
        children: [
          { index: true, element: <JournalHomePage /> },
          { path: 'editorial-board', element: <BoardPage /> },
          { path: 'issues', element: <IssuesPage /> },
          { path: 'issues/:id', element: <IssuePage /> },
          { path: 'p/:page', element: <PolicyPage /> },
        ],
      },
      { path: '/articles', element: <SearchPage /> },
      { path: '/articles/search', element: <SearchPage /> },
      { path: '/articles/:id', element: <ArticlePage /> },
      { path: '/archives', element: <ArchivesPage /> },
      // accounts
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/password-reset', element: <PasswordResetPage /> },
      { path: '/password-reset/done', element: <PasswordResetPage /> },
      { path: '/password-reset-confirm/:uid/:token', element: <PasswordResetConfirmPage /> },
      { path: '/password-reset-complete', element: <PasswordResetConfirmPage /> },
      { path: '/profile', element: <RequireUser><ProfilePage /></RequireUser> },
      // authors
      { path: '/dashboard/*', element: <RequireUser><DashboardPage /></RequireUser> },
      { path: '/submissions', element: <RequireUser><MySubmissionsPage /></RequireUser> },
      { path: '/submissions/new', element: <RequireUser><NewSubmissionPage /></RequireUser> },
      { path: '/submissions/:id/*', element: <RequireUser><AuthorSubmissionPage /></RequireUser> },
      // reviewers
      { path: '/my-assignments', element: <RequireUser><MyReviewsPage /></RequireUser> },
      { path: '/assignments/:pk/work', element: <RequireUser><ReviewPage /></RequireUser> },
      { path: '/guest-review/:token', element: <GuestHomePage /> },
      { path: '/guest-review/:pk/:access/*', element: <ReviewPage guest /> },
      { path: '/reviewers/apply/*', element: <ApplyPage /> },
      { path: '*', element: <NotFound /> },
    ],
  },
])
