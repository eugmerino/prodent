from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from .forms import (
    APPOINTMENT_SLOT_MINUTES,
    AppointmentForm,
    ConsultationCreateForm,
    ConsultationProgressForm,
    ConsultationServiceForm,
    PatientConditionForm,
    PatientForm,
    ScheduleForm,
    ServiceForm,
)


def public_home(request):
    """Sitio público de la clínica (landing): lo que ve cualquier
    visitante en la URL raíz, sin sesión iniciada. El panel de gestión
    interno (antes en la raíz) se mudó a /inicio/ — ver `home()` más
    abajo, LOGIN_REDIRECT_URL en settings.py y prodent/urls.py.

    Arma sus secciones de Servicios/Horarios/Equipo con los mismos datos
    reales que usa el panel interno (Servicios activos, Horarios, y el
    personal con perfil cargado — ver UserProfile en users/models.py),
    no con texto de relleno inventado.

    Los datos de contacto (dirección/teléfono/correo) SÍ son de relleno:
    no existe ese dato en ningún lado del sistema todavía. Quedan
    marcados como pendientes en la plantilla (pages/public/home.html) en
    vez de inventar una dirección o teléfono reales.
    """
    active_services = sorted(
        (service for service in _services.values() if service['active']),
        key=lambda service: service['name'],
    )
    schedule_rows = [
        {'key': key, 'label': label, **_schedule[key]}
        for key, label in WEEKDAYS
    ]
    # Solo personal con perfil "cargado" (título/profesión, ver
    # UserCreationForm en users/forms.py) — así una cuenta técnica sin
    # esos datos (ej. un usuario de desarrollo) no sale en el sitio
    # público como si fuera parte del equipo clínico.
    UserModel = get_user_model()
    staff = (
        UserModel.objects.filter(is_active=True)
        .select_related('profile')
        .exclude(profile__isnull=True)
        .exclude(profile__job_title='')
        .order_by('first_name', 'last_name')
    )
    return render(request, 'pages/public/home.html', {
        'active_services': active_services,
        'schedule_rows': schedule_rows,
        'staff': staff,
    })


@login_required
def home(request):
    """Panel principal (dashboard) de ProDent.

    Requiere sesión iniciada: ahora que existe un login real (ver
    users/urls.py y LOGIN_URL en settings.py), ya no tiene sentido dejar
    el dashboard accesible de forma anónima.

    Ya no son datos de ejemplo sueltos: se arma con los mismos diccionarios
    en memoria que usan Horarios/Servicios/Pacientes/Citas/Consultas (ver
    TODO backend en cada sección más abajo) — cuando esos módulos tengan
    modelo real, este dashboard queda automáticamente al día.

    Orientado a quien atiende las consultas (la doctora): el bloque
    principal no es "próximas citas" en general sino "citas pendientes de
    hoy" — las que todavía no se cancelaron — con la que ya está atrasada
    (su hora de inicio ya pasó) siempre primero, y desde ahí mismo se
    puede saltar a abrir la consulta directo desde esa cita (ver
    consultation_create, que acepta `?appointment=<id>` para
    preseleccionarla).
    """
    now_local = timezone.localtime(timezone.now())
    today = now_local.date()
    now_time = now_local.time()

    used_appointment_ids = _used_appointment_ids()
    todays_appointments = [
        {'id': appointment_id, **appointment}
        for appointment_id, appointment in _appointments.items()
        # Ya no es "pendiente" si se canceló o si ya se abrió una consulta
        # a partir de ella (ver _used_appointment_ids) — está en curso o
        # ya se atendió, no esperando.
        if appointment['date'] == today
        and appointment['status'] != 'cancelled'
        and appointment_id not in used_appointment_ids
    ]
    for appointment in todays_appointments:
        appointment['patient_name'] = _patient_name(appointment['patient_id'])
        appointment['is_overdue'] = appointment['start_time'] < now_time
    # Atrasadas primero (ya debería estar atendiéndose), y dentro de cada
    # grupo, en el orden en que van pasando durante el día.
    todays_appointments.sort(key=lambda appointment: (not appointment['is_overdue'], appointment['start_time']))
    overdue_count = sum(1 for appointment in todays_appointments if appointment['is_overdue'])

    consultations_today_count = sum(
        1 for consultation in _consultations.values()
        if timezone.localtime(consultation['started_at']).date() == today
    )
    consultations_in_progress_count = sum(
        1 for consultation in _consultations.values() if consultation['status'] == 'in_progress'
    )
    recent_consultations = sorted(
        (
            {'id': consultation_id, **consultation, 'patient_name': _patient_name(consultation['patient_id'])}
            for consultation_id, consultation in _consultations.items()
        ),
        key=lambda consultation: consultation['started_at'],
        reverse=True,
    )[:5]

    active_services = sorted(
        (service for service in _services.values() if service['active']),
        key=lambda service: service['name'],
    )
    inactive_services_count = len(_services) - len(active_services)

    context = {
        'stats': {
            'appointments_today_count': len(todays_appointments),
            'overdue_appointments_count': overdue_count,
            'overdue_appointments_hint': (
                f'{overdue_count} atrasada{"s" if overdue_count != 1 else ""}' if overdue_count else 'Ninguna atrasada'
            ),

            'consultations_today_count': consultations_today_count,
            'consultations_in_progress_hint': (
                f'{consultations_in_progress_count} en curso' if consultations_in_progress_count else 'Ninguna en curso'
            ),

            # No hay fecha de alta en el mock de Pacientes (ver TODO backend
            # en la sección de Pacientes) para saber cuántos son "de hoy" —
            # se muestra el total registrado, que sí es un dato real.
            'total_patients_count': len(_patients),

            'active_services_count': len(active_services),
            'services_catalog_hint': (
                f'{inactive_services_count} inactivo{"s" if inactive_services_count != 1 else ""}' if inactive_services_count else 'Todos activos'
            ),
        },
        'todays_appointments': todays_appointments[:6],
        'recent_consultations': recent_consultations,
        'active_services': active_services[:4],
    }
    return render(request, 'pages/dashboard.html', context)


