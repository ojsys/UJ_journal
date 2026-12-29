import re
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.urls import reverse
from django.utils import timezone
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from ckeditor.fields import RichTextField
import uuid
from datetime import timedelta

################### Auth Models #########################
class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, email):
        return self.get(email=email)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        
        return self.create_user(email, password, **extra_fields)

class CustomUser(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=30, blank=True)
    last_name = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    google_sub = models.CharField(
        max_length=64, unique=True, null=True, blank=True, editable=False,
        help_text="Google's permanent ID for a linked Google account.")

    objects = CustomUserManager()
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []
    
    class Meta:
        verbose_name = 'User'
        verbose_name_plural = 'Users'
    
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()
    
    def get_short_name(self):
        return self.first_name
    
    def __str__(self):
        return self.email

################### End Auth Models #########################


class Department(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=10, unique=True)
    description = models.TextField(blank=True)
    
    def __str__(self):
        return self.name


class Journal(models.Model):
    """
    One of the university's journals — the top-level public entity.

    The portal used to be organised around :class:`Department`, but a department
    can run more than one journal (the Department of English runs both JJEL and
    JOJWOL), so a visitor browsing by department could never tell the two apart.
    Journals are now what the landing page lists and what everything else hangs
    off; ``department`` is kept only as an optional internal grouping tag.

    Each journal owns its own about text, editorial board, issues, policy pages,
    rubrics, checklist and fee — enough to render a self-contained journal site
    under ``/journals/<slug>/``.
    """
    name = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=80, unique=True,
        help_text="Used in the journal's web address, e.g. 'jjel'."
    )
    abbreviation = models.CharField(
        max_length=20, blank=True,
        help_text="Short form, e.g. 'JJEL'. Shown on the journal card when no logo is set."
    )
    tagline = models.CharField(
        max_length=255, blank=True,
        help_text="One line shown under the journal name."
    )
    description = RichTextField(blank=True)
    about = RichTextField(
        blank=True,
        help_text="Aims and scope — the main text on the journal's home page."
    )

    logo = models.ImageField(
        upload_to='journal_logos', blank=True, null=True,
        help_text="Square-ish logo used on the journal cards."
    )
    cover_image = models.ImageField(upload_to='journal_covers', blank=True, null=True)

    issn_print = models.CharField(max_length=20, blank=True, verbose_name="ISSN (Print)")
    issn_online = models.CharField(max_length=20, blank=True, verbose_name="ISSN (Online)")
    published_by = models.CharField(
        max_length=255, blank=True,
        help_text="e.g. 'Department of English, University of Jos'."
    )
    contact_email = models.EmailField(blank=True)

    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='journals',
        help_text="Optional internal grouping. Not shown to visitors."
    )
    order = models.PositiveIntegerField(
        default=0, help_text="Controls the order journals appear in on the home page."
    )
    COLOR_CHOICES = (
        ('#1E4E79', 'Blue'),
        ('#9A3B22', 'Terracotta'),
        ('#1F5C4A', 'Green'),
        ('#5B3C7A', 'Purple'),
    )
    color = models.CharField(
        max_length=7, choices=COLOR_CHOICES, default='#1E4E79',
        help_text="Accent colour used for this journal across the site and admin."
    )
    is_active = models.BooleanField(
        default=True, help_text="Untick to hide this journal from the public site."
    )

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('journal_home', kwargs={'slug': self.slug})

    @property
    def short_name(self):
        """The abbreviation when set, otherwise the full name."""
        return self.abbreviation or self.name

    @property
    def nav_pages(self):
        """Policy/guide pages that belong in this journal's sub-navigation."""
        return self.pages.filter(is_published=True, show_in_nav=True)


class Issue(models.Model):
    """
    One published edition of a journal — "Volume 2(1) 2026".

    An issue carries both ways of reading it, because the client has legacy
    editions that only exist as a single scanned PDF *and* new editions that are
    assembled article by article in the portal:

    * ``document`` — the whole issue as one file, to view or download.
    * ``articles`` — the table of contents, each article with its own page.

    Either may be empty. This replaces the old ``ArchivedJournal``, which was
    keyed on department and so could not tell two journals of the same
    department apart.
    """
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='issues')
    volume = models.CharField(max_length=20, help_text="e.g. '2'")
    number = models.CharField(max_length=20, blank=True, help_text="Issue number, e.g. '1'")
    year = models.PositiveIntegerField()
    title = models.CharField(
        max_length=255, blank=True,
        help_text="Optional name, for a special or themed issue."
    )
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='issue_covers/', blank=True, null=True)
    document = models.FileField(
        upload_to='issues/', blank=True, null=True,
        help_text="The complete issue as a single PDF, for viewing and download."
    )
    published_date = models.DateField(
        null=True, blank=True,
        help_text="Set when the issue is published. Empty while it is a draft."
    )
    is_published = models.BooleanField(
        default=True, help_text="Untick to keep this issue hidden while you prepare it."
    )
    target_date = models.DateField(
        null=True, blank=True, help_text="Planned publication date for a draft issue."
    )
    planned_articles = models.PositiveIntegerField(
        null=True, blank=True, help_text="How many articles this issue is planned to hold."
    )
    featured = models.BooleanField(default=False, help_text="Feature this issue on the home page.")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='issues_uploaded'
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-year', '-volume', '-number']
        unique_together = ('journal', 'volume', 'number')

    def __str__(self):
        return f"{self.journal.short_name} — {self.label}"

    @property
    def label(self):
        """Human-readable edition label, e.g. 'Volume 2(1) 2026'."""
        vol = f"Volume {self.volume}" if self.volume else "Volume"
        if self.number:
            vol = f"{vol}({self.number})"
        return f"{vol} {self.year}"

    def get_absolute_url(self):
        return reverse('issue_detail', kwargs={'slug': self.journal.slug, 'pk': self.pk})


