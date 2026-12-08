import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from database.base import Base
from database.models.friends_list import FriendsList  # noqa: F401
from database.models.host_ban import HostBan  # noqa: F401
from database.models.known_peer import KnownPeer  # noqa: F401
from database.models.permissions import Permissions  # noqa: F401
from database.models.role_permissions import RolePermission  # noqa: F401
from database.models.roles import Roles  # noqa: F401
from database.models.room import Room  # noqa: F401
from database.models.room_member import RoomMember  # noqa: F401
from database.models.room_settings import RoomSettings  # noqa: F401
from database.models.user import User  # noqa: F401
from database.models.user_settings import UserSettings  # noqa: F401


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
