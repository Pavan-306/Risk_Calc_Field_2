from django import forms
from django.core.validators import RegexValidator

from .models import Form as FormModel, FormField, TicketProcess
from .validators import validate_uploaded_file


# -------------------------------------------------
# CALCULATED FIELD LABELS (MUST MATCH ADMIN EXACTLY)
# -------------------------------------------------
CALCULATED_LABELS = {
    "Inherent Risk level (calculated)",
    "Residual Risk level (calculated)",
    "Overall Control Effectiveness (calculated)",
}


# -------------------------------------------------
# DYNAMIC FIELD INJECTION
# -------------------------------------------------
def add_fields_to_form(
    django_form,
    form_obj: FormModel,
    role=None,
    initial_map=None,
    exclude_labels=None,
    readonly=False,
):
    """
    role = None   -> START FORM (ONLY Risk Representative fields)
    role = value  -> APPROVAL STAGE (ONLY that role fields)
    """

    initial_map = initial_map or {}
    exclude_labels = exclude_labels or set()

    # -------------------------------------------------
    # 🔐 FIELD VISIBILITY LOGIC (CORE FIX)
    # -------------------------------------------------
    if role is None:
        # Start form → ONLY Risk Representative fields
        qs = form_obj.fields.filter(role=FormField.ROLE_USER)
    else:
        # Approval stage → ONLY current role fields
        qs = form_obj.fields.filter(role=role)

    for ff in qs:
        if ff.hidden or ff.label in exclude_labels:
            continue

        key = str(ff.id)
        init = (
            initial_map.get(key)
            or initial_map.get(ff.label)
            or ff.default_value
            or None
        )

        required = bool(ff.required) and not readonly
        label = ff.label.strip() if ff.label and ff.label.strip() else "Attachment"

        kwargs = dict(
            label=label,
            required=required,
            help_text=ff.help_text,
            initial=init,
        )

        if ff.regex:
            kwargs["validators"] = [RegexValidator(ff.regex)]

        # ---------- FIELD TYPES ----------
        if ff.field_type == FormField.TEXT:
            field = forms.CharField(**kwargs)

        elif ff.field_type == FormField.TEXTAREA:
            field = forms.CharField(
                widget=forms.Textarea(attrs={"rows": 4}),
                **kwargs,
            )

        elif ff.field_type == FormField.SELECT:
            choices = [
                (c.strip(), c.strip())
                for c in (ff.choices or "").split(",")
                if c.strip()
            ]
            field = forms.ChoiceField(choices=choices, **kwargs)

        elif ff.field_type == FormField.FILE:
            field = forms.FileField(
                validators=[validate_uploaded_file],
                required=required,
            )

        else:
            field = forms.CharField(**kwargs)

        # ---------- ADD FIELD ----------
        django_form.fields[key] = field

        # ---------- CALCULATED FIELDS ----------
        if ff.label in CALCULATED_LABELS:
            field.required = False
            field.widget.attrs["readonly"] = True
            field.widget.attrs["disabled"] = True
            field.widget.attrs["data-calculated"] = "true"

            # Hidden POST-safe mirror field
            django_form.fields[f"{key}__hidden"] = forms.CharField(
                required=False,
                initial=init,
                widget=forms.HiddenInput(),
            )

        elif ff.readonly or readonly:
            field.required = False
            field.widget.attrs["readonly"] = True


# -------------------------------------------------
# APPROVAL FORM
# -------------------------------------------------
class ApprovalForm(forms.ModelForm):
    class Meta:
        model = TicketProcess
        fields = []