from django import forms


class NewsletterForm(forms.Form):
    # A plain form (not a ModelForm), so an existing address doesn't fail the
    # "unique" check and reveal that it is already subscribed.
    email = forms.EmailField(
        max_length=254,
        widget=forms.EmailInput(attrs={"placeholder": "Email address", "aria-label": "Email address", "autocomplete": "email"}),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()
