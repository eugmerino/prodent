from django.urls import path

from . import views

app_name = 'users'

# Rutas (paths) en español porque son de cara al personal que administra
# el sistema — aparecen en la barra de direcciones. Los `name=` de cada
# ruta, en cambio, son código (se usan en {% url %} y reverse()), así que
# van en inglés siguiendo el estándar del proyecto.
urlpatterns = [
    path('usuarios/', views.user_list, name='list'),
    path('usuarios/nuevo/', views.user_create, name='create'),
    path('usuarios/<int:pk>/editar/', views.user_edit, name='edit'),
    path('usuarios/<int:pk>/alternar-activo/', views.user_toggle_active, name='toggle_active'),

    path('usuarios/roles/', views.role_list, name='role_list'),
    path('usuarios/roles/nuevo/', views.role_create, name='role_create'),
    path('usuarios/roles/<int:pk>/editar/', views.role_edit, name='role_edit'),
    path('usuarios/roles/<int:pk>/eliminar/', views.role_delete, name='role_delete'),
]
