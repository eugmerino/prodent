from django import forms

from users.forms import CHECKBOX_CLASSES, INPUT_CLASSES, StyledFieldsMixin


class ScheduleForm(StyledFieldsMixin, forms.Form):
    """Horario de atención de un día de la semana.

    Es un `forms.Form` simple (no ModelForm) porque todavía no existe un
    modelo de Horario — ver el TODO backend en core/views.py. Cuando se
    diseñe ese modelo, este form pasa a ser un ModelForm sin que la
    plantilla (pages/schedules/form.html) tenga que cambiar.

    `lang="en-US"` en cada `<input type="time">`: es el truco estándar
    para forzar que Chrome/Edge dibujen el selector nativo en formato de
    12 horas con AM/PM sin importar el idioma de la página ni la
    configuración regional del sistema operativo (pedido explícito del
    usuario: "del lado del cliente, todo lo que tenga que ver con hora
    usa ese formato"). Firefox no respeta este atributo para este widget
    y sigue el locale del SO — no hay forma 100% portable de forzarlo
    sin reemplazar el input nativo por uno propio en JS.
    """

    # Cada campo necesita su propia instancia de TimeInput: un widget
    # compartido entre dos campos arrastra los mismos `attrs` (incluido
    # el autofocus) a ambos.
    opens_at = forms.TimeField(label='Abre a las', widget=forms.TimeInput(attrs={'type': 'time', 'autofocus': True, 'lang': 'en-US'}))
    closes_at = forms.TimeField(label='Cierra a las', widget=forms.TimeInput(attrs={'type': 'time', 'lang': 'en-US'}))

    # Receso de almuerzo: un bloque del día en el que no hay atención,
    # sin ser "cerrado" (las citas de antes y después del receso siguen
    # agendándose normalmente). Por defecto activo de 12:00 a 13:00 (ver
    # seed de `_schedule` en core/views.py) a pedido del usuario; el
    # toggle permite desactivarlo día por día igual que `closed`.
    has_lunch_break = forms.BooleanField(label='Con receso de almuerzo', required=False, initial=True)
    lunch_start = forms.TimeField(label='Almuerzo desde', required=False, widget=forms.TimeInput(attrs={'type': 'time', 'lang': 'en-US'}))
    lunch_end = forms.TimeField(label='Almuerzo hasta', required=False, widget=forms.TimeInput(attrs={'type': 'time', 'lang': 'en-US'}))

    closed = forms.BooleanField(label='Cerrado este día', required=False)

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('closed') or not cleaned_data.get('has_lunch_break'):
            return cleaned_data

        opens_at = cleaned_data.get('opens_at')
        closes_at = cleaned_data.get('closes_at')
        lunch_start = cleaned_data.get('lunch_start')
        lunch_end = cleaned_data.get('lunch_end')

        if not lunch_start or not lunch_end:
            self.add_error(None, 'Indica desde y hasta qué hora es el receso de almuerzo, o desmarca "Con receso de almuerzo".')
        elif lunch_start >= lunch_end:
            self.add_error('lunch_end', 'La hora de fin del almuerzo debe ser posterior a la de inicio.')
        elif opens_at and closes_at and not (opens_at <= lunch_start and lunch_end <= closes_at):
            self.add_error(None, 'El receso de almuerzo debe caer dentro del horario de atención.')
        return cleaned_data


class ServiceForm(StyledFieldsMixin, forms.Form):
    """Alta/edición de un servicio del catálogo de la clínica.

    Es un `forms.Form` simple (no ModelForm) porque todavía no existe un
    modelo de Servicio — ver el TODO backend en core/views.py. Cuando se
    diseñe ese modelo, este form pasa a ser un ModelForm sin que la
    plantilla (pages/services/form.html) tenga que cambiar.
    """

    name = forms.CharField(
        label='Nombre del servicio',
        widget=forms.TextInput(attrs={'autofocus': True, 'placeholder': 'Ej. Limpieza dental'}),
    )
    price = forms.DecimalField(
        label='Precio',
        min_value=0,
        max_digits=8,
        decimal_places=2,
        # Padding izquierdo extra (`pl-7`) para el signo "$" que la
        # plantilla superpone sobre el input (ver pages/services/form.html).
        widget=forms.NumberInput(attrs={
            'step': '0.01', 'min': '0', 'placeholder': 'Ej. 25.00',
            'class': INPUT_CLASSES + ' pl-7',
        }),
    )
    active = forms.BooleanField(label='Servicio activo', required=False, initial=True)


