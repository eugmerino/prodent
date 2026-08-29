from django.urls import path

from . import views

# Los paths van en español porque son de cara al público (aparecen en la
# barra de direcciones); los `name=` son código (se usan en {% url %} y
# reverse()), así que van en inglés siguiendo el estándar del proyecto.
urlpatterns = [
    # Sitio público de la clínica: ver public_home() en core/views.py.
    path('', views.public_home, name='public_home'),

    path('inicio/', views.home, name='home'),
    path('configuracion/', views.settings_view, name='settings'),

    path('horarios/', views.schedule_list, name='schedule_list'),
    path('horarios/<str:day>/editar/', views.schedule_edit, name='schedule_edit'),

    path('servicios/', views.service_list, name='service_list'),
    path('servicios/nuevo/', views.service_create, name='service_create'),
    path('servicios/<int:pk>/editar/', views.service_edit, name='service_edit'),
    path('servicios/<int:pk>/alternar-activo/', views.service_toggle_active, name='service_toggle_active'),
    path('servicios/<int:pk>/eliminar/', views.service_delete, name='service_delete'),

    path('pacientes/', views.patient_list, name='patient_list'),
    path('pacientes/nuevo/', views.patient_create, name='patient_create'),
    path('pacientes/<int:pk>/editar/', views.patient_edit, name='patient_edit'),
    path('pacientes/<int:pk>/expediente/', views.patient_record, name='patient_record'),
    path('pacientes/<int:pk>/expediente/antecedentes/', views.patient_add_condition, name='patient_add_condition'),
    path('pacientes/<int:pk>/odontograma/', views.patient_odontogram, name='patient_odontogram'),
    path('pacientes/<int:pk>/odontograma/<int:tooth_number>/agregar/', views.patient_tooth_add_record, name='patient_tooth_add_record'),

    path('citas/', views.appointment_calendar, name='appointment_calendar'),
    path('citas/nueva/', views.appointment_create, name='appointment_create'),
    path('citas/<int:pk>/editar/', views.appointment_edit, name='appointment_edit'),

    path('consultas/', views.consultation_list, name='consultation_list'),
    path('consultas/nueva/', views.consultation_create, name='consultation_create'),
    path('consultas/<int:pk>/', views.consultation_detail, name='consultation_detail'),
    path('consultas/<int:pk>/servicios/agregar/', views.consultation_add_service, name='consultation_add_service'),
    path('consultas/<int:pk>/servicios/<int:index>/eliminar/', views.consultation_remove_service, name='consultation_remove_service'),
    path('consultas/<int:pk>/guardar/', views.consultation_save_progress, name='consultation_save_progress'),
    path('consultas/<int:pk>/finalizar/', views.consultation_finish, name='consultation_finish'),
    path('consultas/<int:pk>/antecedentes/', views.consultation_add_condition, name='consultation_add_condition'),
    path('consultas/<int:pk>/reporte/', views.consultation_report, name='consultation_report'),
]
