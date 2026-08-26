from django.contrib.auth.models import Group as DjangoGroup
from django.contrib.auth.models import User as DjangoUser
from django.db import models

# Este módulo NO define un modelo de usuario propio ni un modelo de "rol"
# nuevo: Django ya resuelve autenticación, roles y permisos de forma nativa
# (auth.User + auth.Group + auth.Permission). Duplicar esa lógica violaría
# el principio de backend.md de no reinventar lo que Django ya ofrece.
#
# En su lugar, se usan "proxy models" — mismo modelo y misma tabla, sin
# migraciones de esquema — únicamente para:
#   1) Que "Usuarios" y "Roles" aparezcan agrupados y en español en el
#      admin, bajo la app "users", en lugar de bajo "Autenticación y
#      autorización".
#   2) Poder registrar un ModelAdmin propio para cada uno (ver admin.py)
#      sin tocar el modelo real que usan el resto de apps (AUTH_USER_MODEL
#      sigue siendo auth.User).
#
# Estándar del proyecto: el código (nombres de clases, módulos, variables)
# va en inglés; lo que ve el personal de la clínica (verbose_name, labels,
# textos de templates) va en español — por eso las clases se llaman
# `User`/`Role` pero su `verbose_name` sigue en español.


class User(DjangoUser):
    """Proxy de auth.User: es el modelo de usuario del sistema (personal de
    la clínica). Se administra desde aquí, pero sigue siendo exactamente
    auth.User (mismo login, mismas contraseñas, mismas relaciones)."""

    class Meta:
        proxy = True
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'


class Role(DjangoGroup):
    """Proxy de auth.Group: en ProDent, los roles (Recepción, Odontólogo,
    Administrador, etc.) son Grupos de Django con permisos asignados. Un
    usuario puede tener uno o varios roles, y también permisos sueltos
    asignados directamente (ver User en el admin)."""

    class Meta:
        proxy = True
        verbose_name = 'Rol'
        verbose_name_plural = 'Roles'


# "Título" (Dr./Dra.) y "Profesión o cargo" (Odontóloga General, Recepción,
# etc.) no viven en User: al ser un proxy de auth.User, comparte tabla con
# él y no admite columnas nuevas. Por eso viven en un modelo aparte,
# relacionado 1 a 1 — el patrón estándar de Django para extender datos de
# usuario sin tocar auth.User ni migrar a un AUTH_USER_MODEL propio (un
# cambio mucho más disruptivo que no se justifica solo por estos 2 campos).
#
# Se crea automáticamente para cada Usuario nuevo vía señal (ver
# users/signals.py y UsersConfig.ready() en apps.py), así el resto del
# código puede asumir que `usuario.profile` siempre existe.
TITLE_CHOICES = [
    ('', 'Ninguno'),
    ('Dr.', 'Dr.'),
    ('Dra.', 'Dra.'),
]


class UserProfile(models.Model):
    """Datos del personal que no son parte de auth.User."""

    user = models.OneToOneField(DjangoUser, on_delete=models.CASCADE, related_name='profile')
    title = models.CharField('Título', max_length=4, choices=TITLE_CHOICES, blank=True)
    job_title = models.CharField('Profesión o cargo', max_length=100, blank=True)

    class Meta:
        verbose_name = 'Perfil de usuario'
        verbose_name_plural = 'Perfiles de usuario'

    def __str__(self):
        return f'Perfil de {self.user.username}'
