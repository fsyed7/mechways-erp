from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ArchitectureConfig(AppConfig):
    default_auto_field = 'django.db.models.AutoField'
    name = 'architecture'
    verbose_name = _('Project management')

    def ready(self):
        from architecture.admin_config import configure_mechways_admin
        configure_mechways_admin()