class EditorialBoardMember(models.Model):
    """
    A person listed on a journal's public editorial board.

    Deliberately *not* tied to a portal account: most editorial consultants are
    academics at other institutions who will never log in here. ``user`` is an
    optional link for the ones who do. Permissions remain entirely the business
    of :class:`JournalRole` — listing someone here grants them nothing.
    """
    SECTION_BOARD = 'board'
    SECTION_CONSULTANTS = 'consultants'
    SECTION_ADVISORY = 'advisory'

    SECTION_CHOICES = (
        (SECTION_BOARD, 'Editorial Board'),
        (SECTION_CONSULTANTS, 'Editorial Consultants'),
        (SECTION_ADVISORY, 'Advisory Board'),
    )

    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='board_members')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='board_memberships',
        help_text="Optional: link to this person's portal account."
    )
    name = models.CharField(max_length=150)
    position = models.CharField(
        max_length=120, help_text="e.g. 'Editor-in-Chief', 'Managing Editor'."
    )
    section = models.CharField(max_length=20, choices=SECTION_CHOICES, default=SECTION_BOARD)

    # The group a member is listed under on the public board page and in the
    # admin. ``position`` stays as free text for the exact wording shown.
    ROLE_EDITOR_IN_CHIEF = 'editor_in_chief'
    ROLE_MANAGING_EDITOR = 'managing_editor'
    ROLE_ASSOCIATE_EDITOR = 'associate_editor'
    ROLE_MEMBER = 'member'
    ROLE_CONSULTANT = 'consultant'
    ROLE_ADVISORY = 'advisory'
    ROLE_ASSISTANT = 'assistant'
    BOARD_ROLE_CHOICES = (
        (ROLE_EDITOR_IN_CHIEF, 'Editor-in-Chief'),
        (ROLE_MANAGING_EDITOR, 'Managing Editor'),
        (ROLE_ASSOCIATE_EDITOR, 'Associate Editors'),
        (ROLE_MEMBER, 'Editorial Board Members'),
        (ROLE_CONSULTANT, 'Editorial Consultants'),
        (ROLE_ADVISORY, 'Editorial Advisory Board'),
        (ROLE_ASSISTANT, 'Editorial Assistants'),
    )
    board_role = models.CharField(
        max_length=20, choices=BOARD_ROLE_CHOICES, default=ROLE_MEMBER
    )
    title = models.CharField(
        max_length=20, blank=True, help_text="Honorific, e.g. 'Prof.' or 'Dr.'"
    )
    country = models.CharField(max_length=80, blank=True, default='Nigeria')
    orcid = models.CharField(max_length=19, blank=True, verbose_name="ORCID iD")
    affiliation = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)
    photo = models.ImageField(upload_to='board_photos/', blank=True, null=True)
    bio = RichTextField(blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'name']

    #: Titles to skip when deriving initials. Nearly every academic board member
    #: is listed with one, and taking ``name[0]`` blindly turned a whole board
    #: into a row of identical "P"s and "D"s.
    HONORIFICS = frozenset({
        'prof', 'professor', 'dr', 'doctor', 'mr', 'mrs', 'ms', 'miss',
        'rev', 'sir', 'engr', 'barr', 'chief', 'assoc', 'associate', 'emeritus',
    })

    def __str__(self):
        return f"{self.display_name} — {self.position} ({self.journal.short_name})"

    @property
    def display_name(self):
        """Name with honorific, e.g. 'Prof. Ada Eze'."""
        return f"{self.title} {self.name}".strip()

    @property
    def initials(self):
        """Up to two initials for the no-photo avatar, ignoring any honorific."""
        words = [w for w in self.name.replace('.', ' ').split() if w]
        meaningful = [w for w in words if w.lower() not in self.HONORIFICS]
        # An entry that is nothing but a title still deserves a letter.
        source = meaningful or words
        if not source:
            return '?'
        if len(source) == 1:
            return source[0][0].upper()
        return (source[0][0] + source[-1][0]).upper()


class JournalPage(models.Model):
    """
    A free-form rich-text page belonging to one journal.

    This is how each journal publishes its own submission guide, review policy,
    plagiarism policy, open access policy and so on. A model rather than fixed
    fields, because the set of policies differs between journals and grows over
    time without warning — a Chief Editor can add one without a code change.
    """
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='pages')
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, help_text="Used in the page's web address.")
    content = RichTextField()
    order = models.PositiveIntegerField(default=0)
    show_in_nav = models.BooleanField(
        default=True, help_text="Show this page in the journal's navigation bar."
    )
    is_published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'title']
        unique_together = ('journal', 'slug')

    def __str__(self):
        return f"{self.title} ({self.journal.short_name})"

    def get_absolute_url(self):
        return reverse('journal_page', kwargs={'slug': self.journal.slug, 'page_slug': self.slug})


