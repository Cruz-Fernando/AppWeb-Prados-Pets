from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password

from .models import Rol, Usuario
from .modulos import CHOICES_MODULOS, TODAS_LAS_CLAVES, normalizar_modulos


class RolForm(forms.ModelForm):
    modulos = forms.MultipleChoiceField(
        choices=CHOICES_MODULOS,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Módulos habilitados",
        help_text="Marca los módulos a los que podrán entrar los usuarios con este rol.",
    )

    class Meta:
        model = Rol
        fields = ["nombre_rol", "descripcion", "modulos"]
        widgets = {
            "nombre_rol": forms.TextInput(
                attrs={"class": "app-input", "placeholder": "Ej. veterinario, groomer, auxiliar"}
            ),
            "descripcion": forms.Textarea(
                attrs={"class": "app-input", "rows": 2, "placeholder": "Funciones principales de este rol"}
            ),
        }
        labels = {
            "nombre_rol": "Nombre del rol",
            "descripcion": "Descripción",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["modulos"].initial = list(self.instance.modulos_activos)

    def clean_nombre_rol(self):
        nombre = (self.cleaned_data.get("nombre_rol") or "").strip()
        if not nombre:
            raise forms.ValidationError("El nombre del rol es obligatorio.")
        duplicado = Rol.objects.filter(nombre_rol__iexact=nombre)
        if self.instance and self.instance.pk:
            duplicado = duplicado.exclude(pk=self.instance.pk)
        if duplicado.exists():
            raise forms.ValidationError("Ya existe un rol con ese nombre.")
        return nombre

    def clean_modulos(self):
        return normalizar_modulos(self.cleaned_data.get("modulos"))

    def save(self, commit=True):
        rol = super().save(commit=False)
        if rol.es_administrador:
            rol.modulos = list(TODAS_LAS_CLAVES)
        else:
            rol.modulos = list(self.cleaned_data.get("modulos") or [])
        if commit:
            rol.save()
        return rol


class UsuarioRolForm(forms.ModelForm):
    """
    Edición de usuario: rol, estado y (solo para el administrador principal Omar)
    cambio opcional de contraseña.
    """

    estado = forms.ChoiceField(
        choices=[("activo", "Activo"), ("inactivo", "Inactivo")],
        widget=forms.Select(attrs={"class": "app-input"}),
        label="Estado",
        help_text="Un usuario en estado 'inactivo' no podrá iniciar sesión.",
    )

    class Meta:
        model = Usuario
        fields = ["id_rol", "estado"]
        widgets = {
            "id_rol": forms.Select(attrs={"class": "app-input"}),
        }
        labels = {
            "id_rol": "Rol",
        }

    def __init__(self, *args, puede_cambiar_clave=False, **kwargs):
        self.puede_cambiar_clave = bool(puede_cambiar_clave)
        super().__init__(*args, **kwargs)
        self.fields["id_rol"].queryset = Rol.objects.order_by("nombre_rol")
        self.fields["id_rol"].empty_label = "Selecciona un rol"
        if self.puede_cambiar_clave:
            self.fields["nueva_password1"] = forms.CharField(
                required=False,
                label="Nueva contraseña",
                widget=forms.PasswordInput(
                    attrs={
                        "class": "app-input",
                        "autocomplete": "new-password",
                        "placeholder": "Déjalo vacío para mantener la actual",
                    }
                ),
            )
            self.fields["nueva_password2"] = forms.CharField(
                required=False,
                label="Confirmar nueva contraseña",
                widget=forms.PasswordInput(
                    attrs={
                        "class": "app-input",
                        "autocomplete": "new-password",
                        "placeholder": "Repite la nueva contraseña",
                    }
                ),
            )

    def clean(self):
        cleaned = super().clean()
        if not self.puede_cambiar_clave:
            return cleaned
        p1 = cleaned.get("nueva_password1") or ""
        p2 = cleaned.get("nueva_password2") or ""
        if p1 or p2:
            if p1 != p2:
                self.add_error("nueva_password2", "Las contraseñas no coinciden.")
            else:
                validate_password(p1, self.instance)
        return cleaned

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.puede_cambiar_clave:
            nueva = self.cleaned_data.get("nueva_password1") or ""
            if nueva:
                usuario.set_password(nueva)
                usuario.guardar_clave_visible(nueva)
        if commit:
            usuario.save()
        return usuario


class UsuarioCreacionForm(UserCreationForm):
    """
    Alta de personal (HU02): el administrador registra a una persona del
    equipo (auxiliar, veterinario, groomer, o cualquier rol creado) con su rol
    desde el primer momento.
    """

    estado = forms.ChoiceField(
        choices=[("activo", "Activo"), ("inactivo", "Inactivo")],
        initial="activo",
        label="Estado",
    )

    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = ("username", "nombre_completo", "telefono", "id_rol", "estado")
        labels = {
            "id_rol": "Rol",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_rol"].queryset = Rol.objects.order_by("nombre_rol")
        self.fields["id_rol"].empty_label = "Selecciona un rol"
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "app-input")

    def save(self, commit=True):
        usuario = super().save(commit=False)
        clave = self.cleaned_data.get("password1") or ""
        if clave:
            usuario.guardar_clave_visible(clave)
        if commit:
            usuario.save()
        return usuario
