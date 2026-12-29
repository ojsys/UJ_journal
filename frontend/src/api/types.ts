export type RoleCode = 'chief_editor' | 'editor' | 'managing_editor' | 'reviewer'

export interface Me {
  authenticated: boolean
  id?: number
  email?: string
  name?: string
  first_name?: string
  is_super_admin?: boolean
  journals?: { id: number; short_name: string; roles: RoleCode[] }[]
}

export interface Journal {
  id: number
  name: string
  slug: string
  abbreviation: string
  short_name: string
  tagline: string
  issn_print: string
  issn_online: string
  color: string
  is_active: boolean
  order: number
  volume_count: number
  issue_count: number
  article_count: number
}

export type IssueStatus = 'Draft' | 'Published'

export interface Issue {
  id: number
  journal: number
  volume: string
  number: string
  year: number
  title: string
  description: string
  published_date: string | null
  is_published: boolean
  target_date: string | null
  planned_articles: number | null
  label: string
  status: IssueStatus
  article_count: number
  ready_count: number
}

export interface Volume {
  volume: string
  year: number
  issues: Issue[]
}

export interface ArticleAuthor {
  id?: number
  name: string
  affiliation: string
  email: string
  is_corresponding: boolean
}

export type ArticleStatus = 'Published' | 'Ready' | 'Missing PDF' | 'Draft'

export interface Article {
  id: number
  issue: number | null
  title: string
  abstract: string
  keywords: string
  page_start: string
  page_end: string
  doi: string
  file_url: string | null
  has_pdf: boolean
  status: string
  display_status: ArticleStatus
  published_at: string | null
  authors: ArticleAuthor[]
  references: string
  proof: ProofState
}

export interface Proof {
  id: number; status: 'sent' | 'approved' | 'changes'; status_label: string; note: string; author_note: string
  sent_at: string; responded_at: string | null; url: string
}
export interface ProofState { can_send: boolean; latest: Proof | null }

export interface IssueDetail extends Issue {
  articles: Article[]
}

export interface UserRole {
  journal: number
  journal_short: string
  role: RoleCode
  role_label: string
}

export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
  name: string
  is_super_admin: boolean
  is_owner: boolean
  is_active: boolean
  status: 'Active' | 'Invited' | 'Deactivated'
  last_login: string | null
  date_joined: string
  roles: UserRole[]
}

export interface UserLite { id: number; name: string; email: string }

export interface RoleChoice { code: RoleCode; label: string; help: string }

export interface DashboardTask { kind: string; count: number; title: string; body: string; cta: string; href: string }
export interface Dashboard {
  greeting_name: string
  stats: {
    submissions: number; in_review: number; median_days_to_decision: number | null
    acceptance_rate: number | null; published: number; downloads: number
  }
  tasks: DashboardTask[]
  stages: { key: string; label: string; count: number }[]
  top: { id: number; title: string; journal: string; color: string; issue: string; views: number; downloads: number }[]
  next_issues: {
    id: number; journal_id: number; journal: string; color: string; label: string
    target_date: string | null; ready: number; planned: number; pct: number
  }[]
  activity: { text: string; when: string; href: string }[]
  payments: { received_this_month: number; pending: number }
}

export type BoardRole =
  'editor_in_chief' | 'managing_editor' | 'associate_editor' | 'member' | 'consultant' | 'advisory' | 'assistant'

export interface BoardMember {
  id: number
  journal: number
  board_role: BoardRole
  title: string
  name: string
  display_name: string
  initials: string
  position: string
  affiliation: string
  country: string
  orcid: string
  email: string
  bio: string
  photo_url: string | null
  user: number | null
  user_name: string | null
  user_email: string | null
  grants_role: string | null
  order: number
  is_active: boolean
}

export interface Board {
  can_edit: boolean
  groups: { role: BoardRole; label: string; members: BoardMember[] }[]
}

export interface JournalTag { id: number; short_name: string; color: string }

export interface Reviewer {
  key: string
  kind: 'user' | 'guest'
  id: number
  name: string
  email: string
  first_name: string
  last_name: string
  affiliation: string
  expertise: string[]
  journals: JournalTag[]
  on_leave_until: string | null
  is_active: boolean
  active: number
  max_active: number
  completed: number
  turnaround_days: number | null
  status: 'ok' | 'full' | 'leave' | 'inactive'
  status_label: string
  invite_failed?: boolean
  recent?: {
    submission_id: number; manuscript: string; journal: string; status: string
    recommendation: string; assigned_at: string; completed_at: string | null
  }[]
}

export interface ReviewerPoolResponse { reviewers: Reviewer[]; expertise: string[]; max_active: number }

export interface ReviewerApplication {
  id: number
  name: string
  email: string
  position: string
  affiliation: string
  qualifications: string
  expertise: string[]
  statement: string
  journals: JournalTag[]
  cv_url: string | null
  status: 'pending' | 'approved' | 'rejected'
  status_label: string
  created_at: string
  review_notes: string
  reviewed_by: string | null
  reviewed_at: string | null
  existing_account: boolean
}

export interface EmailTemplateSummary {
  key: string; name: string; group: string; to: string; when: string
  subject: string; enabled: boolean; edited: boolean; updated_at: string | null
  overrides: { journal: number; short_name: string; color: string; enabled: boolean }[]
}

