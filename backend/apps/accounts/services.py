from __future__ import annotations

from allauth.usersessions.models import UserSession
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.sessions.models import Session


def revoke_all_sessions(user: AbstractBaseUser) -> int:
    """Revoca lato server tutte le sessioni dell'utente, su ogni dispositivo.

    Usa UserSession di django-allauth per le sessioni tracciate e, come difesa
    aggiuntiva, elimina anche eventuali sessioni Django residue riconducibili
    all'utente. Ritorna il numero di sessioni/record rimossi (indicativo).
    """
    user_id = str(user.pk)
    removed = 0

    for user_session in list(UserSession.objects.filter(user_id=user.pk)):
        user_session.end()
        removed += 1

    for session in Session.objects.iterator():
        try:
            data = session.get_decoded()
        except Exception:  # sessione corrotta o non decodificabile
            continue
        if str(data.get("_auth_user_id", "")) == user_id:
            session.delete()
            removed += 1
    return removed
