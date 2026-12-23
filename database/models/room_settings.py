from sqlalchemy import String, LargeBinary, CheckConstraint, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column
from database.base import Base

# User Settings table
class RoomSettings(Base):
    __tablename__ = "ROOM_SETTINGS"
    __table_args__ = (
    CheckConstraint( "(room_status = 'PUBLIC' AND max_member_limit BETWEEN 2 AND 15) " "OR " "(room_status = 'PRIVATE' AND max_member_limit = 100)", name="check_room_capacity"), )
    room_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("ROOM.room_id"),
        primary_key = True,
        nullable = False
    )

    max_member_limit: Mapped[int] = mapped_column(
        Integer,
        nullable = False
    )

    is_open: Mapped[int] = mapped_column(
        Integer,
        CheckConstraint("is_open IN (0,1)"),
        nullable = False
    )

    room_status: Mapped[str] = mapped_column(
        String,
        CheckConstraint("room_status IN ('PUBLIC','PRIVATE')"),
        nullable = False
    )