export interface EmailTemplateDetail {
  key: string; name: string; group: string; to: string; when: string
  journal: number | null
  subject: string; body: string; enabled: boolean
  source: 'default' | 'all' | 'journal'
  inherited: { subject: string; body: string; enabled: boolean; source: string }
  default: { subject: string; body: string }
  placeholders: string[]
  updated_at: string | null; updated_by: string | null
}

export interface SiteSettingsData {
  site_title: string; site_description: string; logo: string | null; favicon: string | null
  contact_email: string; contact_phone: string; postal_address: string; footer_text: string
  show_call_for_papers: boolean; call_for_papers_text: string; maintenance_mode: boolean
  manuscript_id_style: 'ms' | 'journal'; reviewers_per_manuscript: number; review_days: number
  revision_days: number; max_active_reviews: number; accept_reviewer_applications: boolean
  email_sender_name: string; require_min_reviews: boolean; require_proof_approval: boolean
  google_sign_in: boolean; analytics_id: string
  facebook_url: string; twitter_url: string; instagram_url: string; linkedin_url: string
}

export interface JournalFeeRow {
  journal: number; short_name: string; name: string; color: string; slug: string
  currency: string; note: string; amount: string; is_active: boolean
  submission_amount: string; submission_active: boolean
}
export interface PaymentRow {
  id: number; reference: string; kind: string; status: string; amount: string; created_at: string; paid_at: string | null
  author: string; submission: number; manuscript_id: string; journal: { short_name: string; color: string }
  waived_by: string; waiver_reason: string
}
export interface PaymentsResponse {
  results: PaymentRow[]; counts: Record<string, number>; received: { currency: string; total: string }[]
  page: number; pages: number; total: number; fees: JournalFeeRow[]; can_edit_fees: boolean; online: boolean
}
export interface SitePageRow {
  id: number; slug: string; title: string; content: string; is_published: boolean; show_in_footer: boolean
  path: string; built_in: boolean; updated_at: string
}

export interface SiteSettingsResponse {
  settings: SiteSettingsData
  paystack: { connected: boolean; mode: 'live' | 'test' | null; public_key: string; webhook_url: string }
  journals: { id: number; short_name: string; name: string }[]
  google: { configured: boolean; redirect_uri: string }
  email: { from_address: string; backend: string; host: string; delivers: boolean }
  analytics: { views_counted: number }
}

export interface SubmissionRow {
  id: number; manuscript_id: string; title: string; author: string
  journal: JournalTag; status: string; status_label: string
  submitted_at: string; updated_at: string; unread_messages: number
  reviews: { done: number; total: number; overdue: number }
}
export interface SubmissionListResponse {
  results: SubmissionRow[]; counts: Record<string, number>; page: number; pages: number; total: number
}
export interface DocVersion {
  id: number; number: number; notes: string; uploaded_by: string; uploaded_at: string
  is_review_copy: boolean; is_final: boolean; name: string; url: string
}
export interface ReviewAssignment {
  id: number; kind: 'user' | 'guest'; reviewer_key: string; name: string; email: string; role: string
  status: 'active' | 'completed' | 'declined'; status_label: string; round: number | null
  assigned_at: string; due_at: string; completed_at: string | null; overdue: boolean
  recommendation: string; recommendation_label: string; feedback: string
  amended_document_url: string | null; blinded: boolean; notes: string
}
export interface SubmissionDetailData {
  id: number; manuscript_id: string; title: string; status: string; status_label: string
  journal: JournalTag & { name: string }
  author: { id: number; name: string; email: string; affiliation: string }
  cover_letter: string; submitted_at: string; updated_at: string; original_url: string | null
  round: number | null; versions: DocVersion[]; has_review_copy: boolean
  assignments: ReviewAssignment[]; reviewers_target: number; reviews_short: number
  log: { action: string; by: string; at: string; details: Record<string, unknown> }[]
  fee: { amount: string | null; settled: boolean; processing: { amount: string; settled: boolean } | null; payments: { kind: string; status: string; amount: string; at: string }[] }
  article: { id: number; title: string; status: string; issue: string | null; issue_id: number | null; proof: ProofState } | null
  actions: Record<'upload_review_copy' | 'assign' | 'request_revision' | 'accept' | 'reject' | 'new_round' |
    'share_reviews' | 'send_to_production' | 'waive_fee', boolean>
  email_sent?: boolean
}
export type ReviewerOption = Reviewer & { for_journal: boolean; already_assigned: boolean; is_author: boolean }

export interface ArticleRow {
  id: number; title: string; authors: string[]
  journal: JournalTag | null; issue: { id: number; label: string } | null
  pages: string; doi: string; display_status: string; published_at: string | null
  views: number; downloads: number
}
export interface ArticleListResponse {
  results: ArticleRow[]; counts: Record<string, number>; page: number; pages: number; total: number
}

export interface MessageThread {
  key: string; kind: 'author' | 'reviewer' | 'office'; label: string
  count: number; unread: number; last_at: string | null
}
export interface ThreadMessage {
  id: number; content: string; created_at: string; from_editor: boolean; mine: boolean
  sender: string; attachment_url: string | null; attachment_name: string | null
}
