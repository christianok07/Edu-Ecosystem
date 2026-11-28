"""Idempotent XP ledger operations shared by assessment and peer-help services."""

from typing import Any


def award_xp(connection: Any, user_id: str, amount: int, reason: str, source_key: str, now: str) -> int:
    cursor = connection.execute(
        """INSERT OR IGNORE INTO xp_events(user_id, amount, reason, source_key, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, amount, reason, source_key, now),
    )
    if cursor.rowcount != 1:
        return 0
    connection.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (amount, user_id))
    return amount
