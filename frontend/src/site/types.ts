/** Shapes returned by /api/v1/public/… (see journalapp/api/public.py). */

export interface JournalTag { slug: string; name: string; short_name: string; color: string }
export interface NavPage { slug: string; title: string }
export interface JournalNav extends JournalTag { pages: NavPage[] }

export interface SiteInfo {
  site_title: string; site_description: string; logo: string | null
  footer_text: string; contact_email: string; contact_phone: string; postal_address: string
  social: Record<string, string>; call_for_papers: string; accept_reviewer_applications: boolean
  google_sign_in: boolean; analytics_id: string; pages: { title: string; path: string }[]
  journals: (JournalTag & { tagline: string })[]
  user: { name: string; email: string; is_staff: boolean; is_reviewer: boolean } | null
}

export interface JournalCard extends JournalTag {
  abbreviation: string; tagline: string; description: string; logo: string | null; cover: string | null
  issn_print: string; issn_online: string; article_count: number | null; issue_count: number | null
}

export interface ArticleCard {
  id: number; title: string; authors: string[]; bylines: { name: string; slug: string }[]; abstract: string
  journal: JournalTag | null; issue: { id: number; label: string; is_published: boolean } | null
  pages: string; published_at: string | null; has_pdf: boolean; doi: string; views?: number
}

export interface Stats { articles: number; authors: number; views: number; downloads: number }
export interface IndexingService { name: string; url: string; logo: string | null }

export interface IssueCard {
  id: number; label: string; volume: string; number: string; year: number; title: string
  description: string; cover: string | null; pdf: string | null; published_date: string | null
  journal: JournalTag; article_count: number | null
}

export interface BoardMember {
  name: string; initials: string; position: string; title: string; affiliation: string
  country: string; orcid: string; photo: string | null; bio: string
}

export interface HomeData {
  slides: { title: string; subtitle: string; image: string | null; button_text: string; button_url: string }[]
  journals: JournalCard[]; latest_articles: ArticleCard[]; featured_issues: IssueCard[]
  stats: Stats; most_read: ArticleCard[]; indexing: IndexingService[]
}

export interface JournalHomeData extends JournalCard {
  about: string; description_html: string; published_by: string; contact_email: string
  pages: NavPage[]; issue_count: number; latest_issue: IssueCard | null; recent_issues: IssueCard[]
  recent_articles: ArticleCard[]; lead_editors: BoardMember[]
  stats: Stats; most_read: ArticleCard[]; indexing: IndexingService[]
  top_authors: { slug: string; name: string; affiliation: string; articles: number }[]
  guidelines: { title: string; content: string }[]; checklist: { text: string; help_text: string }[]
}

export interface ArticleData extends ArticleCard {
  abstract_html: string; keywords: string[]
  authors_full: { name: string; affiliation: string; is_corresponding: boolean; slug: string }[]
  references: string[]; ieee: string; ris: string; journal_full: (JournalNav & { issn_print: string; issn_online: string }) | null
  pdf_url: string | null; citation: string; bibtex: string; views: number; downloads: number
  related: ArticleCard[]
}

export interface SearchData { results: ArticleCard[]; total: number; page: number; pages: number; years: number[]; volumes: string[]; keywords: { name: string; count: number }[] }
