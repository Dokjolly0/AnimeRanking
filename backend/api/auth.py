from __future__ import annotations

from allauth.usersessions.models import UserSession
from django.contrib.auth import logout as django_logout
from django.middleware.csrf import get_token
from ninja import Router
from ninja.security import SessionAuth

from apps.accounts.services import revoke_all_sessions

router = Router(tags=["auth"])
session_auth = SessionAuth()


@router.get("/csrf", auth=None)
def get_csrf_token(request):
    """Garantisce il cookie CSRF e restituisce il token per l'header X-CSRFToken."""
    return {"csrfToken": get_token(request)}


@router.post("/logout", auth=session_auth)
def logout_current_session(request):
    """Termina SOLO la sessione corrente; le altre restano attive."""
    user = request.user
    old_session_key = request.session.session_key
    django_logout(request)
    if old_session_key:
        UserSession.objects.filter(user_id=user.pk, session_key=old_session_key).delete()
    return {"detail": "Sessione corrente terminata."}


@router.post("/logout-all", auth=session_auth)
def logout_all_sessions(request):
    """Revoca tutte le sessioni dell'utente su tutti i dispositivi."""
    revoke_all_sessions(request.user)
    django_logout(request)
    return {"detail": "Tutte le sessioni sono state revocate."}