class JournalRole(models.Model):
    """
    Grants a user a staff role scoped to a single journal.

    Before this model, every editorial view was gated on the site-wide
    ``is_staff`` flag, so any staff member could act on any journal. A role here
    is additive: site superusers and ``is_staff`` users keep full access (see
    ``journalapp.permissions``), while a journal role gives a non-staff user
    authority over exactly one journal.

    Two roles, because the client runs one lead person per journal:

    * ``chief_editor`` — full authority over the journal: content (rubrics,
      checklist, team) *and* the review workflow *and* final decisions
      (approve, reject, publish). This is the per-journal "admin".
    * ``editor`` — assists with the review workflow (assign reviewers, request
      revisions) but cannot take final decisions or manage journal content.
    """
    ROLE_CHIEF_EDITOR = 'chief_editor'
    ROLE_EDITOR = 'editor'
    ROLE_MANAGING_EDITOR = 'managing_editor'
    ROLE_REVIEWER = 'reviewer'

    ROLE_CHOICES = (
        (ROLE_CHIEF_EDITOR, 'Editor-in-Chief'),     # full authority: content, workflow, publish
        (ROLE_EDITOR, 'Associate editor'),          # assists with review; no decisions, no content
        (ROLE_MANAGING_EDITOR, 'Managing editor'),  # issues, articles, production, payments
        (ROLE_REVIEWER, 'Reviewer'),                # in the journal's pool; invited manuscripts only
    )

    #: Roles that make someone part of the journal's editorial staff. Reviewer is
    #: deliberately absent: it grants no editorial access and must never un-blind
    #: an author.
    EDITORIAL_ROLES = (ROLE_CHIEF_EDITOR, ROLE_EDITOR, ROLE_MANAGING_EDITOR)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='journal_roles'
    )
    journal = models.ForeignKey(
        Journal,
        on_delete=models.CASCADE,
        related_name='roles'
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='journal_roles_granted'
    )
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'journal', 'role')
        ordering = ['journal__name', 'role', 'user__email']
        verbose_name = 'Journal Role'
        verbose_name_plural = 'Journal Roles'

    def __str__(self):
        return f"{self.user.email} — {self.get_role_display()} of {self.journal.name}"


class SiteSettings(models.Model):
    site_title = models.CharField(max_length=100, default="University of Jos Journal System")
    site_description = models.TextField(blank=True)
    logo = models.ImageField(upload_to='site_images', blank=True, null=True)
    favicon = models.ImageField(upload_to='site_images', blank=True, null=True)
    primary_color = models.CharField(max_length=20, default="#007bff")
    secondary_color = models.CharField(max_length=20, default="#6c757d")
    footer_text = models.TextField(default="© University of Jos Journal System")
    contact_email = models.EmailField(default="contact@unijosjournals.edu.ng")
    contact_phone = models.CharField(max_length=20, blank=True)
    facebook_url = models.URLField(blank=True)
    twitter_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    postal_address = models.TextField(blank=True)

    # Public site
    show_call_for_papers = models.BooleanField(
        default=False, help_text="Show a call-for-papers banner across the public site.")
    call_for_papers_text = models.CharField(
        max_length=200, blank=True, default="We are accepting submissions for our next issues.")
    maintenance_mode = models.BooleanField(
        default=False, help_text="Show visitors a maintenance notice. Staff can still sign in.")

    # Submission & review rules
    ID_STYLE_MS = 'ms'
    ID_STYLE_JOURNAL = 'journal'
    ID_STYLE_CHOICES = ((ID_STYLE_MS, 'MS-2026-0014'), (ID_STYLE_JOURNAL, 'JJEL-2026-0014'))
    manuscript_id_style = models.CharField(max_length=10, choices=ID_STYLE_CHOICES, default=ID_STYLE_MS)
    reviewers_per_manuscript = models.PositiveSmallIntegerField(default=2)
    review_days = models.PositiveSmallIntegerField(default=28)
    revision_days = models.PositiveSmallIntegerField(default=30)
    max_active_reviews = models.PositiveSmallIntegerField(default=3)
    accept_reviewer_applications = models.BooleanField(default=True)
    require_min_reviews = models.BooleanField(
        default=False, help_text="Block accept and revise decisions until enough reviews are in.")
    require_proof_approval = models.BooleanField(
        default=False, help_text="Block publishing until the author has approved a proof.")

    # Sign-in and visitor statistics
    google_sign_in = models.BooleanField(
        default=True, help_text="Offer “Continue with Google” (once its keys are in .env).")
    analytics_id = models.CharField(
        max_length=24, blank=True, help_text="Google Analytics measurement ID, e.g. G-AB12CD34EF.")

    # Email
    email_sender_name = models.CharField(
        max_length=100, blank=True, help_text="Shown as the sender. Defaults to the site name.")

    @classmethod
    def load(cls):
        """The single settings row, created with defaults if missing."""
        obj = cls.objects.first()
        return obj or cls.objects.create()

    class Meta:
        verbose_name = "Site Settings"
        verbose_name_plural = "Site Settings"
    
    def __str__(self):
        return "Site Settings"
    
    def save(self, *args, **kwargs):
        # Ensure only one instance exists
        if SiteSettings.objects.exists() and not self.pk:
            return
        return super().save(*args, **kwargs)

class SitePage(models.Model):
    """A page about the whole site (About us, Privacy…), edited in the console.

    A journal's own pages are ``JournalPage``.
    """
    #: Linked from fixed places on the site, so they can be hidden but not deleted.
    BUILT_IN = ('about', 'privacy')

    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=120)
    content = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    show_in_footer = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'title']

    def __str__(self):
        return self.title

    @property
    def path(self):
        return '/about/' if self.slug == 'about' else f'/p/{self.slug}/'


class HeroSlide(models.Model):
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=300, blank=True)
    image = models.ImageField(upload_to='hero_slides')
    button_text = models.CharField(max_length=50, blank=True)
    button_url = models.CharField(max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        ordering = ['order']
    
    def __str__(self):
        return self.title


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    bio = RichTextField(blank=True)
    profile_picture = models.ImageField(upload_to='profile_pics', blank=True, null=True)
    is_editor = models.BooleanField(default=False)
    is_reviewer = models.BooleanField(default=False)
    # Reviewer pool details (shown in the admin Reviewers screen).
    affiliation = models.CharField(max_length=300, blank=True)
    expertise_areas = models.TextField(blank=True, help_text="Areas of expertise (comma-separated)")
    on_leave_until = models.DateField(
        null=True, blank=True, help_text="Not available for new reviews until this date."
    )
    
    def __str__(self):
        return f"{self.user.email}'s Profile"

# Signal to create a profile when a user is created
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)

