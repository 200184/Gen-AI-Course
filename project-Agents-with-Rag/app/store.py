"""Order database + payment gateway. Replace with your real OMS / payment APIs."""
import json
import threading
import uuid
from datetime import datetime, timezone

from .config import ORDERS_FILE


class OrderStore:
    def __init__(self, path=ORDERS_FILE):
        with open(path) as f:
            self._orders = json.load(f)
        self._lock = threading.Lock()
        self.audit_log: list[dict] = []

    def get(self, order_id: str) -> dict | None:
        order = self._orders.get(order_id.strip().upper())
        return dict(order) if order else None

    def issue_refund(self, order_id: str, amount: float, approver: str, note: str) -> dict:
        """Idempotent: refuses to refund the same order twice."""
        with self._lock:
            order = self._orders[order_id]
            if order["refund_status"] != "none":
                raise ValueError(f"Order {order_id} already has refund_status={order['refund_status']}")
            refund_id = f"RF-{uuid.uuid4().hex[:8].upper()}"
            order["refund_status"] = "processed"
            entry = {
                "refund_id": refund_id,
                "order_id": order_id,
                "amount": amount,
                "currency": order["currency"],
                "approver": approver,
                "note": note,
                "at": datetime.now(timezone.utc).isoformat(),
            }
            self.audit_log.append(entry)
            return entry


STORE = OrderStore()