@login_required
def settings_view(request):
    """Página "Configuración": agrupa Servicios, Usuarios y Horarios.

    En el sidebar de escritorio estos 3 accesos viven dentro de un grupo
    desplegable (ver components/sidebar.html); esta página es el destino
    del acceso "Configuración" del menú inferior en tablet/móvil, donde
    desplegar un submenú dentro de una barra fija no es práctico.

    Servicios y Horarios ya tienen pantallas propias más abajo en este
    mismo archivo (schedule_list/schedule_edit, service_list/...).
    """
    return render(request, 'pages/settings.html')


# --- Horarios -----------------------------------------------------------
#
# Solo pantallas por ahora: todavía no se diseñó el backend de Horarios
# (se está construyendo primero la interfaz, ver conversación con el
# usuario). En vez de un modelo, los datos viven en este diccionario en
# memoria del proceso — se reinicia junto con el contenedor `web`, así
# que los cambios no persisten entre reinicios. Es intencional: alcanza
# para navegar y probar la pantalla real, y cuando se defina el modelo de
# Horario, solo hace falta reemplazar estas dos vistas (la plantilla y el
# form ya quedan listos, ver core/forms.py::ScheduleForm).
WEEKDAYS = [
    ('monday', 'Lunes'),
    ('tuesday', 'Martes'),
    ('wednesday', 'Miércoles'),
    ('thursday', 'Jueves'),
    ('friday', 'Viernes'),
    ('saturday', 'Sábado'),
    ('sunday', 'Domingo'),
]