# Signal to save the profile when the user is saved
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def save_user_profile(sender, instance, **kwargs):
    try:
        instance.profile.save()
    except Profile.DoesNotExist:
        Profile.objects.create(user=instance)

class ArticleCategory(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='categories')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    
    class Meta:
        verbose_name_plural = "Article Categories"
        unique_together = ('journal', 'name')

    def __str__(self):
        return f"{self.name} ({self.journal.name})"


class Rubric(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='rubrics')
    title = models.CharField(max_length=200)
    content = RichTextField()
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return self.title


class ChecklistItem(models.Model):
    """
    One thing an author must confirm before submitting to a journal.

    Each journal defines its own checklist (managed by its Chief Editor). At
    submission time the active items are rendered as checkboxes and the required
    ones must be ticked. What the author actually confirmed is frozen onto the
    :class:`ChecklistResponse` so later edits to the wording don't rewrite history.
    """
    journal = models.ForeignKey(
        Journal, on_delete=models.CASCADE, related_name='checklist_items'
    )
    text = models.CharField(max_length=500, help_text="The statement the author confirms.")
    help_text = models.CharField(
        max_length=500, blank=True,
        help_text="Optional clarifying note shown under the item."
    )
    order = models.PositiveIntegerField(default=0)
    required = models.BooleanField(
        default=True,
        help_text="If ticked, the author cannot submit without confirming this item."
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive items are hidden from new submissions but kept for history."
    )

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.text[:80]


class ChecklistResponse(models.Model):
    """An author's answer to one checklist item, captured at submission time."""
    submission = models.ForeignKey(
        'Submission', on_delete=models.CASCADE, related_name='checklist_responses'
    )
    item = models.ForeignKey(
        ChecklistItem, on_delete=models.PROTECT, related_name='responses'
    )
    # Frozen copy: the item may be reworded or deactivated later, but this
    # records exactly what the author agreed to at the time.
    item_text = models.CharField(max_length=500)
    checked = models.BooleanField(default=False)
    responded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['item__order', 'item_id']
        unique_together = ('submission', 'item')

    def __str__(self):
        state = '✓' if self.checked else '✗'
        return f"{state} {self.item_text[:60]}"


class Article(models.Model):
    STATUS_CHOICES = (
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('under_review', 'Under Review'),
        ('revision_required', 'Revision Required'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
        ('published', 'Published'),
    )

    title = models.CharField(max_length=200)
    abstract = RichTextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='articles')
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name='articles', default=None, null=True)
    category = models.ForeignKey(ArticleCategory, on_delete=models.SET_NULL, null=True, blank=True)
    content = RichTextField()
    keywords = models.CharField(max_length=255, blank=True, help_text="Enter keywords separated by commas")
    file = models.FileField(upload_to='journal_files', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    revised_document = models.FileField(upload_to='revised_documents/', null=True, blank=True)
    revision_notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    # Fields for extracted content from final Word document
    final_document = models.FileField(
        upload_to='final_documents/',
        blank=True,
        null=True,
        help_text="The final approved Word document"
    )
    extracted_citations = models.TextField(
        blank=True,
        help_text="References/citations extracted from the document"
    )
    extracted_sections = models.JSONField(
        default=list,
        blank=True,
        help_text="Structured sections extracted from the document"
    )

    # Publication metadata. Volume/issue used to be free text on each article,
    # which made it impossible to render an edition's table of contents; the
    # edition is now a real Issue record the article points at.
    issue = models.ForeignKey(
        Issue, on_delete=models.SET_NULL, null=True, blank=True, related_name='articles'
    )
    page_start = models.CharField(max_length=20, blank=True)
    page_end = models.CharField(max_length=20, blank=True)
    doi = models.CharField(max_length=100, blank=True, help_text="Digital Object Identifier")

    def publish(self):
        self.status = 'published'
        self.published_at = timezone.now()
        self.save()

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('article_detail', kwargs={'pk': self.pk})

    @property
    def is_sample(self):
        """Test content, kept out of search engines and Google Scholar. The demo
        commands use ``.invalid`` addresses, which no real author can have."""
        return self.author.email.endswith('.invalid')

    @property
    def page_numbers(self):
        """Return formatted page numbers"""
        if self.page_start and self.page_end:
            return f"{self.page_start}-{self.page_end}"
        return self.page_start or ""

    @property
    def keywords_list(self):
        """Return keywords as a list"""
        if self.keywords:
            return [k.strip() for k in self.keywords.split(',')]
        return []

    @property
    def citation_label(self):
        """Edition label for citations, e.g. 'Volume 2(1) 2026'. Blank if unassigned."""
        return self.issue.label if self.issue_id else ""

class ArticleAuthor(models.Model):
    """One author of a published article, in byline order.

    ``Article.author`` is the account that submitted or entered the article; it
    is not the byline. Co-authors usually have no account here, so the byline
    is stored as plain records.
    """
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='authors')
    name = models.CharField(max_length=200)
    affiliation = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)
    is_corresponding = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'pk']

    def __str__(self):
        return self.name


class ArticleMetric(models.Model):
    """Daily view and PDF-download counts for an article."""
    KIND_VIEW = 'view'
    KIND_DOWNLOAD = 'download'
    KIND_CHOICES = ((KIND_VIEW, 'View'), (KIND_DOWNLOAD, 'Download'))

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='metrics')
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    date = models.DateField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('article', 'kind', 'date')

    @classmethod
    def bump(cls, article, kind):
        """Add one to today's count, safely under concurrent requests."""
        today = timezone.localdate()
        obj, _ = cls.objects.get_or_create(article=article, kind=kind, date=today)
        cls.objects.filter(pk=obj.pk).update(count=models.F('count') + 1)


