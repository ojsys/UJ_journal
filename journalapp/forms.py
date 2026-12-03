from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
from django.contrib.auth.models import User
from .models import Profile, Department, ReviewerApplication

User = get_user_model()


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=30)
    last_name = forms.CharField(max_length=30)
    department = forms.ModelChoiceField(queryset=Department.objects.all(), required=True)
    
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'password1', 'password2']
    
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        
        if commit:
            user.save()
            
            # Get the department from the form
            department = self.cleaned_data.get('department')
            
            # Check if a profile already exists for this user
            try:
                profile = Profile.objects.get(user=user)
                # Update existing profile
                profile.department = department
                profile.save()
            except Profile.DoesNotExist:
                # Create new profile if it doesn't exist
                Profile.objects.create(user=user, department=department)
                
        return user


################### Submission Workflow Forms #########################


################### Guest Reviewer Forms #########################


################### End Guest Reviewer Forms #########################


################### End Submission Workflow Forms #########################

################### Journal Role Forms #########################


################### End Journal Role Forms #########################


################### Journal Content Forms (rubrics + checklist) #########################


################### End Journal Content Forms #########################


################### Volunteer Reviewer Application Forms #########################

class ReviewerApplicationForm(forms.ModelForm):
    """Public form for volunteering as a peer reviewer (no account required)."""

    # Honeypot: a real person leaves this empty; bots tend to fill every field.
    # It's visually hidden in the template and rejected server-side if filled.
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'tabindex': '-1', 'autocomplete': 'off', 'class': 'uj-hp',
        }),
        label='Leave this field blank',
    )

    class Meta:
        model = ReviewerApplication
        fields = [
            'first_name', 'last_name', 'email', 'affiliation', 'position',
            'qualifications', 'expertise_areas', 'journals_of_interest',
            'cv', 'statement',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@institution.edu'}),
            'affiliation': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'University of Jos'}),
            'position': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Senior Lecturer'}),
            'qualifications': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Degrees, key publications, review experience...'}),
            'expertise_areas': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'e.g. Applied Linguistics, Phonology (comma-separated)'}),
            'journals_of_interest': forms.CheckboxSelectMultiple(),
            'cv': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.doc,.docx'}),
            'statement': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Why would you like to review for us?'}),
        }
        help_texts = {
            'expertise_areas': 'Separate areas with commas.',
            'journals_of_interest': 'Optional — which journals you would like to review for.',
            'cv': 'Optional — PDF or Word document.',
        }

    def clean_website(self):
        if self.cleaned_data.get('website'):
            raise forms.ValidationError('Spam detected.')
        return ''

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        # Block a second application while one is still pending.
        if ReviewerApplication.objects.filter(email__iexact=email, status='pending').exists():
            raise forms.ValidationError(
                'You already have an application under review. We will be in touch soon.'
            )
        return email

    def clean_cv(self):
        cv = self.cleaned_data.get('cv')
        if cv:
            ext = cv.name.split('.')[-1].lower()
            if ext not in ['pdf', 'doc', 'docx']:
                raise forms.ValidationError('CV must be a PDF or Word document.')
            if cv.size > 10 * 1024 * 1024:
                raise forms.ValidationError('File size must be under 10MB.')
        return cv


################### End Volunteer Reviewer Application Forms #########################


################### Publication Fee Form #########################


################### End Publication Fee Form #########################