class PatientForm(StyledFieldsMixin, forms.Form):
    """Alta/edición de un paciente.

    Es un `forms.Form` simple (no ModelForm) porque todavía no existe un
    modelo de Paciente — ver el TODO backend en core/views.py. Cuando se
    diseñe ese modelo, este form pasa a ser un ModelForm sin que la
    plantilla (pages/patients/form.html) tenga que cambiar.
    """

    first_name = forms.CharField(
        label='Nombres',
        widget=forms.TextInput(attrs={'autofocus': True, 'placeholder': 'Ej. Javier Alberto'}),
    )
    last_name = forms.CharField(
        label='Apellidos',
        widget=forms.TextInput(attrs={'placeholder': 'Ej. Salas'}),
    )
    age = forms.IntegerField(
        label='Edad',
        min_value=0,
        max_value=120,
        widget=forms.NumberInput(attrs={'placeholder': 'Ej. 34'}),
    )
    phone = forms.CharField(
        label='Teléfono',
        widget=forms.TextInput(attrs={'placeholder': 'Ej. +51 987 654 321'}),
    )


# Mismo vocabulario de estados que templates/components/badge.html, para
# que la píldora de color se pinte sola al reutilizar ese componente.
APPOINTMENT_STATUS_CHOICES = [
    ('scheduled', 'Agendada'),
    ('confirmed', 'Confirmada'),
    ('pending', 'Pendiente'),
    ('cancelled', 'Cancelada'),
]


# Intervalo fijo de la grilla de horarios: lo usan tanto el calendario
# (_time_slots/_day_timeline en core/views.py, huecos "Disponible") como
# este formulario (opciones de Desde/Hasta y la validación de que caigan
# justo en la grilla, no en cualquier minuto).
APPOINTMENT_SLOT_MINUTES = 30


class AppointmentForm(StyledFieldsMixin, forms.Form):
    """Alta/edición de una cita: paciente + rango horario (desde/hasta) +
    motivo + estado, todo en un único formulario con un solo botón de
    alta ("+ Nueva cita" en el calendario) — ya no se agenda haciendo clic
    en un slot puntual de la grilla.

    Es un `forms.Form` simple (no ModelForm) porque todavía no existe un
    modelo de Cita — ver el TODO backend en core/views.py.

    El campo `patient` se arma con choices vacíos a propósito: la vista
    lo completa en tiempo de ejecución con `patient_choices()` (mismo
    patrón que seguiría un `forms.ModelChoiceField` una vez exista el
    modelo de Paciente).

    `start_time`/`end_time` son `<select>` (no `<input type="time">`): a
    diferencia del truco `lang="en-US"` de ScheduleForm (que depende de
    que el navegador lo respete — Firefox no lo hace), un `<select>` con
    las opciones ya armadas en 12 horas con AM/PM garantiza el formato en
    cualquier navegador, y de paso solo deja elegir horas que caen justo
    en la grilla de `APPOINTMENT_SLOT_MINUTES` minutos — nada que
    depender del step nativo (que no bloquea escribir un valor fuera de
    la grilla en todos los navegadores). Las opciones (`choices`) las
    arma la vista en tiempo de ejecución según Horarios (ver
    `_time_choices()` en core/views.py); sigue siendo un `TimeField`
    normal — el valor que llega es "HH:MM" (24h), que Django ya sabe
    parsear solo, sin cambiar nada en las vistas.
    """

    patient = forms.ChoiceField(label='Paciente', choices=[])
    # `format='%Y-%m-%d'` fuerza el valor ISO que un <input type="date">
    # necesita para precargarse — sin esto, Django usa el formato
    # localizado de es (DD/MM/AAAA), que el navegador no reconoce y deja
    # el selector de fecha en blanco pese a que sí se guardó un initial.
    date = forms.DateField(
        label='Fecha',
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'autofocus': True}),
    )
    start_time = forms.TimeField(label='Desde', widget=forms.Select())
    end_time = forms.TimeField(label='Hasta', widget=forms.Select())
    reason = forms.CharField(
        label='Motivo',
        widget=forms.TextInput(attrs={'placeholder': 'Ej. Limpieza dental'}),
    )
    status = forms.ChoiceField(label='Estado', choices=APPOINTMENT_STATUS_CHOICES)

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        # Server-side, no solo confiar en que el <select> del cliente no
        # mande otra cosa: un POST armado a mano podría mandar cualquier
        # "HH:MM" válido para un TimeField pero fuera de la grilla.
        for field_name, value in (('start_time', start_time), ('end_time', end_time)):
            if value and (value.minute % APPOINTMENT_SLOT_MINUTES != 0 or value.second != 0):
                self.add_error(field_name, f'La hora debe caer en un intervalo de {APPOINTMENT_SLOT_MINUTES} minutos.')

        if start_time and end_time and end_time <= start_time:
            self.add_error('end_time', 'La hora de fin debe ser posterior a la hora de inicio.')
        return cleaned_data


