def session_user(request):
    """Expone el nombre para mostrar y la especialidad del usuario
    autenticado a TODOS los templates (via TEMPLATES.OPTIONS.context_processors),
    para no repetir la misma lógica en navbar.html y sidebar.html.

    El nombre incluye el título (Dr./Dra.) si el usuario tiene uno
    definido en su perfil (ver users/models.py::UserProfile). La
    especialidad es la profesión o cargo del perfil ("Odontóloga
    General", "Recepcionista", etc.); si no está definida, se usa
    "Administrador" para superusuarios o un texto genérico para el resto.

    Si no hay sesión iniciada, no agrega nada al contexto (los templates
    usan `|default:` por si acaso se incluyen en alguna página pública).
    """
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}

    full_name = user.get_full_name() or user.username
    profile = getattr(user, 'profile', None)
    title = getattr(profile, 'title', '') if profile else ''
    display_name = f'{title} {full_name}' if title else full_name

    specialty = getattr(profile, 'job_title', '') if profile else ''
    if not specialty:
        specialty = 'Administrador' if user.is_superuser else 'Sin especialidad asignada'

    return {
        'session_user_name': display_name,
        'session_user_specialty': specialty,
    }
