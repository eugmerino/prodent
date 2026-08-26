from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=get_user_model())
def create_user_profile(sender, instance, created, **kwargs):
    """Crea el UserProfile apenas se crea un Usuario, sin importar por
    dónde se haya dado de alta (nuestro formulario, el admin de Django,
    `createsuperuser`, etc.) — así `usuario.profile` siempre existe."""
    if created:
        UserProfile.objects.get_or_create(user=instance)
