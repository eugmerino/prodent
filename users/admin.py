from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group, User

from .models import Role, User as UserProxy

# django.contrib.auth ya registra User y Group en el admin por defecto.
# Los des-registramos para reemplazarlos por los proxies de este módulo
# (User, Role), que son el mismo modelo/tabla pero agrupados bajo
# "Usuarios" y con textos en español pensados para ProDent.
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(UserProxy)
class UserAdmin(DjangoUserAdmin):
    """Administración de los usuarios del sistema (personal de la clínica).

    Hereda de UserAdmin: conserva el manejo seguro de contraseñas
    (hasheo, formulario de cambio de contraseña, validadores) y los
    fieldsets nativos de "Información personal" y "Permisos" —en este
    último ya se pueden asignar roles (grupos) y permisos individuales—.
    Solo se ajusta la presentación del listado.
    """

    list_display = (
        'username',
        'get_full_name_display',
        'email',
        'get_roles_display',
        'is_staff',
        'is_active',
    )
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'groups')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    ordering = ('username',)

    @admin.display(description='Nombre completo')
    def get_full_name_display(self, obj):
        return obj.get_full_name() or '—'

    @admin.display(description='Roles')
    def get_roles_display(self, obj):
        roles = obj.groups.values_list('name', flat=True)
        return ', '.join(roles) if roles else '—'


@admin.register(Role)
class RoleAdmin(DjangoGroupAdmin):
    """Administración de roles del sistema (auth.Group) y sus permisos.

    Hereda de GroupAdmin: conserva el selector de permisos con buscador y
    filtro por tipo de contenido que ya trae Django. Solo se ajusta la
    presentación del listado para ver de un vistazo cuántos permisos y
    cuántos usuarios tiene cada rol.
    """

    list_display = ('name', 'get_permissions_count', 'get_users_count')
    search_fields = ('name',)

    @admin.display(description='Permisos asignados')
    def get_permissions_count(self, obj):
        return obj.permissions.count()

    @admin.display(description='Usuarios con este rol')
    def get_users_count(self, obj):
        return obj.user_set.count()
