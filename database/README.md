# Pass the Controller | Database

## Overview

The Pass the Controller database utilizes SQLite and SQLAlchemy to manage application data, user information, settings, known peers, friendships, bans, roles, permissions, and room state.

The database utilizes a repository-based architecture, allowing developers to interact with the database through predefined Python functions without writing SQL queries directly.

Each installation maintains its own local database and supports one local user for the initial MVP.

Real-time game streaming, voice communication, network signaling, and controller input transmission are handled separately from the database.

## Database Initialization

```python
from database.database import init_db, get_session

init_db()
```

Repository functions require a SQLAlchemy session to interact with the database.

```python
with get_session() as session:
    # Repository function calls
```

## Table of Contents

- [USER](#user)
- [USER_SETTINGS](#user_settings)
- [KNOWN_PEER](#known_peer)
- [HOST_BAN](#host_ban)
- [FRIENDSHIP](#friendship)
- [ROLES](#roles)
- [PERMISSIONS](#permissions)
- [ROLE_PERMISSIONS](#role_permissions)
- [ROOM](#room)
- [ROOM_SETTINGS](#room_settings)
- [ROOM_MEMBER](#room_member)

---

## USER

### Import

```python
from database.repositories.user_repo import UserRepo
```

Manages the local user's information and identity. Since the MVP supports one local user per database, local user functions do not require a user ID.

### Create

```python
def create_user(self, session: Session, newFName: str, newLName: str) -> User:
```

Creates a new local user and their default user settings.

### Get

```python
def get_local_id(self, session: Session) -> User | None:
```

Retrieves the local user record containing the user's ID.

```python
def get_local_publicKey(self, session: Session) -> User | None:
```

Retrieves the local user's public key.

```python
def get_local_passwordHash(self, session: Session) -> User | None:
```

Retrieves the local user's stored password hash.

```python
def get_local_firstName(self, session: Session) -> User | None:
```

Retrieves the local user's first name.

```python
def get_local_lastName(self, session: Session) -> User | None:
```

Retrieves the local user's last name.

### Update

```python
def update_local_publicKey(self, session: Session, newPublicKey: bytes) -> User | None:
```

Updates the local user's public key.

```python
def update_local_passwordHash(self, session: Session, newPasswordHash: str) -> User | None:
```

Updates the local user's password hash.

```python
def update_local_firstName(self, session: Session, newFirstName: str) -> User | None:
```

Updates the local user's first name.

```python
def update_local_lastName(self, session: Session, newLastName: str) -> User:
```

Updates the local user's last name.

### Delete

```python
def delete_user(self, session: Session) -> bool:
```

Deletes the local user and associated records subject to cascade deletion.

---

## USER_SETTINGS

### Import

```python
from database.repositories.user_settings_repo import UserSettingsRepo
```

Manages the local user's application preferences and profile information.

### Create

```python
def create_userSettings(self, session: Session) -> UserSettings:
```

Creates default settings for the local user.

### Get

```python
def get_local_settingsID(self, session: Session) -> UserSettings | None:
```

Retrieves the user ID associated with the local user's settings.

```python
def get_local_settingsDisplayName(self, session: Session) -> UserSettings | None:
```

Retrieves the local user's display name.

```python
def get_local_profilePicture(self, session: Session) -> UserSettings | None:
```

Retrieves the stored profile picture reference.

```python
def get_local_notificationPrefs(self, session: Session) -> UserSettings | None:
```

Retrieves the local user's notification preferences.

```python
def get_local_audioVolume(self, session: Session) -> UserSettings | None:
```

Retrieves the local user's audio volume preference.

### Update

```python
def update_local_settingsID(self, session: Session, newUserID: str) -> UserSettings | None:
```

Updates the user ID associated with the settings record.

```python
def update_local_displayName(self, session: Session, newDisplayName: str) -> UserSettings | None:
```

Updates the local user's display name.

```python
def update_local_notificationPrefs(self, session: Session, newPref: int) -> UserSettings | None:
```

Updates the local user's notification preferences.

```python
def update_local_audioVolume(self, session: Session, newVolume: int) -> UserSettings | None:
```

Updates the local user's audio volume preference.

### Delete

```python
def delete_local_profilePicture(self, session: Session) -> bool:
```

Removes the stored profile picture reference. Deletion of the actual image file is handled separately.

---

## KNOWN_PEER

### Import

```python
from database.repositories.known_peer_repo import KnownPeerRepo
```

Stores information about previously encountered peers. Peers are identified by their public keys.

### Create

```python
def create_knownPeer(self, session: Session, peerPublicKey: bytes) -> Known_Peer:
```

Registers a known peer and initializes their first-seen and last-seen timestamps.

### Get

```python
def get_peer_publicKey(self, session: Session) -> bytes | None:
```

Retrieves the first selected known peer's public key.

```python
def get_peer_firstSeen(self, session: Session, peerPublicKey: bytes) -> UserSettings | None:
```

Retrieves the timestamp indicating when the specified peer was first encountered.

```python
def get_peer_lastSeen(self, session: Session, peerPublicKey: bytes) -> UserSettings | None:
```

Retrieves the timestamp indicating when the specified peer was last encountered.

### Update

```python
def update_peer_lastSeen(self, session: Session, peerPublicKey: bytes) -> UserSettings | None:
```

Updates the specified peer's last-seen timestamp to the current UTC time.

### Delete

```python
def delete_knownPeer(self, session, peerPublicKeyToRemove: bytes) -> bool:
```

Deletes the specified known peer.

---

## HOST_BAN

### Import

```python
from database.repositories.host_ban_repo import HostBanRepo
```

Manages peers who have been banned by the local user. A peer must exist in the KNOWN_PEER table before being banned.

### Create

```python
def create_hostBan(self, session: Session, peerPublicKey: bytes, bannedReason: str) -> HostBan:
```

Creates a host ban for the specified peer and records the ban reason and timestamp.

### Get

```python
def get_bannedAt(self, session: Session, peerPublicKey: bytes) -> HostBan:
```

Retrieves the timestamp indicating when the specified peer was banned.

```python
def get_bannedReason(self, session: Session, peerPublicKey: bytes) -> HostBan:
```

Retrieves the reason the specified peer was banned.

### Update

```python
def update_bannedReason(self, session: Session, peerPublicKey: bytes, newReason: str) -> HostBan | None:
```

Updates the ban reason for the specified peer.

### Delete

```python
def delete_hostBan(self, session: Session, peerPublicKeyToRemove: bytes) -> bool:
```

Removes the host ban associated with the specified peer.

---

## FRIENDSHIP

### Import

```python
from database.repositories.friends_list_repo import FriendListRepo
```

Manages friendships and incoming or outgoing friend requests.

### Create

```python
def add_friend(self, session: Session, newFriendPublicKey: bytes, direction: str = "OUTGOING") -> FriendsList:
```

Creates a pending friend request for the specified peer.

The direction parameter identifies whether the friend request is incoming or outgoing.

### Get

```python
def get_friendsList(self, session: Session) -> FriendsList:
```

Retrieves accepted friendships.

```python
def get_createdAt(self, session: Session, friendPublicKey: bytes) -> FriendsList:
```

Retrieves the timestamp indicating when the friendship record was created.

```python
def get_status(self, session: Session, friendPublicKey: bytes) -> FriendsList:
```

Retrieves the current status of the specified friendship.

```python
def get_acceptedAt(self, session: Session, friendPublicKey: bytes) -> FriendsList:
```

Retrieves the timestamp indicating when the friend request was accepted.

```python
def get_pending_request(self, session: Session) -> list[FriendsList] | None:
```

Retrieves pending incoming friend requests.

### Update

```python
def update_status(self, session: Session, friendPublicKey: bytes, newStatus: str) -> FriendsList | None:
```

Updates the status of the specified friendship.

```python
def update_acceptedAt(self, session: Session, friendPublicKey: bytes) -> FriendsList | None:
```

Records the current UTC timestamp for an accepted friendship.

### Delete

```python
def delete_friend(self, session: Session, friendPublicKey: bytes) -> bool:
```

Deletes the specified friendship or friend request.

---

## ROLES

### Import

```python
from database.repositories.roles_repo import RolesRepo
```

Manages roles used by the application's role-based access control (RBAC) system.

### Create

```python
def create_role(self, session: Session, roleName: str) -> Roles:
```

Creates a new role with the specified name.

### Get

```python
def get_role(self, session: Session, nameOfRole: str) -> Roles | None:
```

Retrieves the specified role by name.

```python
def get_all_roles(self, session: Session, nameOfRole: str) -> Roles | None:
```

Retrieves all available roles.

### Update

```python
def update_role(self, session: Session, nameOfRole: str) -> Roles | None:
```

Updates an existing role.

### Delete

```python
def delete_role(self, session: Session, nameOfRole: str) -> bool:
```

Deletes the specified role and associated role-permission records subject to cascade deletion.

---

## PERMISSIONS

### Import

```python
from database.repositories.permissions_repo import PermissionsRepo
```

Manages permissions that can be assigned to application roles.

### Create

```python
def create_permission(self, session: Session, permissionName: str) -> Permissions:
```

Creates a new permission with the specified name.

### Get

```python
def get_perm(self, session: Session, nameOfPerm: str) -> Permissions | None:
```

Retrieves the specified permission by name.

```python
def get_all_perms(self, session: Session) -> list[Permissions] | None:
```

Retrieves all available permissions.

### Update

```python
def update_perm(self, session: Session, currentName: str, newName: str) -> Permissions | None:
```

Updates the name of an existing permission.

### Delete

```python
def delete_perm(self, session: Session, nameOfPerm: str) -> bool:
```

Deletes the specified permission.

---

## ROLE_PERMISSIONS

### Import

```python
from database.repositories.role_permissions_repo import RolePermissionRepo
```

Manages relationships between roles and permissions. A role may contain multiple permissions.

### Create

```python
def create_rolePerm(self, session: Session, nameOfRole: str, nameOfPerm: str) -> RolePermission:
```

Assigns the specified permission to the specified role.

### Get

```python
def get_rolePerm(self, session: Session, nameOfRole: str) -> list[RolePermission]:
```

Retrieves the permissions associated with the specified role.

### Update

<!-- TODO: Verify the default parameter values against the final implementation. -->

```python
def update_rolePerm(self, session: Session, nameOfRole: str, nameOfPerm: str, newNameOfRole: str = nameOfRole, newNameOfPerm: str = nameOfPerm) -> RolePermission | None:
```

Updates an existing relationship between a role and a permission.

### Delete

```python
def delete_rolePerm(self, session: Session, nameOfRole: str, nameOfPerm) -> bool:
```

Removes the specified permission from the specified role.

---

## ROOM

### Import

```python
from database.repositories.room_repo import RoomRepo
```

Manages temporary rooms created by users. Rooms are identified by their room IDs and associated with an owner through the owner's public key.

### Create

```python
def create_room(self, session: Session, ownerPK: bytes, roomName: str) -> Room:
```

Creates a new room using the owner's public key and the specified room name.

### Get

```python
def get_allRooms(self, session: Session) -> list[Rooms]:
```

Retrieves all existing room records.

```python
def get_roomByName(self, session: Session, roomName: str) -> Rooms | None:
```

Retrieves the room associated with the specified room name.

### Delete

```python
def delete_room(self, session: Session, ownerPK: bytes) -> bool:
```

Deletes the room associated with the specified owner public key.

Associated room settings and membership records are subject to cascade deletion.

---

## ROOM_SETTINGS

### Import

```python
from database.repositories.room_settings_repo import RoomSettingsRepo
```

Manages configuration settings associated with existing rooms.

### Create

```python
def create_roomSettings(self, session: Session, roomID: str) -> RoomSettings:
```

Creates default room settings for the specified room.

### Get

```python
def get_maxMemberLimit(self, session: Session, roomID: str) -> int:
```

Retrieves the maximum number of members permitted in the specified room.

```python
def get_isOpen(self, session: Session, roomID: str) -> int:
```

Retrieves whether the specified room is open.

### Update

```python
def update_maxMemberLimit(self, session: Session, roomID: str, newMaxLimit: int) -> RoomSettings | None:
```

Updates the maximum number of members permitted in the specified room.

```python
def update_isOpen(self, session: Session, roomID: str) -> bool:
```

Toggles the specified room between an open and closed state.

---

## ROOM_MEMBER

### Import

```python
from database.repositories.room_member_repo import RoomMemberRepo
```

Manages room membership, member roles, mute status, and controller ownership.

### Create

```python
def create_roomMembership(self, session: Session, memberKey: bytes, roomID: str, roleName: str, roomDisplayName: str) -> RoomMember:
```

Creates a membership record for the specified peer and room.

### Get

```python
def get_allMembers(self, session: Session, roomID: str) -> list[RoomMember]:
```

Retrieves all members belonging to the specified room.

```python
def get_oneMember(self, session: Session, roomID: str, memberPublicKey: bytes) -> RoomMember | None:
```

Retrieves a specific member belonging to the specified room.

```python
def get_memberCount(self, session: Session, roomID: str) -> int:
```

Retrieves the total number of members belonging to the specified room.

```python
def get_controlHolder(self, session: Session, roomID: str) -> RoomMember:
```

Retrieves the member who currently possesses controller ownership.

### Update

```python
def update_memberRole(self, session: Session, roomID: str, memberPublicKey: str, newRole: str) -> RoomMember | None:
```

Updates the role assigned to the specified room member.

```python
def update_isMuted(self, session: Session, roomID: str, memberPublicKey: str, isMuted: bool) -> RoomMember | None:
```

Updates the mute status of the specified room member.

```python
def set_controlHolder(self, session: Session, roomID: str, memberPublicKey: bytes) -> RoomMember | None:
```

Transfers controller ownership to the specified room member.

### Delete

```python
def kick_roomMember(self, session: Session, roomID: str, memberPublicKey: str) -> bool:
```

Removes the specified member from the room.
