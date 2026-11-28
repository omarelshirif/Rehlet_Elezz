from django.utils import translation


class ArabicApiMessages:
    """Whoever reads an API message reads it on an Arabic page, so the ready-made ones
    ("This field is required.") are given in Arabic. Only for the API: LANGUAGE_CODE stays
    as it is, since changing it would also turn the admin to Arabic and change how every
    template writes dates and decimals."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith('/api/'):
            return self.get_response(request)
        with translation.override('ar'):
            return self.get_response(request)