# `has_lunch_break`/`lunch_start`/`lunch_end`: por defecto todos los días
# tienen un receso de almuerzo de 12:00 a 13:00 (a pedido del usuario, no
# hay atención en ese lapso) — se valida en _range_within_schedule y se
# muestra como bloque "Almuerzo" en el calendario (ver _day_timeline).
_schedule = {
    'monday': {'opens_at': time(8, 0), 'closes_at': time(18, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'tuesday': {'opens_at': time(8, 0), 'closes_at': time(18, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'wednesday': {'opens_at': time(8, 0), 'closes_at': time(18, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'thursday': {'opens_at': time(8, 0), 'closes_at': time(18, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'friday': {'opens_at': time(8, 0), 'closes_at': time(18, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'saturday': {'opens_at': time(9, 0), 'closes_at': time(13, 0), 'closed': False, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
    'sunday': {'opens_at': time(8, 0), 'closes_at': time(13, 0), 'closed': True, 'has_lunch_break': True, 'lunch_start': time(12, 0), 'lunch_end': time(13, 0)},
}


@login_required
def schedule_list(request):
    schedule_rows = [
        {'key': key, 'label': label, **_schedule[key]}
        for key, label in WEEKDAYS
    ]
    return render(request, 'pages/schedules/list.html', {'schedule_rows': schedule_rows})


@login_required
def schedule_edit(request, day):
    if day not in _schedule:
        raise Http404('Día no válido.')
    day_label = dict(WEEKDAYS)[day]

    if request.method == 'POST':
        form = ScheduleForm(request.POST)
        if form.is_valid():
            _schedule[day] = {
                'opens_at': form.cleaned_data['opens_at'],
                'closes_at': form.cleaned_data['closes_at'],
                'has_lunch_break': form.cleaned_data['has_lunch_break'],
                'lunch_start': form.cleaned_data['lunch_start'],
                'lunch_end': form.cleaned_data['lunch_end'],
                'closed': form.cleaned_data['closed'],
            }
            messages.success(request, f'Horario de {day_label} actualizado correctamente.')
            return redirect('schedule_list')
    else:
        form = ScheduleForm(initial=_schedule[day])

    return render(request, 'pages/schedules/form.html', {
        'form': form,
        'day_key': day,
        'day_label': day_label,
    })


# --- Servicios ------------------------------------------------------------
#
# Mismo criterio que Horarios: solo pantallas por ahora, sin modelo. Los
# datos viven en memoria del proceso (se reinicia junto con el contenedor
# `web`). A diferencia de Horarios (7 días fijos), un servicio se puede
# crear y eliminar libremente, así que acá sí hace falta un id autonumérico.
_services = {
    1: {'name': 'Odontología general', 'price': Decimal('25.00'), 'active': True},
    2: {'name': 'Ortodoncia', 'price': Decimal('180.00'), 'active': True},
    3: {'name': 'Blanqueamiento dental', 'price': Decimal('60.00'), 'active': True},
    4: {'name': 'Limpieza dental', 'price': Decimal('20.00'), 'active': True},
}
_next_service_id = 5


def service_choices():
    """Servicios activos, para ofrecer en el selector de "Agregar servicio"
    de una consulta (ver consultation_add_service más abajo) — no tiene
    sentido facturar un servicio que la clínica ya no presta."""
    return [
        (str(service_id), f"{data['name']} — ${data['price']}")
        for service_id, data in sorted(_services.items(), key=lambda item: item[1]['name'])
        if data['active']
    ]


@login_required
def service_list(request):
    query = request.GET.get('q', '').strip()
    rows = [
        {'id': service_id, **data}
        for service_id, data in _services.items()
        if not query or query.lower() in data['name'].lower()
    ]
    rows.sort(key=lambda row: row['name'])
    return render(request, 'pages/services/list.html', {
        'services': rows,
        'query': query,
    })


@login_required
def service_create(request):
    global _next_service_id
    if request.method == 'POST':
        form = ServiceForm(request.POST)
        if form.is_valid():
            _services[_next_service_id] = {
                'name': form.cleaned_data['name'],
                'price': form.cleaned_data['price'],
                'active': form.cleaned_data['active'],
            }
            _next_service_id += 1
            messages.success(request, f'Servicio "{form.cleaned_data["name"]}" creado correctamente.')
            return redirect('service_list')
    else:
        form = ServiceForm(initial={'active': True})
    return render(request, 'pages/services/form.html', {
        'form': form,
        'title': 'Nuevo servicio',
        'is_create': True,
    })


@login_required
def service_edit(request, pk):
    if pk not in _services:
        raise Http404('Servicio no encontrado.')
    service = _services[pk]

    if request.method == 'POST':
        form = ServiceForm(request.POST)
        if form.is_valid():
            _services[pk] = {
                'name': form.cleaned_data['name'],
                'price': form.cleaned_data['price'],
                'active': form.cleaned_data['active'],
            }
            messages.success(request, f'Servicio "{form.cleaned_data["name"]}" actualizado correctamente.')
            return redirect('service_list')
    else:
        form = ServiceForm(initial=service)
    return render(request, 'pages/services/form.html', {
        'form': form,
        'title': f'Editar servicio · {service["name"]}',
        'is_create': False,
    })


@require_POST
@login_required
def service_toggle_active(request, pk):
    if pk not in _services:
        raise Http404('Servicio no encontrado.')
    service = _services[pk]
    service['active'] = not service['active']
    status = 'activado' if service['active'] else 'desactivado'
    messages.success(request, f'Servicio "{service["name"]}" {status} correctamente.')
    return redirect('service_list')


@require_POST
@login_required
def service_delete(request, pk):
    if pk not in _services:
        raise Http404('Servicio no encontrado.')
    name = _services.pop(pk)['name']
    messages.success(request, f'Servicio "{name}" eliminado correctamente.')
    return redirect('service_list')


# --- Pacientes --------------------------------------------------------------
#
# Mismo criterio que Horarios/Servicios: solo pantallas por ahora, sin
# modelo (datos en memoria del proceso, ver TODO backend arriba).
#
# Diferencia importante a pedido del usuario: el listado NO se precarga
# con todos los pacientes al entrar (no tiene sentido mostrar un historial
# de pacientes de ejemplo) — arranca vacío y solo muestra resultados
# cuando se busca por nombre o apellido.
_patients = {
    1: {'first_name': 'Javier Alberto', 'last_name': 'Salas', 'age': 34, 'phone': '+51 987 654 321'},
    2: {'first_name': 'Laura', 'last_name': 'Gómez', 'age': 28, 'phone': '+51 976 543 210'},
    3: {'first_name': 'Marco', 'last_name': 'Sánchez', 'age': 45, 'phone': '+51 965 432 109'},
    4: {'first_name': 'Ana', 'last_name': 'Torres', 'age': 52, 'phone': '+51 954 321 098'},
    5: {'first_name': 'Camila', 'last_name': 'Torres', 'age': 19, 'phone': '+51 943 210 987'},
    6: {'first_name': 'Diego', 'last_name': 'Fernández', 'age': 61, 'phone': '+51 932 109 876'},
}
_next_patient_id = 7


@login_required
def patient_list(request):
    query = request.GET.get('q', '').strip()
    rows = []
    if query:
        query_lower = query.lower()
        rows = [
            {'id': patient_id, **data}
            for patient_id, data in _patients.items()
            if query_lower in data['first_name'].lower() or query_lower in data['last_name'].lower()
        ]
        rows.sort(key=lambda row: (row['last_name'], row['first_name']))
    return render(request, 'pages/patients/list.html', {
        'patients': rows,
        'query': query,
        'has_searched': bool(query),
    })


def _patient_search_redirect(last_name):
    """Redirige al listado ya filtrado por el apellido recién guardado, para
    que crear/editar un paciente muestre de inmediato el resultado sin
    tener que escribirlo a mano en el buscador."""
    return redirect(f"{reverse('patient_list')}?{urlencode({'q': last_name})}")


@login_required
def patient_create(request):
    global _next_patient_id
    if request.method == 'POST':
        form = PatientForm(request.POST)
        if form.is_valid():
            _patients[_next_patient_id] = dict(form.cleaned_data)
            _next_patient_id += 1
            full_name = f'{form.cleaned_data["first_name"]} {form.cleaned_data["last_name"]}'
            messages.success(request, f'Paciente "{full_name}" creado correctamente.')
            return _patient_search_redirect(form.cleaned_data['last_name'])
    else:
        form = PatientForm()
    return render(request, 'pages/patients/form.html', {
        'form': form,
        'title': 'Nuevo paciente',
        'return_url': reverse('patient_list'),
    })


@login_required
def patient_edit(request, pk):
    if pk not in _patients:
        raise Http404('Paciente no encontrado.')
    patient = _patients[pk]

    if request.method == 'POST':
        form = PatientForm(request.POST)
        if form.is_valid():
            _patients[pk] = dict(form.cleaned_data)
            full_name = f'{form.cleaned_data["first_name"]} {form.cleaned_data["last_name"]}'
            messages.success(request, f'Paciente "{full_name}" actualizado correctamente.')
            # A diferencia de crear (que no tiene todavía un expediente al
            # que volver), editar solo se llega desde el expediente del
            # paciente (ver patient_record) — así que vuelve ahí, no al
            # listado.
            return redirect('patient_record', pk=pk)
    else:
        form = PatientForm(initial=patient)
    return render(request, 'pages/patients/form.html', {
        'form': form,
        'title': f'Editar paciente · {patient["first_name"]} {patient["last_name"]}',
        'return_url': reverse('patient_record', kwargs={'pk': pk}),
    })


# --- Expediente del paciente ------------------------------------------------
#
# Mismo criterio que el resto: solo pantallas por ahora, sin modelo. El
# expediente reutiliza el mismo layout de 2 columnas que el detalle de una
# consulta (ver pages/consultations/detail.html) porque es la misma idea
# de fondo — el historial clínico de un paciente — pero a diferencia de
# ahí, desde acá NO se puede abrir una consulta nueva (eso vive en el
# módulo de Consultas): solo se puede ver el historial, agregar
# antecedentes y editar los datos del paciente.
def _record_condition(patient_id, description):
    """Agrega un antecedente/alergia al paciente. Comparte esta lógica
    consultation_add_condition (agrega desde dentro de una consulta) y
    patient_add_condition (agrega desde el expediente) — el antecedente
    siempre vive en el paciente, nunca en la consulta puntual."""
    _patient_conditions.setdefault(patient_id, []).append(description)


@login_required
def patient_record(request, pk):
    if pk not in _patients:
        raise Http404('Paciente no encontrado.')
    patient = _patients[pk]

    consultations = sorted(
        (
            {'id': consultation_id, **consultation}
            for consultation_id, consultation in _consultations.items()
            if consultation['patient_id'] == pk
        ),
        key=lambda consultation: consultation['started_at'],
        reverse=True,
    )

    return render(request, 'pages/patients/record.html', {
        'patient': patient,
        'patient_id': pk,
        'patient_name': f"{patient['first_name']} {patient['last_name']}",
        'consultations': consultations,
        'conditions': _patient_conditions.get(pk, []),
        'condition_form': PatientConditionForm(),
    })


@require_POST
@login_required
def patient_add_condition(request, pk):
    if pk not in _patients:
        raise Http404('Paciente no encontrado.')
    form = PatientConditionForm(request.POST)
    if form.is_valid():
        _record_condition(pk, form.cleaned_data['description'])
        messages.success(request, 'Antecedente registrado correctamente.')
    return redirect('patient_record', pk=pk)


# --- Citas --------------------------------------------------------------
#
# Mismo criterio que Horarios/Servicios/Pacientes: solo pantallas por
# ahora, sin modelo (datos en memoria del proceso, ver TODO backend
# arriba).
#
# Una cita es un RANGO horario (start_time/end_time), no un slot puntual:
# se agenda con un único botón "+ Nueva cita" que pide paciente, fecha,
# desde/hasta, motivo y estado en un solo formulario. El calendario igual
# arma una grilla de referencia (ver _day_timeline) para mostrar los
# huecos libres, en intervalos fijos de 30 minutos — las citas ya
# agendadas siempre muestran su horario real completo ("09:00 – 09:30"),
# sin importar cómo caiga contra esa grilla.
#
# "Sin montarse sobre esas": dos citas del mismo día no pueden tener
# rangos que se crucen (ver _range_conflicts). Una cita cancelada sigue
# ocupando su rango (no lo libera) para no reabrir un hueco sin que el
# personal lo decida a mano.
_appointments = {
    1: {'patient_id': 1, 'date': date.today(), 'start_time': time(8, 0), 'end_time': time(8, 30), 'reason': 'Control post-extracción', 'status': 'scheduled'},
    2: {'patient_id': 2, 'date': date.today(), 'start_time': time(9, 0), 'end_time': time(9, 30), 'reason': 'Limpieza dental', 'status': 'confirmed'},
    3: {'patient_id': 3, 'date': date.today(), 'start_time': time(10, 30), 'end_time': time(11, 0), 'reason': 'Ortodoncia · control mensual', 'status': 'pending'},
    4: {'patient_id': 4, 'date': date.today(), 'start_time': time(11, 15), 'end_time': time(11, 45), 'reason': 'Extracción', 'status': 'cancelled'},
}
_next_appointment_id = 5


def _parse_date(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _day_schedule_for(appointment_date):
    weekday_key = WEEKDAYS[appointment_date.weekday()][0]
    return weekday_key, _schedule[weekday_key]


def _time_slots(range_start, range_end):
    """Horas exactas de la grilla entre `range_start` y `range_end`, cada
    APPOINTMENT_SLOT_MINUTES minutos (fijo)."""
    reference_day = date.today()
    current = datetime.combine(reference_day, range_start)
    end = datetime.combine(reference_day, range_end)
    step = timedelta(minutes=APPOINTMENT_SLOT_MINUTES)
    slots = []
    while current < end:
        slots.append(current.time())
        current += step
    return slots


def _day_timeline(selected_date, day_schedule):
    """Arma la agenda del día como una lista de filas en orden
    cronológico: una fila por cita real (con su horario completo,
    cualquiera sea su duración) y, en los huecos libres entre ellas, filas
    "Disponible" cada APPOINTMENT_SLOT_MINUTES. Evita tener que encajar una
    cita de duración arbitraria dentro de una grilla fija — cada cita
    siempre ocupa exactamente una fila, sin importar cómo caiga contra la
    grilla de huecos libres.

    El receso de almuerzo (si el día lo tiene, ver `has_lunch_break` en
    Horarios) se trata como un bloque más de la línea de tiempo, igual
    que una cita: ocupa su propia fila ("Almuerzo") y también corta la
    grilla de huecos libres a su alrededor, aunque no sea una cita real."""
    day_appointments = sorted(
        (
            {'id': appointment_id, **appointment}
            for appointment_id, appointment in _appointments.items()
            if appointment['date'] == selected_date
        ),
        key=lambda appointment: appointment['start_time'],
    )

    def free_rows(range_start, range_end):
        return [{'start_time': t, 'end_time': None, 'booked': False, 'is_lunch': False} for t in _time_slots(range_start, range_end)]

    blocks = list(day_appointments)
    if day_schedule['has_lunch_break']:
        blocks.append({
            'start_time': day_schedule['lunch_start'],
            'end_time': day_schedule['lunch_end'],
            'is_lunch': True,
        })
    blocks.sort(key=lambda block: block['start_time'])

    rows = []
    cursor = day_schedule['opens_at']
    for block in blocks:
        if block['start_time'] > cursor:
            rows.extend(free_rows(cursor, block['start_time']))

        if block.get('is_lunch'):
            rows.append({
                'start_time': block['start_time'],
                'end_time': block['end_time'],
                'booked': False,
                'is_lunch': True,
            })
        else:
            rows.append({
                'start_time': block['start_time'],
                'end_time': block['end_time'],
                'booked': True,
                'is_lunch': False,
                'appointment_id': block['id'],
                'patient_name': _patient_name(block['patient_id']),
                'reason': block['reason'],
                'status': block['status'],
            })
        cursor = max(cursor, block['end_time'])

    if cursor < day_schedule['closes_at']:
        rows.extend(free_rows(cursor, day_schedule['closes_at']))

    return rows


def _range_conflicts(appointment_date, start_time, end_time, exclude_id=None):
    """True si [start_time, end_time) se cruza con alguna otra cita del
    mismo día — la condición clásica de solapamiento de rangos."""
    for appointment_id, appointment in _appointments.items():
        if exclude_id is not None and appointment_id == exclude_id:
            continue
        if appointment['date'] != appointment_date:
            continue
        if start_time < appointment['end_time'] and appointment['start_time'] < end_time:
            return True
    return False


def _range_within_schedule(appointment_date, start_time, end_time):
    _, day_schedule = _day_schedule_for(appointment_date)
    if day_schedule['closed']:
        return False
    if not (day_schedule['opens_at'] <= start_time and end_time <= day_schedule['closes_at']):
        return False
    if day_schedule['has_lunch_break']:
        # Mismo criterio de solapamiento de rangos que _range_conflicts:
        # el receso de almuerzo no es una cita, pero bloquea el horario
        # igual que una.
        lunch_start = day_schedule['lunch_start']
        lunch_end = day_schedule['lunch_end']
        if start_time < lunch_end and lunch_start < end_time:
            return False
    return True


def _patient_choices():
    return [
        (str(patient_id), f"{data['first_name']} {data['last_name']}")
        for patient_id, data in sorted(_patients.items(), key=lambda item: (item[1]['last_name'], item[1]['first_name']))
    ]


def _patient_name(patient_id):
    patient = _patients.get(patient_id)
    return f"{patient['first_name']} {patient['last_name']}" if patient else 'Paciente eliminado'


def _time_choices():
    """Opciones de hora para los <select> Desde/Hasta del formulario de
    citas: en punto o y media (grilla fija de APPOINTMENT_SLOT_MINUTES),
    en formato de 12 horas con AM/PM. El rango va de la apertura más
    temprana al cierre más tardío entre los días que sí atienden (ver
    Horarios) — así no hace falta regenerar las opciones según la fecha
    elegida, y de todos modos _range_within_schedule ya rechaza un
    horario fuera del día elegido en particular."""
    open_days = [day for day in _schedule.values() if not day['closed']]
    earliest_open = min((day['opens_at'] for day in open_days), default=time(0, 0))
    latest_close = max((day['closes_at'] for day in open_days), default=time(23, 30))

    reference_day = date.today()
    current = datetime.combine(reference_day, earliest_open)
    end = datetime.combine(reference_day, latest_close)
    step = timedelta(minutes=APPOINTMENT_SLOT_MINUTES)

    choices = []
    while current <= end:
        value = current.time()
        choices.append((value.strftime('%H:%M'), date_format(value, 'g:i A')))
        current += step
    return choices


def _set_time_choices(form):
    time_choices = _time_choices()
    form.fields['start_time'].widget.choices = time_choices
    form.fields['end_time'].widget.choices = time_choices


@login_required
def appointment_calendar(request):
    selected_date = _parse_date(request.GET.get('date')) or date.today()
    weekday_key, day_schedule = _day_schedule_for(selected_date)

    rows = [] if day_schedule['closed'] else _day_timeline(selected_date, day_schedule)

    return render(request, 'pages/appointments/calendar.html', {
        'selected_date': selected_date,
        'previous_date': selected_date - timedelta(days=1),
        'next_date': selected_date + timedelta(days=1),
        'day_label': dict(WEEKDAYS)[weekday_key],
        'is_closed': day_schedule['closed'],
        'rows': rows,
    })


@login_required
def appointment_create(request):
    global _next_appointment_id

    if request.method == 'POST':
        form = AppointmentForm(request.POST)
        form.fields['patient'].choices = _patient_choices()
        _set_time_choices(form)
        if form.is_valid():
            appointment_date = form.cleaned_data['date']
            start_time = form.cleaned_data['start_time']
            end_time = form.cleaned_data['end_time']
            if not _range_within_schedule(appointment_date, start_time, end_time):
                form.add_error(None, 'Ese horario está fuera del horario de atención (o el día está cerrado). Revisa Horarios.')
            elif _range_conflicts(appointment_date, start_time, end_time):
                form.add_error(None, 'Ese horario se cruza con una cita ya registrada.')
            else:
                _appointments[_next_appointment_id] = {
                    'patient_id': int(form.cleaned_data['patient']),
                    'date': appointment_date,
                    'start_time': start_time,
                    'end_time': end_time,
                    'reason': form.cleaned_data['reason'],
                    'status': form.cleaned_data['status'],
                }
                _next_appointment_id += 1
                messages.success(request, 'Cita registrada correctamente.')
                return redirect(f"{reverse('appointment_calendar')}?{urlencode({'date': appointment_date.isoformat()})}")
    else:
        initial_date = _parse_date(request.GET.get('date')) or date.today()
        form = AppointmentForm(initial={'date': initial_date, 'status': 'scheduled'})
        form.fields['patient'].choices = _patient_choices()
        _set_time_choices(form)

    return render(request, 'pages/appointments/form.html', {
        'form': form,
        'title': 'Nueva cita',
    })


@login_required
def appointment_edit(request, pk):
    if pk not in _appointments:
        raise Http404('Cita no encontrada.')
    appointment = _appointments[pk]

    if request.method == 'POST':
        form = AppointmentForm(request.POST)
        form.fields['patient'].choices = _patient_choices()
        _set_time_choices(form)
        if form.is_valid():
            appointment_date = form.cleaned_data['date']
            start_time = form.cleaned_data['start_time']
            end_time = form.cleaned_data['end_time']
            if not _range_within_schedule(appointment_date, start_time, end_time):
                form.add_error(None, 'Ese horario está fuera del horario de atención (o el día está cerrado). Revisa Horarios.')
            elif _range_conflicts(appointment_date, start_time, end_time, exclude_id=pk):
                form.add_error(None, 'Ese horario se cruza con otra cita ya registrada.')
            else:
                appointment.update({
                    'patient_id': int(form.cleaned_data['patient']),
                    'date': appointment_date,
                    'start_time': start_time,
                    'end_time': end_time,
                    'reason': form.cleaned_data['reason'],
                    'status': form.cleaned_data['status'],
                })
                messages.success(request, 'Cita actualizada correctamente.')
                return redirect(f"{reverse('appointment_calendar')}?{urlencode({'date': appointment_date.isoformat()})}")
    else:
        form = AppointmentForm(initial={
            'patient': str(appointment['patient_id']),
            'date': appointment['date'],
            # Como texto "HH:MM", no el objeto `time`: el <select> compara
            # con `str(valor)` para marcar la opción actual, y `str(time)`
            # incluye segundos ("08:00:00"), que no calza con ningún
            # `value` de las opciones (ver _time_choices) y deja el
            # selector sin nada marcado.
            'start_time': appointment['start_time'].strftime('%H:%M'),
            'end_time': appointment['end_time'].strftime('%H:%M'),
            'reason': appointment['reason'],
            'status': appointment['status'],
        })
        form.fields['patient'].choices = _patient_choices()
        _set_time_choices(form)

    return render(request, 'pages/appointments/form.html', {
        'form': form,
        'title': f"Editar cita · {_patient_name(appointment['patient_id'])}",
        'is_edit': True,
    })


# --- Consultas ------------------------------------------------------------
#
# Mismo criterio que Horarios/Servicios/Pacientes/Citas: solo pantallas
# por ahora, sin modelo (datos en memoria del proceso, ver TODO backend
# arriba).
#
# Diseño pedido por el usuario, inspirado en una referencia de otro
# sistema (Medicore): una consulta se abre para un paciente, queda "en
# curso", y mientras dure se le pueden seguir agregando servicios del
# catálogo (en vez de "órdenes de examen" como en la referencia). No se
# puede seguir modificando una vez que se le da "Finalizar consulta".
#
# "Antecedentes médicos": el usuario los llamó "padecimientos" pero pidió
# elegir el término si había uno mejor — se usa este porque es el término
# clínico estándar para alergias + historial relevante de un paciente, y
# es más amplio que "padecimiento" (que sugiere solo una dolencia actual).
# Viven en el paciente, no en la consulta puntual, porque aplican a
# cualquier consulta futura de esa persona.
_consultations = {}
_next_consultation_id = 1

# patient_id -> lista de antecedentes/alergias (strings). Con .get(id, [])
# alcanza para los pacientes que todavía no tienen ninguno registrado.
_patient_conditions = {}


def _consultation_or_404(pk):
    consultation = _consultations.get(pk)
    if consultation is None:
        raise Http404('Consulta no encontrada.')
    return consultation


def _used_appointment_ids():
    """Ids de citas que ya se usaron para abrir una consulta (ver
    `appointment_id` en _consultations). Lo usan tanto appointment_choices
    (no ofrecer la misma cita dos veces) como home() (ya no tiene sentido
    seguir mostrándola como "pendiente" en el dashboard si ya se está
    atendiendo)."""
    return {
        consultation['appointment_id']
        for consultation in _consultations.values()
        if consultation.get('appointment_id') is not None
    }


def appointment_choices():
    """Citas elegibles para abrir una consulta a partir de ellas: no
    canceladas y que todavía no se usaron para abrir otra — no tiene
    sentido ofrecer la misma cita dos veces en el selector."""
    used_appointment_ids = _used_appointment_ids()
    eligible = sorted(
        (
            (appointment_id, appointment)
            for appointment_id, appointment in _appointments.items()
            if appointment['status'] != 'cancelled' and appointment_id not in used_appointment_ids
        ),
        key=lambda item: (item[1]['date'], item[1]['start_time']),
    )
    return [
        (
            str(appointment_id),
            f"{_patient_name(appointment['patient_id'])} — "
            f"{date_format(appointment['date'], 'd/m')} {date_format(appointment['start_time'], 'g:i A')} · {appointment['reason']}",
        )
        for appointment_id, appointment in eligible
    ]


@login_required
def consultation_list(request):
    rows = [
        {'id': consultation_id, **consultation, 'patient_name': _patient_name(consultation['patient_id'])}
        for consultation_id, consultation in _consultations.items()
    ]
    rows.sort(key=lambda row: row['started_at'], reverse=True)
    return render(request, 'pages/consultations/list.html', {'consultations': rows})


@login_required
def consultation_create(request):
    global _next_consultation_id
    if request.method == 'POST':
        form = ConsultationCreateForm(request.POST)
        form.fields['appointment'].choices = appointment_choices()
        form.fields['patient'].choices = _patient_choices()
        if form.is_valid():
            source = form.cleaned_data['source']
            if source == 'appointment':
                appointment_id = int(form.cleaned_data['appointment'])
                patient_id = _appointments[appointment_id]['patient_id']
            else:
                appointment_id = None
                patient_id = int(form.cleaned_data['patient'])

            consultation_id = _next_consultation_id
            _consultations[consultation_id] = {
                'patient_id': patient_id,
                # None cuando se abrió eligiendo el paciente directamente
                # (sin cita) — ver appointment_choices(), que usa este
                # campo para no volver a ofrecer una cita ya usada.
                'appointment_id': appointment_id,
                'doctor_name': request.user.get_full_name() or request.user.username,
                'started_at': timezone.now(),
                'finished_at': None,
                'status': 'in_progress',
                'diagnosis': '',
                'treatment': '',
                'services': [],
            }
            _next_consultation_id += 1
            messages.success(request, 'Consulta abierta correctamente.')
            return redirect('consultation_detail', pk=consultation_id)
    else:
        # `?appointment=<id>` preselecciona la cita (usado por el
        # dashboard al saltar de "citas pendientes de hoy" directo a abrir
        # su consulta) y `?patient=<id>` preselecciona el paciente directo
        # (compatibilidad con enlaces previos a que existiera `appointment`).
        initial = {}
        preselected_appointment = request.GET.get('appointment')
        preselected_patient = request.GET.get('patient')
        if preselected_appointment and preselected_appointment.isdigit() and int(preselected_appointment) in _appointments:
            initial = {'source': 'appointment', 'appointment': preselected_appointment}
        elif preselected_patient and preselected_patient.isdigit() and int(preselected_patient) in _patients:
            initial = {'source': 'patient', 'patient': preselected_patient}
        form = ConsultationCreateForm(initial=initial)
        form.fields['appointment'].choices = appointment_choices()
        form.fields['patient'].choices = _patient_choices()

    return render(request, 'pages/consultations/form.html', {
        'form': form,
        'title': 'Nueva consulta',
    })


@login_required
def consultation_detail(request, pk):
    consultation = _consultation_or_404(pk)
    patient = _patients.get(consultation['patient_id'])

    previous_count = sum(
        1 for other_id, other in _consultations.items()
        if other['patient_id'] == consultation['patient_id'] and other_id != pk
    )

    progress_form = ConsultationProgressForm(initial={
        'diagnosis': consultation['diagnosis'],
        'treatment': consultation['treatment'],
    })
    service_form = ConsultationServiceForm()
    service_form.fields['service'].choices = service_choices()
    condition_form = PatientConditionForm()

    return render(request, 'pages/consultations/detail.html', {
        'consultation': consultation,
        'consultation_id': pk,
        'patient': patient,
        'patient_name': _patient_name(consultation['patient_id']),
        # None si se abrió eligiendo el paciente directamente (sin cita) —
        # ver appointment_id en consultation_create.
        'related_appointment': _appointments.get(consultation.get('appointment_id')),
        'previous_count': previous_count,
        'conditions': _patient_conditions.get(consultation['patient_id'], []),
        'progress_form': progress_form,
        'service_form': service_form,
        'condition_form': condition_form,
        'is_open': consultation['status'] == 'in_progress',
        'services_total': sum(service['price'] for service in consultation['services']),
    })


@require_POST
@login_required
def consultation_add_service(request, pk):
    consultation = _consultation_or_404(pk)
    if consultation['status'] != 'in_progress':
        messages.error(request, 'Esta consulta ya está finalizada.')
        return redirect('consultation_detail', pk=pk)

    form = ConsultationServiceForm(request.POST)
    form.fields['service'].choices = service_choices()
    if form.is_valid():
        service_id = int(form.cleaned_data['service'])
        service = _services.get(service_id)
        if service is None:
            messages.error(request, 'Ese servicio ya no existe.')
        else:
            consultation['services'].append({
                'service_id': service_id,
                'name': service['name'],
                'price': service['price'],
                'added_by': request.user.get_full_name() or request.user.username,
                'added_at': timezone.now(),
            })
            messages.success(request, f'"{service["name"]}" agregado a la consulta.')
    else:
        messages.error(request, 'Selecciona un servicio válido.')
    return redirect('consultation_detail', pk=pk)


@require_POST
@login_required
def consultation_remove_service(request, pk, index):
    consultation = _consultation_or_404(pk)
    if consultation['status'] != 'in_progress':
        messages.error(request, 'Esta consulta ya está finalizada.')
        return redirect('consultation_detail', pk=pk)

    services = consultation['services']
    if 0 <= index < len(services):
        removed = services.pop(index)
        messages.success(request, f'"{removed["name"]}" quitado de la consulta.')
    return redirect('consultation_detail', pk=pk)


@require_POST
@login_required
def consultation_save_progress(request, pk):
    consultation = _consultation_or_404(pk)
    if consultation['status'] != 'in_progress':
        messages.error(request, 'Esta consulta ya está finalizada.')
        return redirect('consultation_detail', pk=pk)

    form = ConsultationProgressForm(request.POST)
    if form.is_valid():
        consultation['diagnosis'] = form.cleaned_data['diagnosis']
        consultation['treatment'] = form.cleaned_data['treatment']
        messages.success(request, 'Diagnóstico y tratamiento guardados.')
    return redirect('consultation_detail', pk=pk)


@require_POST
@login_required
def consultation_finish(request, pk):
    consultation = _consultation_or_404(pk)
    if consultation['status'] == 'in_progress':
        consultation['status'] = 'completed'
        consultation['finished_at'] = timezone.now()
        messages.success(request, 'Consulta finalizada correctamente.')
    return redirect('consultation_detail', pk=pk)


@require_POST
@login_required
def consultation_add_condition(request, pk):
    # pk solo se usa para volver a la consulta que originó el registro —
    # el antecedente se guarda contra el paciente, no contra la consulta.
    consultation = _consultation_or_404(pk)
    form = PatientConditionForm(request.POST)
    if form.is_valid():
        _record_condition(consultation['patient_id'], form.cleaned_data['description'])
        messages.success(request, 'Antecedente registrado correctamente.')
    return redirect('consultation_detail', pk=pk)


@login_required
def consultation_report(request, pk):
    """Reporte imprimible de la consulta (lo realizado, diagnóstico y
    tratamiento). No genera un PDF en el servidor todavía —se apoya en
    "Imprimir" del navegador (Guardar como PDF)— pero la URL y la
    plantilla ya quedan listas para un export real más adelante."""
    consultation = _consultation_or_404(pk)
    return render(request, 'pages/consultations/report.html', {
        'consultation': consultation,
        'consultation_id': pk,
        'patient': _patients.get(consultation['patient_id']),
        'patient_name': _patient_name(consultation['patient_id']),
        'conditions': _patient_conditions.get(consultation['patient_id'], []),
        'services_total': sum(service['price'] for service in consultation['services']),
    })
