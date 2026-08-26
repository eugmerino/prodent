"""
URL configuration for prodent project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
"""
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),

    # Login/logout del sitio (no el del admin: ver LOGIN_URL en settings.py).
    # Vive a nivel de proyecto porque es un punto de entrada transversal,
    # no una operación de "gestión de usuarios" en sí.
    path(
        'iniciar/',
        LoginView.as_view(template_name='pages/users/login.html', redirect_authenticated_user=True),
        name='login',
    ),
    path('salir/', LogoutView.as_view(), name='logout'),

    # La raíz del sitio ('') ya no redirige al panel interno: la sirve
    # directo core.urls con el sitio público de la clínica (ver
    # public_home() en core/views.py). El panel de gestión sigue en
    # /inicio/ (LOGIN_REDIRECT_URL en settings.py).
    path('', include('core.urls')),
    path('', include('users.urls')),
]