class Review(models.Model):
    DECISION_CHOICES = (
        ('accept', 'Accept'),
        ('minor_revision', 'Minor Revision'),
        ('major_revision', 'Major Revision'),
        ('reject', 'Reject'),
    )
    
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    comments = RichTextField()
    decision = models.CharField(max_length=20, choices=DECISION_CHOICES, default='minor_revision')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"Review for {self.article.title} by {self.reviewer.email}"

class Comment(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Comment by {self.author.email} on {self.article.title}"


class ArticleLog(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='logs')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.article.title} - {self.action} at {self.timestamp}"



################### Submission Workflow Models #########################

class Submission(models.Model):
    """
    Represents an article submission in the review workflow.
    This is the central model for the new submission process.
    """
    STATUS_CHOICES = (
        ('pending', 'Pending Review'),
        ('preparing', 'Preparing for Review'),
        ('in_review', 'In Review'),
        ('with_editor', 'With Editor'),
        ('revision_requested', 'Revision Requested'),
        ('revised', 'Revised'),
        ('approved', 'Approved'),
        ('awaiting_payment', 'Awaiting Payment'),
        ('published', 'Published'),
        ('rejected', 'Rejected'),
    )

    # An author may correct/replace their own submission until an editor takes a
    # final decision — "so long as the admin has not accepted the submission"
    # (client). approved / published / rejected are final and lock it.
    AUTHOR_EDITABLE_STATES = (
        'pending', 'in_review', 'with_editor', 'revision_requested', 'revised',
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='submissions'
    )
    journal = models.ForeignKey(
        Journal,
        on_delete=models.CASCADE,
        related_name='submissions'
    )
    title = models.CharField(max_length=300, blank=True, help_text="Title will be extracted from final document")
    document = models.FileField(
        upload_to='submissions/',
        help_text="Upload your article in Word document format (.docx)"
    )
    cover_letter = models.TextField(
        blank=True,
        help_text="Optional cover letter or notes for the editor"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # For blind peer review - anonymized identifier
    anonymized_identifier = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        help_text="Auto-generated anonymous identifier for blind review"
    )

    # For tracking the published article
    published_article = models.OneToOneField(
        Article,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_submission'
    )

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.title} by {self.author.get_full_name() or self.author.email}"

    def get_absolute_url(self):
        return reverse('submission_detail', kwargs={'pk': self.pk})

    def save(self, *args, **kwargs):
        """Generate anonymized identifier on first save"""
        if not self.anonymized_identifier:
            self.anonymized_identifier = self._next_identifier()
        super().save(*args, **kwargs)

    def _next_identifier(self):
        """``MS-2026-0014`` or ``JJEL-2026-0014``, per Site settings.

        Counts this year's submissions, then steps past any ID already taken
        (a deleted submission would otherwise make the count collide).
        """
        year = timezone.now().year
        style = SiteSettings.objects.values_list('manuscript_id_style', flat=True).first()
        prefix = 'MS'
        if style == SiteSettings.ID_STYLE_JOURNAL and self.journal_id:
            prefix = re.sub(r'[^A-Z0-9]', '', (self.journal.abbreviation or '').upper()) or 'MS'
        n = Submission.objects.filter(submitted_at__year=year).count() + 1
        while Submission.objects.filter(anonymized_identifier=f"{prefix}-{year}-{n:04d}").exists():
            n += 1
        return f"{prefix}-{year}-{n:04d}"

    @property
    def is_editable_by_author(self):
        """Whether the author may still edit/replace this submission."""
        return self.status in self.AUTHOR_EDITABLE_STATES

    # -- Blind review: hide the author from reviewers -----------------------

    def is_author_hidden_from(self, user):
        """Whether the author's identity must be hidden from ``user``.

        The author, site staff, and this journal's editorial team always see the
        real identity. A reviewer sees it only if their assignment is *not*
        blinded. Anyone else (including anonymous) is hidden by default, so a
        template that forgets to guard a name can't leak it.
        """
        if not (user and getattr(user, 'is_authenticated', False)):
            return True
        if user == self.author or user.is_staff or user.is_superuser:
            return False
        if self.journal.roles.filter(
            user=user, role__in=JournalRole.EDITORIAL_ROLES
        ).exists():
            return False
        assignment = self.assignments.filter(assigned_to=user).first()
        if assignment:
            return bool(assignment.blinded)
        return True

    def author_label_for(self, user):
        """The author's name for ``user``, or the manuscript code if hidden."""
        if self.is_author_hidden_from(user):
            return self.anonymized_identifier
        return self.author.get_full_name() or self.author.email

    # -- Review rounds ------------------------------------------------------

    @property
    def current_round(self):
        """The latest review round, if any."""
        return self.review_rounds.order_by('-number').first()

    def open_new_round(self, opened_by=None):
        """Open the next review round (closing any still-open one)."""
        last = self.current_round
        if last and last.closed_at is None:
            last.closed_at = timezone.now()
            last.save(update_fields=['closed_at'])
        number = (last.number + 1) if last else 1
        return self.review_rounds.create(number=number, opened_by=opened_by)

    @property
    def has_review_copy(self):
        """Whether a reviewer-ready (de-identified) copy exists."""
        return self.document_versions.filter(is_review_copy=True).exists()

    # -- Publication fee ----------------------------------------------------

    @property
    def active_fee(self):
        """The journal's active publication fee, or None if there's no charge."""
        fee = getattr(self.journal, 'fee', None)
        if fee and fee.is_active and fee.amount and fee.amount > 0:
            return fee
        return None

    @property
    def is_paid(self):
        """Whether the publication fee is settled (paid or waived)."""
        return self.payments.filter(kind=Payment.PUBLICATION, status__in=Payment.SETTLED).exists()

    @property
    def requires_payment(self):
        """Whether publication is currently blocked pending a fee."""
        return self.active_fee is not None and not self.is_paid

    # -- Processing fee (charged on submission) -----------------------------

    @property
    def submission_fee_payments(self):
        """Newest first. Empty when no fee applied on the day it was submitted,
        so changing a journal's fee never affects manuscripts already in."""
        return [p for p in self.payments.all() if p.kind == Payment.SUBMISSION]

    @property
    def submission_fee_due(self):
        """The unpaid processing-fee payment holding this manuscript back, or None."""
        rows = self.submission_fee_payments
        if not rows or self.status == 'rejected' or any(p.status in Payment.SETTLED for p in rows):
            return None
        return rows[0]

    @property
    def current_assignments(self):
        """Get all active assignments for this submission"""
        return self.assignments.filter(status='active')

    @property
    def reviewers(self):
        """Get all assigned reviewers"""
        return self.assignments.filter(role='reviewer', status='active')

    @property
    def editors(self):
        """Get all assigned editors"""
        return self.assignments.filter(role='editor', status='active')


