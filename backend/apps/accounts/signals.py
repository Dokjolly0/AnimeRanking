from __future__ import annotations

from allauth.account import signals as account_signals

from apps.accounts.services import revoke_all_sessions


def revoke_sessions_on_password_event(sender, user=None, **kwargs) -> None:
    """Reset/cambio password revoca tutte le sessioni dell'utente."""
    if user is not None:
        revoke_all_sessions(user)


def connect_signal_receivers() -> None:
    for signal, uid in (
        (account_signals.password_changed, "accounts.revoke_sessions.password_changed"),
        (account_signals.password_set, "accounts.revoke_sessions.password_set"),
        (account_signals.password_reset, "accounts.revoke_sessions.password_reset"),
    ):
        signal.connect(
            revoke_sessions_on_password_event,
            dispatch_uid=uid,
            weak=False,
        )
