"""Starting text for the About and Privacy pages. Editors change it in the console.

Privacy starts unpublished: the University should read and approve it first.
"""
from django.db import migrations

ABOUT = """
<p>Jos eJournals is the online home of peer-reviewed journals published at the University of Jos, Nigeria. Researchers submit here, editors and reviewers do their work here, and every published article is free for anyone to read and download.</p>
<h2>What we publish</h2>
<p>Each journal has its own scope, editorial board and policies, set out on its own pages. Between them they cover the English language, written and oral literature, and the wider humanities.</p>
<h2>How we work</h2>
<ul>
<li><strong>Peer review.</strong> Manuscripts are reviewed double-blind: reviewers don’t see who wrote a paper, and authors don’t see who reviewed it.</li>
<li><strong>Open access.</strong> There is no charge to read, and no account is needed.</li>
<li><strong>Clear progress.</strong> Authors can see where a manuscript is at every stage.</li>
</ul>
<h2>Who can submit</h2>
<p>Submissions are welcome from researchers at any institution, in Nigeria or abroad. Read the journal’s submission guide first, then create a free account to send your manuscript.</p>
"""

PRIVACY = """
<p>This page explains what personal information this site keeps, why, and who sees it.</p>
<h2>What we keep</h2>
<ul>
<li><strong>Your account:</strong> name, email address and, if you add them, your institution, department, photo and bio.</li>
<li><strong>Your manuscripts:</strong> files, cover letters, messages with the editors, and the record of each decision.</li>
<li><strong>Your reviews,</strong> if you review for us.</li>
<li><strong>Payments:</strong> the amount, date and reference. Card details go directly to Paystack, our payment provider; we never receive them.</li>
</ul>
<h2>Signing in with Google</h2>
<p>If you choose to, Google tells us your name, your email address and an ID for your Google account. We use them only to sign you in.</p>
<h2>Who sees it</h2>
<p>A journal’s editors see the manuscripts sent to that journal and who wrote them. Reviewers receive copies prepared without the author’s name. Published articles show their authors’ names and institutions.</p>
<h2>Cookies and statistics</h2>
<p>We use cookies to keep you signed in and to protect forms. We count how often articles are read and downloaded without recording who read them. If we also use Google Analytics, it runs only after you agree to it.</p>
<h2>Your choices</h2>
<p>You can correct your details on your profile page at any time. To ask for a copy of your information, or to have it removed, write to us using the address on our contact page. Published articles stay part of the scholarly record.</p>
"""


def add(apps, schema_editor):
    Page = apps.get_model('journalapp', 'SitePage')
    for order, (slug, title, content, live) in enumerate(
            [('about', 'About us', ABOUT, True), ('privacy', 'Privacy', PRIVACY, False)]):
        Page.objects.get_or_create(slug=slug, defaults={
            'title': title, 'content': content.strip(), 'is_published': live, 'order': order})


class Migration(migrations.Migration):
    dependencies = [('journalapp', '0026_access_fees_site_pages')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
