from fastapi import APIRouter, HTTPException, Request

from app.db import connect
from app.schemas import MentorPreferences


router = APIRouter(prefix="/api/users", tags=["users"])


def _database_path(request: Request):
    return request.app.state.confusion_service.database_path


@router.get("")
def list_users(request: Request) -> list[dict]:
    with connect(_database_path(request)) as connection:
        rows = connection.execute(
            """SELECT id, name, role, xp, mentor_opt_in, is_available
               FROM users WHERE is_simulation_persona = 0 ORDER BY role, id"""
        ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "role": row["role"],
            "xp": row["xp"],
            "mentor_opt_in": bool(row["mentor_opt_in"]),
            "is_available": bool(row["is_available"]),
        }
        for row in rows
    ]


@router.patch("/{user_id}/mentor-preferences")
def update_mentor_preferences(user_id: str, payload: MentorPreferences, request: Request) -> dict:
    with connect(_database_path(request)) as connection:
        cursor = connection.execute(
            """UPDATE users SET mentor_opt_in = ?, is_available = ?
               WHERE id = ? AND role = 'student' AND is_simulation_persona = 0""",
            (int(payload.mentor_opt_in), int(payload.is_available), user_id),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=404, detail=f"Unknown student: {user_id}")
    return {
        "user_id": user_id,
        "mentor_opt_in": payload.mentor_opt_in,
        "is_available": payload.is_available,
    }
