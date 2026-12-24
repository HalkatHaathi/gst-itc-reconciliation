from psycopg.types.json import Jsonb

from .auth import User


def month_changed(conn, user: User, period: str) -> None:
    """This person loaded or changed the month's data, so someone else should sign it off."""
    conn.execute("insert into month_change (tenant_id, period, user_id) values (%s, %s, %s) on conflict do nothing", (user.tenant_id, period, user.id))


def audit(conn, user: User, action: str, object_type: str, object_id, before=None, after=None):
    """Written in the caller's transaction, so a change and its record commit or fail together."""
    conn.execute(
        "insert into audit_event (tenant_id, actor_id, actor_email, role, action, object_type, object_id, before, after)"
        " values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (user.tenant_id, user.id, user.email, user.role, action, object_type, str(object_id),
         Jsonb(before) if before is not None else None, Jsonb(after) if after is not None else None),
    )