class GuestReviewer(models.Model):
    """
    Represents external reviewers who don't have accounts on the platform.
    Admin can add them and send review invitations via email.
    """
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    affiliation = models.CharField(
        max_length=300,
        blank=True,
        help_text="Institution or organization affiliation"
    )
    expertise_areas = models.TextField(
        blank=True,
        help_text="Areas of expertise (comma-separated)"
    )
    invitation_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text="Unique token for accessing the platform"
    )
    token_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Token expiration date"
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this guest reviewer can receive new assignments"
    )
    journals = models.ManyToManyField(
        'Journal', blank=True, related_name='guest_reviewers',
        help_text="Journals this person reviews for."
    )
    on_leave_until = models.DateField(
        null=True, blank=True, help_text="Not available for new reviews until this date."
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_guest_reviewers'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"

    def get_full_name(self):
        """Return full name of the guest reviewer"""
        return f"{self.first_name} {self.last_name}".strip()

    def save(self, *args, **kwargs):
        """Set token expiration on creation"""
        if not self.pk and not self.token_expires_at:
            # Token expires in 90 days by default
            self.token_expires_at = timezone.now() + timedelta(days=90)
        super().save(*args, **kwargs)

    def regenerate_token(self):
        """Generate a new invitation token"""
        self.invitation_token = uuid.uuid4()
        self.token_expires_at = timezone.now() + timedelta(days=90)
        self.save()

    def is_token_valid(self):
        """Check if the invitation token is still valid"""
        if not self.is_active:
            return False
        if self.token_expires_at and timezone.now() > self.token_expires_at:
            return False
        return True


class ReviewRound(models.Model):
    """
    One round of peer review on a submission.

    A submission may go through several rounds: reviewers report, the author
    revises, the editor sends it back out. Grouping assignments under a round
    makes the second round distinguishable from the first in the history.
    """
    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name='review_rounds'
    )
    number = models.PositiveIntegerField()
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='review_rounds_opened'
    )

    class Meta:
        ordering = ['submission', 'number']
        unique_together = ('submission', 'number')

    def __str__(self):
        return f"{self.submission.anonymized_identifier} — round {self.number}"


class Assignment(models.Model):
    """
    Tracks reviewer and editor assignments to submissions.
    Supports both regular users and guest reviewers.
    """
    ROLE_CHOICES = (
        ('reviewer', 'Reviewer'),
        ('editor', 'Editor'),
    )

    STATUS_CHOICES = (
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('declined', 'Declined'),
    )

    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name='assignments'
    )
    # Either assigned_to OR guest_reviewer must be set (not both)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assigned_submissions',
        null=True,
        blank=True,
        help_text="Regular user assigned to review"
    )
    guest_reviewer = models.ForeignKey(
        'GuestReviewer',
        on_delete=models.CASCADE,
        related_name='assignments',
        null=True,
        blank=True,
        help_text="Guest reviewer assigned to review"
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assignments_made'
    )
    review_round = models.ForeignKey(
        ReviewRound,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assignments',
        help_text="Which review round this assignment belongs to"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    assigned_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, help_text="Notes about this assignment")

    # For guest reviewer access
    access_token = models.CharField(
        max_length=100,
        unique=True,
        blank=True,
        null=True,
        help_text="Unique access token for guest reviewers"
    )

    # For blind peer review
    blinded = models.BooleanField(
        default=True,
        help_text="Whether author information should be hidden from reviewer"
    )

    # Reviewer's feedback
    feedback = models.TextField(blank=True, help_text="Feedback from reviewer/editor")
    recommendation = models.CharField(
        max_length=50,
        blank=True,
        choices=(
            ('approve', 'Approve for Publication'),
            ('minor_revision', 'Minor Revisions Needed'),
            ('major_revision', 'Major Revisions Needed'),
            ('reject', 'Reject'),
        )
    )
    amended_document = models.FileField(
        upload_to='amended_documents/',
        blank=True,
        null=True,
        help_text="Amended document with reviewer's annotations and corrections"
    )

    class Meta:
        ordering = ['-assigned_at']

    def __str__(self):
        reviewer_name = self.reviewer_name
        return f"{self.get_role_display()}: {reviewer_name} for {self.submission.title}"

    def save(self, *args, **kwargs):
        """Generate access token for guest reviewers"""
        if self.guest_reviewer and not self.access_token:
            # Generate a unique access token for guest reviewers
            self.access_token = str(uuid.uuid4())
        super().save(*args, **kwargs)

    def clean(self):
        """Validate that either assigned_to or guest_reviewer is set, but not both"""
        from django.core.exceptions import ValidationError
        if not self.assigned_to and not self.guest_reviewer:
            raise ValidationError("Either assigned_to or guest_reviewer must be set.")
        if self.assigned_to and self.guest_reviewer:
            raise ValidationError("Cannot assign both a user and a guest reviewer.")

    @property
    def reviewer_name(self):
        """Return the name of the reviewer (user or guest)"""
        if self.assigned_to:
            return self.assigned_to.get_full_name() or self.assigned_to.email
        elif self.guest_reviewer:
            return self.guest_reviewer.get_full_name()
        return "Unknown Reviewer"

    @property
    def reviewer_email(self):
        """Return the email of the reviewer (user or guest)"""
        if self.assigned_to:
            return self.assigned_to.email
        elif self.guest_reviewer:
            return self.guest_reviewer.email
        return None

    @property
    def is_guest_assignment(self):
        """Check if this is a guest reviewer assignment"""
        return self.guest_reviewer is not None

    def complete(self, feedback='', recommendation=''):
        """Mark assignment as completed"""
        self.status = 'completed'
        self.completed_at = timezone.now()
        if feedback:
            self.feedback = feedback
        if recommendation:
            self.recommendation = recommendation
        self.save()


