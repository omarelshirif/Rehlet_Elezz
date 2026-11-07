from django.apps import AppConfig


class ListingsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'listings'

    def ready(self):
        import listings.signals  # noqa: F401
        from listings.background import start_if_needed

        start_if_needed()
