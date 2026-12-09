from rest_framework import authentication


class SessionAuthentication(authentication.SessionAuthentication):
    """Autenticación por sesión de Django que responde 401 cuando no hay sesión.

    La clase original de DRF no define `authenticate_header`, por lo que DRF
    responde 403 tanto sin sesión como sin permiso. Con este encabezado el
    frontend distingue "sin sesión" (401) de "cuenta sin acceso" (403).
    """

    def authenticate_header(self, request):
        return "Session"
