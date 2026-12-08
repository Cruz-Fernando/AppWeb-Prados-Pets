from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.usuarios.permissions import filtro_veterinarios

from .models import Cita, hora_fin_por_defecto


# Cuándo recordar la próxima vacuna (pantalla Recordatorios). Lo que más se usa:
# refuerzo de cachorro a las 3 semanas y la anual.
INTERVALOS_VACUNA = [
    (21, "En 3 semanas"),
    (30, "En 1 mes"),
    (90, "En 3 meses"),
    (180, "En 6 meses"),
    (365, "En 1 año"),
]


class CitaForm(forms.ModelForm):
    """
    HU06-fix / SW-04:
      - buscar_mascota: campo de texto libre visible; el id real va en
        un HiddenInput que el JS rellena tras elegir del dropdown AJAX.
      - tipo_servicio: Select con los choices del modelo.
      - fecha: atributo min=hoy para bloqueo en el navegador.
      - hora_fin: exigida como requerida obligatoria.
    """

    buscar_mascota = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Escribe nombre de la mascota o teléfono del dueño…",
            "autocomplete": "off",
            "id": "buscar_mascota_input",
        }),
        label="Buscar mascota",
    )

    # Solo aplica a vacunación; si no se envía, queda el valor del modelo (1 año).
    intervalo_recordatorio_dias = forms.TypedChoiceField(
        choices=INTERVALOS_VACUNA,
        coerce=int,
        required=False,
        empty_value=365,
        initial=365,
        label="Recordar la próxima vacuna",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Cita
        fields = ["mascota", "veterinario", "tipo_servicio", "fecha", "hora_inicio", "hora_fin",
                  "intervalo_recordatorio_dias"]
        widgets = {
            "mascota": forms.HiddenInput(attrs={"id": "id_mascota_hidden"}),
            "veterinario": forms.Select(attrs={"class": "form-control"}),
            "tipo_servicio": forms.Select(attrs={"class": "form-control"}),
            "fecha": forms.DateInput(attrs={"type": "date", "class": "form-control", "id": "id_fecha"}),
            "hora_inicio": forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
            "hora_fin": forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].widget.attrs["min"] = timezone.localdate().isoformat()
        self.fields["mascota"].required = True
        # BUG-04: si se deja vacía, se asume hora de inicio + 30 min
        self.fields["hora_fin"].required = False
        # Opción vacía en español (la de Django 6.1 sale como "- Select an option -")
        self.fields["veterinario"].queryset = (
            get_user_model().objects.filter(filtro_veterinarios(), estado="activo")
            .order_by("nombre_completo", "username")
        )
        self.fields["veterinario"].empty_label = "Selecciona un veterinario"

    def clean_fecha(self):
        fecha = self.cleaned_data.get("fecha")
        if fecha and fecha < timezone.localdate():
            raise ValidationError(
                "No se pueden agendar citas en fechas pasadas. Selecciona hoy o una fecha futura."
            )
        return fecha

    def clean(self):
        cleaned = super().clean()
        veterinario = cleaned.get("veterinario")
        fecha = cleaned.get("fecha")
        hora_inicio = cleaned.get("hora_inicio")
        hora_fin = cleaned.get("hora_fin")
        if hora_inicio and not hora_fin:
            hora_fin = cleaned["hora_fin"] = hora_fin_por_defecto(hora_inicio)

        # 1. Validar que hora_fin sea estrictamente mayor a hora_inicio
        if hora_inicio and hora_fin and hora_fin <= hora_inicio:
            raise ValidationError(
                "La hora de finalización debe ser mayor que la hora de inicio."
            )

        # 2. Validaciones de traslape por intervalo (PC-07 / SW-04)
        if veterinario and fecha and hora_inicio and hora_fin:
            conflicto = Cita.objects.filter(
                veterinario=veterinario,
                fecha=fecha,
                hora_inicio__lt=hora_fin,
                hora_fin__gt=hora_inicio,
            ).exclude(estado="cancelada")

            if self.instance.pk:
                conflicto = conflicto.exclude(pk=self.instance.pk)

            if conflicto.exists():
                raise ValidationError(
                    f"El veterinario {veterinario} ya tiene una cita agendada en ese rango horario "
                    f"el {fecha}. Elige otro rango de horas u otro veterinario."
                )
        return cleaned