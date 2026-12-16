import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

import database.database as db_module
from database.base import Base
from database.repositories.user_repo import UserRepo
from database.repositories.user_settings_repo import UserSettingsRepo


def test_init_db_and_get_session_enables_foreign_keys(tmp_path, monkeypatch):
    test_db = tmp_path / "test_ptc.db"
    test_engine = create_engine(f"sqlite:///{test_db}")

    @event.listens_for(test_engine, "connect")
    def _fk(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "Session", sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False))

    db_module.init_db()
    assert test_db.exists()

    session = db_module.get_session()
    try:
        fk_enabled = session.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk_enabled == 1
    finally:
        session.close()
        test_engine.dispose()


def test_user_repo_crud_and_missing_user_errors(db_session):
    repo = UserRepo()

    # Empty DB getters and update guards
    assert repo.get_local_id(db_session) is None
    assert repo.delete_user(db_session) is False
    assert repo.update_local_firstName(db_session, "Bob") is None
    assert repo.update_local_lastName(db_session, "Smith") is None
    with pytest.raises(ValueError, match="user does not exist"):
        repo.update_local_publicKey(db_session, b"new-key")
    with pytest.raises(ValueError, match="user does not exist"):
        repo.update_local_passwordHash(db_session, "new-hash")

    # Create user (also creates default UserSettings)
    user = repo.create_user(db_session, "Alice", "Tester")
    db_session.commit()
    assert user.first_name == "Alice"
    assert user.last_name == "Tester"
    assert repo.get_local_firstName(db_session) == "Alice"
    assert repo.get_local_lastName(db_session) == "Tester"
    assert repo.get_local_publicKey(db_session) == b"public_key"
    assert repo.get_local_passwordHash(db_session) == "password"

    # Updates
    repo.update_local_publicKey(db_session, b"pk-123")
    repo.update_local_passwordHash(db_session, "hashed-pw")
    repo.update_local_firstName(db_session, "Alicia")
    repo.update_local_lastName(db_session, "Updated")
    assert repo.get_local_publicKey(db_session) == b"pk-123"
    assert repo.get_local_passwordHash(db_session) == "hashed-pw"
    assert repo.get_local_firstName(db_session) == "Alicia"
    assert repo.get_local_lastName(db_session) == "Updated"

    # Delete cascades to settings
    assert repo.delete_user(db_session) is True
    assert repo.get_local_id(db_session) is None


def test_user_settings_repo_crud_and_boundaries(db_session):
    user_repo = UserRepo()
    settings_repo = UserSettingsRepo()

    # Creating settings without a user raises ValueError
    with pytest.raises(ValueError):
        settings_repo.create_userSettings(db_session)

    user_repo.create_user(db_session, "Sam", "Dev")
    db_session.commit()

    assert settings_repo.get_local_settingsID(db_session) is not None
    assert settings_repo.get_local_settingsDisplayName(db_session) is not None
    assert settings_repo.get_local_profilePicture(db_session) is None
    assert settings_repo.get_local_notificationPrefs(db_session) == 1
    assert settings_repo.get_local_audioVolume(db_session) == 50

    settings_repo.update_local_displayName(db_session, "Sammy")
    settings_repo.update_local_notificationPrefs(db_session, 0)
    settings_repo.update_local_audioVolume(db_session, 85)
    assert settings_repo.get_local_settingsDisplayName(db_session) == "Sammy"
    assert settings_repo.get_local_notificationPrefs(db_session) == 0
    assert settings_repo.get_local_audioVolume(db_session) == 85

    assert settings_repo.delete_local_profilePicture(db_session) is True