class SubmissionMessage(models.Model):
    """
    A message in one private thread about a submission.

    Every thread is between the journal's editors and *one* other party, so
    blind review holds: the author never sees a reviewer's thread and a
    reviewer never sees the author's or another reviewer's. ``thread`` is
    ``author``, ``user-<id>`` / ``guest-<id>`` for a reviewer, or ``office``
    for notes only editors can read.
    """
    THREAD_AUTHOR = 'author'
    THREAD_OFFICE = 'office'

    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    thread = models.CharField(max_length=30, default=THREAD_OFFICE, db_index=True)
    from_editor = models.BooleanField(default=True)
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_messages',
        null=True, blank=True,
    )
    guest_sender = models.ForeignKey(
        'GuestReviewer', on_delete=models.CASCADE, null=True, blank=True, related_name='sent_messages'
    )
    # If recipient is null, it's a group message visible to all participants
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_messages',
        null=True,
        blank=True,
        help_text="Leave empty for group message"
    )
    content = models.TextField()
    attachment = models.FileField(
        upload_to='chat_attachments/',
        blank=True,
        null=True,
        help_text="Optional file attachment"
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        who = self.sender.email if self.sender_id else (self.guest_sender.email if self.guest_sender_id else '?')
        return f"Message from {who} in {self.thread}"


class DocumentVersion(models.Model):
    """
    Tracks different versions of documents uploaded during the review process.
    """
    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name='document_versions'
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='uploaded_documents'
    )
    document = models.FileField(upload_to='submissions/versions/')
    version_number = models.PositiveIntegerField()
    notes = models.TextField(blank=True, help_text="Notes about this version")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_final = models.BooleanField(
        default=False,
        help_text="Mark as the final approved version"
    )
    is_review_copy = models.BooleanField(
        default=False,
        help_text="A Chief-Editor-prepared, de-identified copy that reviewers "
                  "download. Reviewers only ever see review copies, never the "
                  "author's original upload."
    )

    class Meta:
        ordering = ['-version_number']
        unique_together = ['submission', 'version_number']

    def __str__(self):
        return f"{self.submission.title} - Version {self.version_number}"

    def save(self, *args, **kwargs):
        if not self.version_number:
            # Auto-increment version number
            last_version = DocumentVersion.objects.filter(
                submission=self.submission
            ).order_by('-version_number').first()
            self.version_number = (last_version.version_number + 1) if last_version else 1
        super().save(*args, **kwargs)


class SubmissionLog(models.Model):
    """
    Activity log for tracking all actions on a submission.
    """
    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name='logs'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    action = models.CharField(max_length=255)
    details = models.JSONField(
        default=dict,
        blank=True,
        help_text="Additional details about this action"
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.submission.title} - {self.action} at {self.timestamp}"


################### End Submission Workflow Models #########################


################### Volunteer Reviewer Applications #########################

class ReviewerApplication(models.Model):
    """
    A public application to become a volunteer peer reviewer.

    Anyone may apply without an account. An editor reviews the application and,
    on approval, turns the applicant into either a full login account (a
    ``CustomUser`` with ``Profile.is_reviewer``) or a token-based
    :class:`GuestReviewer` — reusing the existing guest-invite machinery.
    """
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    )

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    affiliation = models.CharField(
        max_length=300, blank=True,
        help_text="Institution or organization"
    )
    position = models.CharField(
        max_length=200, blank=True,
        help_text="Role or title, e.g. Senior Lecturer"
    )
    qualifications = models.TextField(
        blank=True,
        help_text="Degrees, publications, relevant experience"
    )
    expertise_areas = models.TextField(
        blank=True,
        help_text="Areas of expertise (comma-separated)"
    )
    journals_of_interest = models.ManyToManyField(
        Journal, blank=True, related_name='reviewer_applications'
    )
    cv = models.FileField(upload_to='reviewer_cvs/', blank=True, null=True)
    statement = models.TextField(
        blank=True,
        help_text="A short statement of interest"
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewer_applications_reviewed'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    # Set when an approved applicant is turned into an account or guest reviewer.
    created_user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewer_application'
    )
    guest_reviewer = models.OneToOneField(
        GuestReviewer, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewer_application'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_full_name()} ({self.email}) — {self.get_status_display()}"

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def expertise_list(self):
        return [a.strip() for a in self.expertise_areas.split(',') if a.strip()]


################### End Volunteer Reviewer Applications #########################


################### Publication Fees & Payments #########################

class JournalFee(models.Model):
    """What a journal charges authors: a processing fee on submission, a
    publication fee on acceptance, either, or neither. Set in the console."""
    journal = models.OneToOneField(Journal, on_delete=models.CASCADE, related_name='fee')
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text="Amount charged on acceptance, before publication."
    )
    currency = models.CharField(max_length=3, default='NGN')
    is_active = models.BooleanField(
        default=True,
        help_text="Uncheck to publish this journal free of charge."
    )
    submission_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text="Amount charged on submission, before editors look at the manuscript."
    )
    submission_active = models.BooleanField(default=False, help_text="Charge the processing fee.")
    note = models.TextField(blank=True, help_text="Shown on the journal's fees page, e.g. who can ask for a waiver.")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.journal.name}: {self.currency} {self.amount}"

    @property
    def submission_charge(self):
        """The processing fee to charge now, or None. Never charged while online
        payment is off: authors would be stuck with no way to pay."""
        on = self.submission_active and self.submission_amount > 0 and settings.PAYSTACK_SECRET_KEY
        return self.submission_amount if on else None


