from fastapi import HTTPException

WHY = {
    "composition": "A composition taxpayer cannot claim input tax credit, so there is nothing to reconcile it against. This system will not produce a reconciliation for one.",
    "unregistered": "An unregistered buyer has no input tax credit to claim, so this system will not produce a reconciliation for one.",
}


def require_regular(conn, tenant_id: int):
    reg = conn.execute("select registration from tenant where id = %s", (tenant_id,)).fetchone()["registration"]
    if reg != "regular":
        raise HTTPException(409, WHY[reg])
