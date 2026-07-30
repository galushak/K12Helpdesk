from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DeliveryReceipt:
    provider: str
    external_message_id: str
    thread_id: str = ""


class TicketMailBackend(Protocol):
    def send_public_reply(self, *, ticket, message) -> DeliveryReceipt:
        """Send one public ticket reply and return provider identifiers."""


class DisabledMailBackend:
    def send_public_reply(self, *, ticket, message) -> DeliveryReceipt:
        raise RuntimeError("Ticket email is disabled. Configure the Gmail adapter before sending.")

