/** Shapes from /api/v1/account/…, /auth/… and /guest/… (journalapp/api/account.py). */
import type { Proof } from '../../api/types'
import type { JournalTag } from '../types'

export interface ThreadMsg {
  id: number; content: string; created_at: string; from_editor: boolean; mine: boolean
  sender: string; attachment_url: string | null; attachment_name: string | null
}

export interface AuthorRow {
  id: number; manuscript_id: string; title: string; journal: JournalTag
  status: string; status_label: string; step: number; submitted_at: string; updated_at: string
  fee_due: 'processing' | 'publication' | null
  needs_action: boolean; proof_waiting: boolean; unread_messages: number
}

export interface AuthorDetail extends AuthorRow {
  cover_letter: string
  files: { id: number; number: number; notes: string; uploaded_at: string; url: string }[]
  reviews: { n: number; recommendation: string; feedback: string; completed_at: string; annotated_url: string | null }[] | null
  revision: { notes: string; requested_at: string | null; due: string | null } | null
  fee: { amount: string | null; settled: boolean; can_pay: boolean; last_status: string | null; pay_url: string } | null
  processing_fee: { amount: string; settled: boolean; can_pay: boolean; pay_url: string } | null
  timeline: { label: string; at: string }[]
  proof: Proof | null
  can_edit: boolean; article_url: string | null
}

export interface SubmitJournal extends JournalTag {
  id: number; tagline: string; fee: string | null; submission_fee: string | null
  checklist: { id: number; text: string; help_text: string; required: boolean }[]
}

export interface ReviewRow {
  id: number; submission_id: number; manuscript_id: string; title: string; journal: JournalTag
  status: 'active' | 'completed'; assigned_at: string; due: string; overdue: boolean
  completed_at: string | null; recommendation: string | null; url: string; unread_messages: number
}

export interface ReviewDetail extends ReviewRow {
  notes: string; feedback: string; recommendation_key: string; annotated_name: string | null
  files: { id: number; number: number; uploaded_at: string; url: string }[]
  choices: { value: string; label: string }[]
  messages: ThreadMsg[]; certificate_url: string | null
  home_url?: string
}

export interface ProfileData {
  first_name: string; last_name: string; email: string; department: number | null
  affiliation: string; bio: string; expertise_areas: string; picture: string | null
  has_password: boolean; google_linked: boolean
  departments: { id: number; name: string }[]
}
