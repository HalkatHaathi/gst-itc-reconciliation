"""What the owner said about a supplier's purchases. Asked once per supplier and remembered.
shortcut: one answer per supplier, so a shop that sells both stock and staff food gets one answer; ask per kind of purchase if that proves too coarse."""
import re


def supplier_key(gstin: str, name: str) -> str:
    g = (gstin or "").strip().upper()
    return g if g and g != "UNREGISTERED" else "name:" + re.sub(r"\s+", " ", name or "").strip().lower()


def answers(conn, tenant_id: int) -> dict:
    return {r["supplier_key"]: r["answer"] for r in conn.execute("select supplier_key, answer from purchase_answer where tenant_id = %s", (tenant_id,)).fetchall()}