class Payment(models.Model):
    """One attempt to pay a submission's processing or publication fee (via Paystack)."""
    SUBMISSION, PUBLICATION = 'submission', 'publication'
    KIND_CHOICES = ((SUBMISSION, 'Processing fee'), (PUBLICATION, 'Publication fee'))
    SETTLED = ('success', 'waived')
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
        ('waived', 'Waived'),
    )

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name='payments'
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments'
    )
    kind = models.CharField(max_length=12, choices=KIND_CHOICES, default=PUBLICATION)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='NGN')

    # Our own reference, sent to Paystack; unique so webhooks are idempotent.
    reference = models.CharField(max_length=100, unique=True)
    paystack_reference = models.CharField(max_length=100, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    paid_at = models.DateTimeField(null=True, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)

    waived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='payments_waived'
    )
    waiver_reason = models.CharField(max_length=300, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.reference} — {self.get_status_display()} ({self.currency} {self.amount})"

    @property
    def amount_kobo(self):
        """Paystack works in the currency's minor unit (kobo for NGN)."""
        return int(self.amount * 100)


################### End Publication Fees & Payments #########################


class EmailTemplate(models.Model):
    """An edited version of one of the system's automatic emails.

    The defaults live in code (``journalapp.emails.REGISTRY``); a row here only
    exists once someone edits a template. ``journal`` null means the edit
    applies to every journal; a row with a journal overrides it for that one.
    """
    key = models.CharField(max_length=60)
    journal = models.ForeignKey(
        Journal, on_delete=models.CASCADE, null=True, blank=True, related_name='email_templates'
    )
    subject = models.CharField(max_length=255)
    body = models.TextField()
    enabled = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+'
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['key', 'journal'], name='uniq_email_template_per_journal'),
            models.UniqueConstraint(fields=['key'], condition=models.Q(journal__isnull=True),
                                    name='uniq_email_template_default'),
        ]

    def __str__(self):
        return f"{self.key} ({self.journal.short_name if self.journal_id else 'all journals'})"


# ============================================================================
# Indexing, proofs and reviewer certificates
# ============================================================================

class IndexingService(models.Model):
    """An index, directory or membership shown on the public site."""
    journal = models.ForeignKey(
        Journal, on_delete=models.CASCADE, null=True, blank=True, related_name='indexing',
        help_text="Leave empty when it covers every journal.")
    name = models.CharField(max_length=120)
    url = models.URLField(blank=True)
    logo = models.ImageField(upload_to='indexing/', blank=True, null=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'pk']

    def __str__(self):
        return self.name


class GalleyProof(models.Model):
    """A typeset PDF sent to the author to check before the article goes live."""
    STATUS_SENT, STATUS_APPROVED, STATUS_CHANGES = 'sent', 'approved', 'changes'
    STATUS_CHOICES = (
        (STATUS_SENT, 'With the author'),
        (STATUS_APPROVED, 'Approved by the author'),
        (STATUS_CHANGES, 'Author asked for corrections'),
    )

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='proofs')
    file = models.FileField(upload_to='proofs/')
    note = models.TextField(blank=True, help_text="Editor's note to the author")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_SENT)
    author_note = models.TextField(blank=True)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    sent_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-pk']

    def __str__(self):
        return f'Proof of {self.article} ({self.get_status_display()})'


class ReviewCertificate(models.Model):
    """Proof that someone completed a review, checkable by its code.

    It never names the manuscript: reviews are blind, and a certificate that
    did would tell the author who reviewed them.
    """
    ALPHABET = '23456789ABCDEFGHJKMNPQRSTUVWXYZ'   # no 0/O, 1/I/L

    assignment = models.OneToOneField(Assignment, on_delete=models.CASCADE, related_name='certificate')
    code = models.CharField(max_length=9, unique=True)
    reviewer_name = models.CharField(max_length=210)
    issued_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code

    @classmethod
    def for_assignment(cls, assignment):
        """The certificate for a completed review, issued the first time it's asked for."""
        import secrets
        if assignment.role != 'reviewer' or assignment.status != 'completed':
            return None
        existing = cls.objects.filter(assignment=assignment).first()
        if existing:
            return existing
        while True:
            raw = ''.join(secrets.choice(cls.ALPHABET) for _ in range(8))
            code = f'{raw[:4]}-{raw[4:]}'
            if not cls.objects.filter(code=code).exists():
                break
        return cls.objects.get_or_create(
            assignment=assignment, defaults={'code': code, 'reviewer_name': assignment.reviewer_name})[0]

    @classmethod
    def find(cls, code):
        """Look a code up as typed: any case, with or without the dash."""
        raw = ''.join(c for c in (code or '').upper() if c.isalnum())
        if len(raw) != 8:
            return None
        return (cls.objects.filter(code=f'{raw[:4]}-{raw[4:]}', assignment__status='completed')
                .select_related('assignment__submission__journal').first())
