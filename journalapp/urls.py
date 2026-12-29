from django.urls import path
from .legacy import to_console
from . import site_pages
from . import views
from . import submission_views
from . import payment_views
from . import journal_views
from . import certificates, google_auth, seo
from .api.proofs import download_proof

urlpatterns = [
    path('', site_pages.home, name='home'),
    path('register/', site_pages.signed_out_page, name='register'),
    path('login/', site_pages.signed_out_page, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', site_pages.profile, name='profile'),
    path('dashboard/', site_pages.dashboard, name='dashboard'),
    path('dashboard/author/', site_pages.dashboard, name='author_dashboard'),
    path('dashboard/editor/', site_pages.dashboard, name='editor_dashboard'),
    path('dashboard/reviewer/', site_pages.dashboard, name='reviewer_dashboard'),
    path('dashboard/admin/', site_pages.dashboard, name='admin_dashboard'),
    
    # ------------------------------------------------------------------
    # Public journal sites. Each journal gets its own slug-addressed space
    # (home, board, issues, policy pages) rather than a single flat detail
    # page, so JJEL / JOJWOL / Humanity each read as a journal of their own.
    # ------------------------------------------------------------------
    path('journals/', site_pages.journal_list, name='journal_list'),
    path('journals/<slug:slug>/', site_pages.journal_home, name='journal_home'),
    path('journals/<slug:slug>/editorial-board/', site_pages.journal_board, name='journal_board'),
    path('journals/<slug:slug>/issues/', site_pages.journal_issues, name='journal_issues'),
    path('journals/<slug:slug>/issues/<int:pk>/', site_pages.issue_detail, name='issue_detail'),
    path('journals/<slug:slug>/current-issue/', site_pages.current_issue, name='current_issue'),
    path('journals/<slug:slug>/fees/', site_pages.journal_fees, name='journal_fees'),
    path('journals/<slug:slug>/submit/', journal_views.journal_submit, name='journal_submit'),
    path('journals/<slug:slug>/p/<slug:page_slug>/', site_pages.journal_page, name='journal_page'),

    # Old numeric journal links, kept alive as permanent redirects.
    path('journal/<int:pk>/', journal_views.journal_legacy_redirect, name='journal_detail'),
    
    # Article URLs (renamed from Journal)
    path('articles/', site_pages.search, name='article_list'),
    path('articles/<int:pk>/', site_pages.article_detail, name='article_detail'),
    path('articles/new/<int:journal_id>/', to_console('articles'), name='article_create'),
    path('articles/<int:pk>/update/', to_console('articles'), name='article_update'),
    path('articles/<int:pk>/delete/', to_console('articles'), name='article_delete'),
    path('articles/<int:pk>/submit/', to_console('articles'), name='submit_article'),
    path('article/<int:article_id>/assign-reviewer/', to_console('articles'), name='assign_reviewer'),
    path('articles/<int:pk>/review/', to_console('articles'), name='review_article'),
    path('articles/<int:pk>/publish/', to_console('articles'), name='publish_article'),
    #Download PDF view
    path('articles/<int:pk>/pdf/', views.article_pdf, name='article_pdf'),
    path('article/<int:pk>/upload-revised/', to_console('articles'), name='upload_revised_document'),
    path('articles/search/', site_pages.search, name='article_search'),

    path('management/site-settings/', to_console('settings'), name='site_settings'),
    path('management/hero-slides/', to_console('settings'), name='hero_slides'),
    path('management/hero-slides/create/', to_console('settings'), name='hero_slide_create'),
    path('management/hero-slides/<int:pk>/update/', to_console('settings'), name='hero_slide_update'),
    path('management/hero-slides/<int:pk>/delete/', to_console('settings'), name='hero_slide_delete'),
    # Site-wide archive across all journals. Per-journal editions live under
    # the journal's own /journals/<slug>/issues/ space; issues are created and
    # edited from the journal management hub, not a separate admin section.
    path('archives/', site_pages.archives, name='all_issues'),
    path('authors/<slug:slug>/', site_pages.author_page, name='author_page'),
    path('about/', site_pages.site_page, {'slug': 'about'}, name='about'),
    path('p/<slug:slug>/', site_pages.site_page, name='site_page'),
    path('contact/', site_pages.contact, name='contact'),
    path('auth/google/', google_auth.start, name='google_start'),
    path('auth/google/callback/', google_auth.callback, name='google_callback'),
    path('for-editors/', site_pages.for_editors, name='for_editors'),
    path('verify-certificate/', site_pages.verify_certificate, name='verify_certificate'),
    path('assignments/<int:pk>/certificate/', certificates.review_certificate, name='review_certificate'),
    path('proofs/<int:pk>/', download_proof, name='download_proof'),
    path('robots.txt', seo.robots_txt, name='robots_txt'),
    path('sitemap.xml', seo.sitemap, name='sitemap'),
    
    # Password reset URLs
    path('password-reset/', site_pages.signed_out_page, name='password_reset'),
    path('password-reset/done/', site_pages.signed_out_page, name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', site_pages.signed_out_page, name='password_reset_confirm'),
    path('password-reset-complete/', site_pages.signed_out_page, name='password_reset_complete'),

    # ============================================================================
    # Submission Workflow URLs
    # ============================================================================

    # Author submission URLs
    path('submissions/', site_pages.submission_list, name='submission_list'),
    path('submissions/new/', site_pages.submission_new, name='submission_create'),
    path('submissions/<int:pk>/', site_pages.author_submission, name='submission_detail'),
    path('submissions/<int:pk>/edit/', site_pages.author_submission, name='submission_edit'),
    path('submissions/<int:pk>/revise/', site_pages.author_submission, name='submission_revise'),

    # Volunteer peer reviewer portal (public)
    path('reviewers/apply/', site_pages.reviewer_apply, name='reviewer_apply'),
    path('reviewers/apply/thanks/', site_pages.reviewer_apply, name='reviewer_apply_thanks'),

    # Volunteer reviewer applications (editorial)
    path('manage/reviewer-applications/', to_console('reviewers'), name='reviewer_applications_list'),
    path('manage/reviewer-applications/<int:pk>/', to_console('reviewers'), name='reviewer_application_detail'),
    path('manage/reviewer-applications/<int:pk>/decide/', to_console('reviewers'), name='reviewer_application_decide'),

    # Journal management hub (team + rubrics + checklist per journal)
    path('manage/journals/', to_console('journals'), name='journal_manage_list'),

    # Journal team (per-journal editorial roles)
    path('manage/journals/<int:pk>/team/', to_console('journals/{pk}?section=team'), name='journal_team'),
    path('manage/journals/<int:pk>/team/<int:role_id>/revoke/', to_console('journals/{pk}?section=team'), name='journal_role_revoke'),

    # Journal profile (logo, about, ISSNs)
    path('manage/journals/<int:pk>/settings/', to_console('journals/{pk}?section=profile'), name='journal_settings'),

    # Journal issues (previous editions)
    path('manage/journals/<int:pk>/issues/', to_console('issues?journal={pk}'), name='journal_issues_manage'),
    path('manage/journals/<int:pk>/issues/<int:issue_id>/edit/', to_console('issues?journal={pk}&issue={issue_id}'), name='issue_update'),
    path('manage/journals/<int:pk>/issues/<int:issue_id>/delete/', to_console('issues?journal={pk}'), name='issue_delete'),

    # Journal editorial board (the public listing; permissions live under Team)
    path('manage/journals/<int:pk>/board/', to_console('board?journal={pk}'), name='journal_board_manage'),
    path('manage/journals/<int:pk>/board/<int:member_id>/edit/', to_console('board?journal={pk}'), name='board_member_update'),
    path('manage/journals/<int:pk>/board/<int:member_id>/delete/', to_console('board?journal={pk}'), name='board_member_delete'),

    # Journal policy and guide pages
    path('manage/journals/<int:pk>/pages/', to_console('journals/{pk}?section=pages'), name='journal_pages_manage'),
    path('manage/journals/<int:pk>/pages/<int:page_id>/edit/', to_console('journals/{pk}?section=pages'), name='journal_page_update'),
    path('manage/journals/<int:pk>/pages/<int:page_id>/delete/', to_console('journals/{pk}?section=pages'), name='journal_page_delete'),

    # Journal review rubrics
    path('manage/journals/<int:pk>/rubrics/', to_console('journals/{pk}?section=guidelines'), name='journal_rubrics'),
    path('manage/journals/<int:pk>/rubrics/<int:rubric_id>/edit/', to_console('journals/{pk}?section=guidelines'), name='rubric_update'),
    path('manage/journals/<int:pk>/rubrics/<int:rubric_id>/delete/', to_console('journals/{pk}?section=guidelines'), name='rubric_delete'),

    # Journal submission checklist
    path('manage/journals/<int:pk>/checklist/', to_console('journals/{pk}?section=checklist'), name='journal_checklist'),
    path('manage/journals/<int:pk>/checklist/<int:item_id>/edit/', to_console('journals/{pk}?section=checklist'), name='checklist_item_update'),
    path('manage/journals/<int:pk>/checklist/<int:item_id>/delete/', to_console('journals/{pk}?section=checklist'), name='checklist_item_delete'),

    # Journal publication fee
    path('manage/journals/<int:pk>/fee/', to_console('fees'), name='journal_fee'),

    # Payments (publication fee)
    path('manage/submissions/<int:pk>/request-payment/', to_console('submissions/{pk}'), name='request_payment'),
    path('manage/submissions/<int:pk>/waive-payment/', to_console('submissions/{pk}'), name='waive_payment'),
    path('submissions/<int:pk>/pay/', payment_views.pay, name='pay_submission'),
    path('payments/callback/', payment_views.paystack_callback, name='paystack_callback'),
    path('payments/webhook/', payment_views.paystack_webhook, name='paystack_webhook'),

    # Admin submission management URLs
    path('manage/submissions/', to_console('submissions'), name='admin_submission_list'),
    path('manage/submissions/<int:pk>/', to_console('submissions/{pk}'), name='admin_submission_detail'),
    path('manage/submissions/<int:pk>/prepare/', to_console('submissions/{pk}'), name='prepare_for_review'),
    path('manage/submissions/<int:pk>/reopen/', to_console('submissions/{pk}'), name='reopen_review'),
    path('manage/submissions/<int:pk>/assign/', to_console('submissions/{pk}'), name='assign_submission'),
    path('manage/submissions/<int:pk>/request-revision/', to_console('submissions/{pk}'), name='request_revision'),
    path('manage/submissions/<int:pk>/upload-final/', to_console('submissions/{pk}'), name='upload_final_document'),
    path('manage/submissions/<int:pk>/preview/', to_console('submissions/{pk}'), name='preview_extracted_content'),
    path('manage/submissions/<int:pk>/publish/', to_console('submissions/{pk}'), name='publish_submission'),
    path('manage/submissions/<int:pk>/reject/', to_console('submissions/{pk}'), name='reject_submission'),
    path('manage/submissions/<int:pk>/approve/', to_console('submissions/{pk}'), name='approve_submission'),
    path('manage/submissions/<int:pk>/share-with-author/', to_console('submissions/{pk}'), name='share_with_author'),

    # Reviewer/Editor URLs
    path('my-assignments/', site_pages.my_reviews, name='my_assignments'),
    path('assignments/<int:pk>/work/', site_pages.review_page, name='work_on_submission'),

    # Chat/Messaging API URLs

    # Document download
    path('documents/<int:version_id>/download/', submission_views.download_document, name='download_document'),

    # ============================================================================
    # Guest Reviewer Management URLs (Staff Only)
    # ============================================================================
    path('manage/guest-reviewers/', to_console('reviewers'), name='manage_guest_reviewers'),
    path('manage/guest-reviewers/add/', to_console('reviewers'), name='add_guest_reviewer'),
    path('manage/guest-reviewers/bulk-add/', to_console('reviewers'), name='bulk_add_guest_reviewers'),
    path('manage/guest-reviewers/<int:pk>/edit/', to_console('reviewers'), name='edit_guest_reviewer'),
    path('manage/guest-reviewers/<int:pk>/resend/', to_console('reviewers'), name='resend_guest_invitation'),

    # ============================================================================
    # Guest Review Access URLs (No Login Required)
    # ============================================================================
    path('guest-review/<uuid:token>/', site_pages.guest_page, name='guest_review_access'),
    path('guest-review/<int:submission_id>/<str:access_token>/certificate/', certificates.guest_certificate, name='guest_certificate'),
    path('guest-review/<int:submission_id>/<str:access_token>/', site_pages.guest_page, name='guest_work_on_submission'),
    path('guest-review/<int:submission_id>/<str:access_token>/submitted/', site_pages.guest_page, name='guest_feedback_submitted'),
    path('guest-review/download/<int:version_id>/<str:access_token>/', submission_views.guest_download_document, name='guest_download_document'),
]