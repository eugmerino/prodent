from django import forms
from django.contrib.auth.forms import UserCreationForm as DjangoUserCreationForm

from .models import Role, TITLE_CHOICES, User, UserProfile

# Clases Tailwind reutilizadas en los widgets de este módulo. Se definen
# aquí (no como dependencia nueva, solo constantes) para no repetir la
# misma cadena larga en cada campo y mantener un único lugar donde
# ajustar el estilo de los formularios de ProDent.
INPUT_CLASSES = (
    'block w-full rounded-lg border border-black/10 bg-white px-3.5 py-2.5 '
    'text-sm text-prodent-navy placeholder:text-prodent-gray '
    'focus:border-prodent-blue focus:outline-none focus:ring-2 focus:ring-prodent-blue/30'
)
CHECKBOX_CLASSES = (
    'h-4 w-4 rounded border-black/20 text-prodent-blue focus:ring-prodent-blue/40'
)


class StyledFieldsMixin:
    """Aplica las clases Tailwind de ProDent a los widgets del formulario
    según su tipo, sin tener que repetirlas campo por campo.

    También pone el placeholder de cada campo a partir de `PLACEHOLDERS`
    (definido por cada form hijo): en vez de un texto de ayuda aparte
    debajo del campo, la info/ejemplo vive directo dentro del input,
    donde alguien no técnico la ve sin tener que buscarla.
    """

    PLACEHOLDERS = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault('class', CHECKBOX_CLASSES)
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                widget.attrs.setdefault('class', CHECKBOX_CLASSES)
            elif isinstance(widget, forms.PasswordInput):
                # Espacio extra a la derecha para el botón de "mostrar
                # contraseña" (ver templates/pages/users/form.html) sin
                # que el texto tipeado quede debajo del ícono.
                widget.attrs.setdefault('class', INPUT_CLASSES + ' pr-10')
            elif not isinstance(widget, (forms.RadioSelect,)):
                widget.attrs.setdefault('class', INPUT_CLASSES)

            if name in self.PLACEHOLDERS:
                widget.attrs.setdefault('placeholder', self.PLACEHOLDERS[name])


class UserCreationForm(StyledFieldsMixin, DjangoUserCreationForm):
    """Alta de un usuario del sistema desde el frontend de ProDent.

    Nota de seguridad: a propósito NO expone `is_staff` ni `is_superuser`
    (eso sigue siendo exclusivo del admin de Django). Desde aquí solo se
    puede crear personal "normal" y asignarle roles/permisos vía Role.
    """

    email = forms.EmailField(required=True, label='Correo electrónico')
    # Título y profesión/cargo no son campos de auth.User: viven en
    # UserProfile (ver users/models.py) — por eso se guardan a mano en
    # save(), no vía Meta.fields.
    title = forms.ChoiceField(label='Título', choices=TITLE_CHOICES, required=False)
    job_title = forms.CharField(label='Profesión o cargo', required=True)
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Roles',
    )

    class Meta(DjangoUserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')
        labels = {
            'username': 'Usuario',
            'first_name': 'Nombre',
            'last_name': 'Apellido',
        }

    PLACEHOLDERS = {
        'username': 'Ej. jperez',
        'first_name': 'Ej. Juan',
        'last_name': 'Ej. Pérez',
        'email': 'Ej. nombre@clinica.com',
        'job_title': 'Ej. Odontóloga General, Recepcionista',
        'password1': 'Mínimo 8 caracteres',
        'password2': 'Repite la contraseña anterior',
    }

    # Nota UX: no hace falta setear `autofocus` en "username" a mano —
    # `BaseUserCreationForm.__init__` (Django) ya se lo pone al campo
    # USERNAME_FIELD del modelo. Confirmado leyendo la fuente instalada;
    # se documenta acá para que quede claro por qué este form no lo
    # define explícito (UserEditForm sí lo hace a mano, porque ahí no se
    # hereda de BaseUserCreationForm).

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.groups.set(self.cleaned_data['roles'])
            UserProfile.objects.update_or_create(
                user=user,
                defaults={
                    'title': self.cleaned_data['title'],
                    'job_title': self.cleaned_data['job_title'],
                },
            )
        return user


class UserEditForm(StyledFieldsMixin, forms.ModelForm):
    """Edición de un usuario existente: datos personales, estado y roles.

    El "Usuario" (username) sí se puede modificar acá — Django valida su
    unicidad excluyendo automáticamente la instancia actual (ModelForm),
    así que renombrar a alguien no choca con su propio registro.

    No incluye contraseña (eso se maneja aparte, vía el admin o un futuro
    flujo de "restablecer contraseña") ni is_staff/is_superuser.
    """

    # Redeclarado como obligatorio (igual que en UserCreationForm): el
    # campo del modelo User tiene blank=True porque Django lo trata como
    # opcional por defecto, pero en ProDent todo usuario necesita un
    # correo para poder recuperar acceso más adelante.
    email = forms.EmailField(required=True, label='Correo electrónico')
    title = forms.ChoiceField(label='Título', choices=TITLE_CHOICES, required=False)
    job_title = forms.CharField(label='Profesión o cargo', required=True)
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Roles',
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'is_active')
        labels = {
            'username': 'Usuario',
            'first_name': 'Nombre',
            'last_name': 'Apellido',
            'email': 'Correo electrónico',
            'is_active': 'Usuario activo',
        }

    PLACEHOLDERS = {
        'username': 'Ej. jperez',
        'first_name': 'Ej. Juan',
        'last_name': 'Ej. Pérez',
        'email': 'Ej. nombre@clinica.com',
        'job_title': 'Ej. Odontóloga General, Recepcionista',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs['autofocus'] = True
        if self.instance.pk:
            self.fields['roles'].initial = self.instance.groups.all()
            profile = getattr(self.instance, 'profile', None)
            if profile is not None:
                self.fields['title'].initial = profile.title
                self.fields['job_title'].initial = profile.job_title

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.groups.set(self.cleaned_data['roles'])
            UserProfile.objects.update_or_create(
                user=user,
                defaults={
                    'title': self.cleaned_data['title'],
                    'job_title': self.cleaned_data['job_title'],
                },
            )
        return user


class RoleForm(StyledFieldsMixin, forms.ModelForm):
    """Alta/edición de un rol (auth.Group). Los permisos NO se renderizan
    con el widget por defecto de este campo: la vista los agrupa por app
    (ver users/views.py::_grouped_permissions) y la plantilla los pinta a
    mano, por eso aquí se excluyen de `fields`.
    """

    class Meta:
        model = Role
        fields = ('name',)
        labels = {'name': 'Nombre del rol'}

    PLACEHOLDERS = {
        'name': 'Ej. Odontólogo, Recepción, Administrador',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Único campo real del form (los permisos se pintan aparte, ver
        # _grouped_permissions en views.py) — es el que debe recibir el
        # foco al abrir el modal, tanto en alta como en edición.
        self.fields['name'].widget.attrs['autofocus'] = True
