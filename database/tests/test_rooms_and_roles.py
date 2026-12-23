import pytest
from sqlalchemy.exc import IntegrityError

from database.repositories.permissions_repo import PermissionsRepo
from database.repositories.role_permissions_repo import RolePermissionRepo
from database.repositories.roles_repo import RolesRepo
from database.repositories.room_member_repo import RoomMemberRepo
from database.repositories.room_repo import RoomRepo
from database.repositories.room_settings_repo import RoomSettingsRepo


def test_roles_permissions_and_role_permissions_repos(db_session):
    roles = RolesRepo()
    perms = PermissionsRepo()
    role_perms = RolePermissionRepo()

    role = roles.create_role(db_session, "HOST")
    perm = perms.create_permission(db_session, "PASS_CONTROLLER")
    db_session.commit()

    assert roles.get_role(db_session, "HOST").role_id == role.role_id
    assert len(roles.get_all_roles(db_session)) == 1
    assert perms.get_perm(db_session, "PASS_CONTROLLER").permission_id == perm.permission_id
    assert len(perms.get_all_perms(db_session)) == 1

    # Assign permission to role
    rp = role_perms.create_rolePerm(db_session, "HOST", "PASS_CONTROLLER")
    db_session.commit()
    assert rp.role_id == role.role_id
    summary = role_perms.get_rolePerm(db_session, "HOST")
    assert summary["role"] == "HOST"
    assert "PASS_CONTROLLER" in summary["permissions"]

    # Update role & perm names
    roles.update_role(db_session, "HOST", "OWNER")
    perms.update_perm(db_session, "PASS_CONTROLLER", "RECLAIM_CONTROLLER")
    db_session.commit()
    assert roles.get_role(db_session, "OWNER") is not None
    assert perms.get_perm(db_session, "RECLAIM_CONTROLLER") is not None

    # Delete role_perm, perm, role
    assert role_perms.delete_rolePerm(db_session, "OWNER", "RECLAIM_CONTROLLER") is True
    db_session.commit()
    assert role_perms.delete_rolePerm(db_session, "OWNER", "RECLAIM_CONTROLLER") is False
    assert perms.delete_perm(db_session, "RECLAIM_CONTROLLER") is True
    db_session.commit()
    assert perms.delete_perm(db_session, "MISSING") is False
    assert roles.delete_role(db_session, "OWNER") is True
    db_session.commit()
    assert roles.delete_role(db_session, "MISSING") is False


def test_room_room_settings_and_room_member_repos(db_session):
    roles = RolesRepo()
    room_repo = RoomRepo()
    settings_repo = RoomSettingsRepo()
    member_repo = RoomMemberRepo()

    roles.create_role(db_session, "PLAYER")
    room = room_repo.create_room(db_session, b"host-pk", "Friday Night", "PUBLIC")
    db_session.commit()

    assert len(room_repo.get_allRooms(db_session)) == 1
    assert room_repo.get_roomByID(db_session, room.room_id).room_name == "Friday Night"
    assert room_repo.get_roomByID(db_session, "NONEXISTENT") is None

    # Room settings auto-created or explicitly queried
    assert settings_repo.get_maxMemberLimit(db_session, room.room_id) == 15
    assert settings_repo.get_isOpen(db_session, room.room_id) == 1
    settings_repo.update_maxMemberLimit(db_session, room.room_id, 8)
    db_session.commit()
    assert settings_repo.get_maxMemberLimit(db_session, room.room_id) == 8
    settings_repo.update_isOpen(db_session, room.room_id)
    db_session.commit()
    assert settings_repo.get_isOpen(db_session, room.room_id) == 0

    # Add member & control handoff
    member = member_repo.create_roomMembership(db_session, b"guest-pk", room.room_id, "PLAYER", "Guest")
    db_session.commit()
    assert member.room_display_name == "Guest"
    assert member_repo.get_memberCount(db_session, room.room_id) == 1
    assert member_repo.get_oneMember(db_session, room.room_id, b"guest-pk") is not None
    assert len(member_repo.get_allMembers(db_session, room.room_id)) == 1

    member_repo.update_isMuted(db_session, room.room_id, b"guest-pk", True)
    db_session.commit()
    assert bool(member_repo.get_oneMember(db_session, room.room_id, b"guest-pk").is_muted) is True

    roles.create_role(db_session, "MODERATOR")
    db_session.commit()
    member_repo.update_memberRole(db_session, room.room_id, b"guest-pk", "MODERATOR")
    db_session.commit()
    assert member_repo.get_oneMember(db_session, room.room_id, b"guest-pk").role_id == roles.get_role(db_session, "MODERATOR").role_id

    member_repo.set_controlHolder(db_session, room.room_id, b"guest-pk")
    db_session.commit()
    assert member_repo.get_controlHolder(db_session, room.room_id).member_public_key == b"guest-pk"

    assert member_repo.kick_roomMember(db_session, room.room_id, b"guest-pk") is True
    assert member_repo.kick_roomMember(db_session, room.room_id, b"guest-pk") is False
    assert room_repo.delete_room(db_session, room.room_id) is True
    assert room_repo.delete_room(db_session, room.room_id) is False


def test_room_member_foreign_key_rejects_invalid_room(db_session):
    roles = RolesRepo()
    roles.create_role(db_session, "PLAYER")
    db_session.commit()

    member_repo = RoomMemberRepo()
    with pytest.raises((ValueError, IntegrityError)):
        member_repo.create_roomMembership(db_session, b"pk", "NO_SUCH_ROOM", "PLAYER", "Ghost")