class ConsultationCreateForm(StyledFieldsMixin, forms.Form):
    """Elige cómo abrir una consulta nueva: a partir de una cita pendiente
    (trae el paciente ya agendado) o eligiendo el paciente directamente
    (paciente sin cita — walk-in, o urgencia). `source` decide cuál de
    los otros dos campos es el que cuenta; el que no aplica queda vacío y
    se ignora (ver clean() y pages/consultations/form.html, que oculta
    con JS el que no corresponde).

    `appointment`/`patient` se completan en tiempo de ejecución (ver
    `appointment_choices()`/`_patient_choices()` en core/views.py).
    """

    SOURCE_CHOICES = [
        ('appointment', 'Desde una cita pendiente'),
        ('patient', 'Seleccionar paciente directamente'),
    ]

    source = forms.ChoiceField(
        label='Origen de la consulta',
        choices=SOURCE_CHOICES,
        initial='appointment',
        # `attrs` acá porque StyledFieldsMixin deja los RadioSelect sin
        # clases a propósito (ver users/forms.py) — cada radio necesita el
        # mismo estilo que un checkbox (CHECKBOX_CLASSES), no el de un
        # input de texto.
        widget=forms.RadioSelect(attrs={'class': CHECKBOX_CLASSES}),
    )
    appointment = forms.ChoiceField(label='Cita', choices=[], required=False)
    patient = forms.ChoiceField(label='Paciente', choices=[], required=False, widget=forms.Select(attrs={'autofocus': True}))

    def clean(self):
        cleaned_data = super().clean()
        source = cleaned_data.get('source')
        if source == 'appointment' and not cleaned_data.get('appointment'):
            self.add_error('appointment', 'Selecciona una cita.')
        elif source == 'patient' and not cleaned_data.get('patient'):
            self.add_error('patient', 'Selecciona un paciente.')
        return cleaned_data


class ConsultationServiceForm(StyledFieldsMixin, forms.Form):
    """Agrega un servicio del catálogo a una consulta abierta.

    `service` se completa en la vista con los servicios activos del
    catálogo (ver core/views.py::service_choices) — solo tiene sentido
    ofrecer servicios que la clínica sigue prestando.
    """

    service = forms.ChoiceField(label='Servicio', choices=[], widget=forms.Select(attrs={'autofocus': True}))


class ConsultationProgressForm(StyledFieldsMixin, forms.Form):
    """Diagnóstico y tratamiento de una consulta, editables mientras sigue
    en curso — es lo que después arma el reporte (ver consultation_report
    en core/views.py)."""

    diagnosis = forms.CharField(
        label='Diagnóstico',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Ej. Caries en pieza 36, sin complicaciones.'}),
    )
    treatment = forms.CharField(
        label='Tratamiento',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Ej. Resina compuesta, control en 15 días.'}),
    )


class PatientConditionForm(StyledFieldsMixin, forms.Form):
    """Un antecedente médico o alergia del paciente (ver sidebar
    "Antecedentes médicos" en pages/consultations/detail.html). Vive en el
    paciente, no en la consulta puntual: aplica a todas sus consultas."""

    description = forms.CharField(
        label='Antecedente o alergia',
        widget=forms.TextInput(attrs={'autofocus': True, 'placeholder': 'Ej. Alergia a la penicilina'}),
    )


# Estado de una pieza dental en el odontograma (ver pages/patients/odontogram.html):
#   - Sano: sin novedad.
#   - Con caries / observación: se detectó algo, todavía sin tratar —
#     distinto de "Tratado" porque a un consultorio le importa saber qué
#     está pendiente, no solo qué ya se hizo.
#   - Tratado: ya se intervino (resina, corona, endodoncia, etc.) — el
#     detalle exacto de qué se hizo vive en la descripción de cada
#     intervención del historial, no en el estado en sí.
#   - Ausente / extraído: la pieza ya no está.
# Mismo vocabulario reutilizado por components/tooth_badge.html.
TOOTH_STATUS_CHOICES = [
    ('healthy', 'Sano'),
    ('caries', 'Con caries / observación'),
    ('treated', 'Tratado'),
    ('missing', 'Ausente / extraído'),
]


class ToothRecordForm(StyledFieldsMixin, forms.Form):
    """Registra una intervención sobre una pieza puntual del odontograma
    y actualiza su estado actual (ver patient_odontogram/
    patient_tooth_add_record en core/views.py).

    Se instancia una vez POR DIENTE en la misma página (32 en total, uno
    por cada pieza permanente) — cada instancia se crea con un `auto_id`
    distinto (`id_tooth_<número>_%s`) para que los ids de los campos no
    choquen entre sí en el DOM.
    """

    status = forms.ChoiceField(label='Nuevo estado', choices=TOOTH_STATUS_CHOICES)
    note = forms.CharField(
        label='Descripción de la intervención',
        widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Ej. Resina compuesta en cara oclusal'}),
    )
