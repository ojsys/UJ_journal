"""Fill the reviewer-pool fields from already-approved applications."""
from django.db import migrations


def forwards(apps, schema_editor):
    App = apps.get_model('journalapp', 'ReviewerApplication')
    Profile = apps.get_model('journalapp', 'Profile')
    JournalRole = apps.get_model('journalapp', 'JournalRole')
    for app in App.objects.filter(status='approved').prefetch_related('journals_of_interest'):
        journals = list(app.journals_of_interest.all())
        if app.guest_reviewer_id:
            app.guest_reviewer.journals.add(*journals)
        if app.created_user_id:
            profile, _ = Profile.objects.get_or_create(user_id=app.created_user_id)
            profile.affiliation = profile.affiliation or app.affiliation
            profile.expertise_areas = profile.expertise_areas or app.expertise_areas
            profile.save(update_fields=['affiliation', 'expertise_areas'])
            for j in journals:
                JournalRole.objects.get_or_create(
                    user_id=app.created_user_id, journal=j, role='reviewer',
                    defaults={'granted_by_id': app.reviewed_by_id},
                )


class Migration(migrations.Migration):
    dependencies = [('journalapp', '0019_reviewer_pool')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
