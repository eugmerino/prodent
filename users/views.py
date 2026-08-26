from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import Permission
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import RoleForm, UserCreationForm, UserEditForm
from .models import Role, User

# Todas las vistas de este módulo requieren sesión iniciada y el permiso
# correspondiente sobre los proxies `users.User` / `users.Role` (son los
# mismos permisos que ya usa el admin de Django sobre estos modelos, ver
# users/admin.py). `raise_exception=True` da un 403 real a un usuario
# autenticado sin permiso, en vez de mandarlo de nuevo al login.


# --- Usuarios -------------------------------------------------------------

@login_required
@permission_required('users.view_user', raise_exception=True)
def user_list(request):
    query = request.GET.get('q', '').strip()
    users = User.objects.all().select_related('profile').prefetch_related('groups').order_by('username')
    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
        )
    return render(request, 'pages/users/list.html', {
        'users': users,
        'query': query,
    })


@login_required
@permission_required('users.add_user', raise_exception=True)
def user_create(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'Usuario "{user.username}" creado correctamente.')
            return redirect('users:list')
    else:
        form = UserCreationForm()
    return render(request, 'pages/users/form.html', {
        'form': form,
        'title': 'Nuevo usuario',
        'is_create': True,
    })


@login_required
@permission_required('users.change_user', raise_exception=True)
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = UserEditForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, f'Usuario "{user.username}" actualizado correctamente.')
            return redirect('users:list')
    else:
        form = UserEditForm(instance=user)
    return render(request, 'pages/users/form.html', {
        'form': form,
        'title': f'Editar usuario · {user.username}',
        'is_create': False,
        'edited_user': user,
    })


@require_POST
@login_required
@permission_required('users.change_user', raise_exception=True)
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, 'No puedes desactivar tu propio usuario.')
    else:
        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
        status = 'activado' if user.is_active else 'desactivado'
        messages.success(request, f'Usuario "{user.username}" {status} correctamente.')
    return redirect('users:list')


# --- Roles ------------------------------------------------------------------

# Traducción de las acciones estándar de Django a algo que cualquiera
# entienda sin saber qué es un "modelo". Orden pensado para que se lean
# como pasos naturales: primero ver, después crear/editar, por último
# eliminar (no el orden alfabético add/change/delete/view de Django).
ACTION_LABELS = {
    'view': 'Ver',
    'add': 'Crear',
    'change': 'Editar',
    'delete': 'Eliminar',
}
ACTION_ORDER = ['view', 'add', 'change', 'delete']

# Apps internas de Django (no son "áreas" del negocio de ProDent: nadie
# no técnico necesita marcar permisos sobre sesiones, tipos de contenido
# o el propio log del admin). También se excluye 'auth': sus permisos
# (auth.add_user, auth.view_group, etc.) quedaron sin uso en el sistema
# desde que User/Role son proxies administrados aparte (ver models.py) —
# mostrarlos solo confundiría, duplicando lo que ya está en "Usuarios"/
# "Roles" con otro nombre técnico.
HIDDEN_APPS = {'admin', 'auth', 'contenttypes', 'sessions'}


def _grouped_permissions(form):
    """Agrupa las opciones del campo `permissions` por área (modelo de
    negocio: Usuarios, Roles, y los que se vayan sumando con Citas,
    Pacientes, etc.), con etiquetas en español ("Crear paciente" en vez
    de "Can add paciente"), pensado para alguien sin formación técnica.

    Cada área trae `all_checked` (ya tiene los 4 permisos asignados) para
    poder pre-marcar su checkbox de "Seleccionar todo" en el template.
    """
    selected = {int(v) for v in (form.data.getlist('permissions') if form.is_bound else [])}
    if not form.is_bound and form.instance.pk:
        selected = set(form.instance.permissions.values_list('id', flat=True))

    permissions = (
        Permission.objects.select_related('content_type')
        .exclude(content_type__app_label__in=HIDDEN_APPS)
        .order_by('content_type__app_label', 'content_type__model')
    )

    areas = {}
    for permission in permissions:
        content_type = permission.content_type
        key = (content_type.app_label, content_type.model)

        if key not in areas:
            model = content_type.model_class()
            name = model._meta.verbose_name_plural if model else content_type.name
            areas[key] = {
                'name': str(name).capitalize(),
                'slug': f'{key[0]}-{key[1]}',
                'permissions': [],
            }

        action = permission.codename.split('_', 1)[0]
        areas[key]['permissions'].append({
            'id': permission.id,
            # Permisos no estándar (fuera de ver/crear/editar/eliminar) no
            # tienen traducción automática: se muestran tal cual los dejó
            # quien los definió, en vez de adivinar mal una etiqueta.
            'label': ACTION_LABELS.get(action, permission.name),
            'order': ACTION_ORDER.index(action) if action in ACTION_ORDER else 99,
            'checked': permission.id in selected,
        })

    result = []
    for area in areas.values():
        area['permissions'].sort(key=lambda p: p['order'])
        area['all_checked'] = all(p['checked'] for p in area['permissions'])
        result.append(area)
    result.sort(key=lambda area: area['name'])
    return result


@login_required
@permission_required('users.view_role', raise_exception=True)
def role_list(request):
    roles = Role.objects.all().order_by('name')
    return render(request, 'pages/users/role_list.html', {'roles': roles})


@login_required
@permission_required('users.add_role', raise_exception=True)
def role_create(request):
    if request.method == 'POST':
        form = RoleForm(request.POST)
        if form.is_valid():
            role = form.save()
            role.permissions.set(request.POST.getlist('permissions'))
            messages.success(request, f'Rol "{role.name}" creado correctamente.')
            return redirect('users:role_list')
    else:
        form = RoleForm()
    return render(request, 'pages/users/role_form.html', {
        'form': form,
        'title': 'Nuevo rol',
        'permission_groups': _grouped_permissions(form),
    })


@login_required
@permission_required('users.change_role', raise_exception=True)
def role_edit(request, pk):
    role = get_object_or_404(Role, pk=pk)
    if request.method == 'POST':
        form = RoleForm(request.POST, instance=role)
        if form.is_valid():
            role = form.save()
            role.permissions.set(request.POST.getlist('permissions'))
            messages.success(request, f'Rol "{role.name}" actualizado correctamente.')
            return redirect('users:role_list')
    else:
        form = RoleForm(instance=role)
    return render(request, 'pages/users/role_form.html', {
        'form': form,
        'title': f'Editar rol · {role.name}',
        'permission_groups': _grouped_permissions(form),
    })


@require_POST
@login_required
@permission_required('users.delete_role', raise_exception=True)
def role_delete(request, pk):
    role = get_object_or_404(Role, pk=pk)
    name = role.name
    role.delete()
    messages.success(request, f'Rol "{name}" eliminado correctamente.')
    return redirect('users:role_list')
