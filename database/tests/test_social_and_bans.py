import pytest

from database.repositories.friends_list_repo import FriendsListRepo
from database.repositories.host_ban_repo import HostBanRepo
from database.repositories.known_peer_repo import KnownPeerRepo
from database.repositories.user_repo import UserRepo


def test_known_peer_and_host_ban_repos(db_session):
    user_repo = UserRepo()
    peer_repo = KnownPeerRepo()
    ban_repo = HostBanRepo()

    # Requires local user first
    user_repo.create_user(db_session, "Host", "User")
    db_session.commit()

    peer_pk = b"peer-public-key-1"
    peer = peer_repo.create_knownPeer(db_session, peer_pk)
    db_session.commit()
    assert peer.peer_public_key == peer_pk
    assert peer_repo.get_peer_publicKey(db_session) == peer_pk
    assert peer_repo.get_peer_firstSeen(db_session, peer_pk) is not None
    assert peer_repo.get_peer_lastSeen(db_session, peer_pk) is not None
    assert peer_repo.update_peer_lastSeen(db_session, peer_pk) is not None

    # Ban known peer
    ban = ban_repo.create_hostBan(db_session, peer_pk, "Griefing controller")
    db_session.commit()
    assert ban.ban_reason == "Griefing controller"
    assert ban_repo.get_bannedAt(db_session, peer_pk) is not None
    assert ban_repo.get_bannedReason(db_session, peer_pk) == "Griefing controller"

    ban_repo.update_bannedReason(db_session, peer_pk, "Repeated disconnects")
    db_session.commit()
    assert ban_repo.get_bannedReason(db_session, peer_pk) == "Repeated disconnects"

    assert ban_repo.delete_hostBan(db_session, peer_pk) is True
    assert ban_repo.delete_hostBan(db_session, peer_pk) is False
    assert peer_repo.delete_knownPeer(db_session, peer_pk) is True
    assert peer_repo.delete_knownPeer(db_session, peer_pk) is False


def test_friends_list_repo_lifecycle(db_session):
    user_repo = UserRepo()
    friends_repo = FriendsListRepo()

    # Fails without local user
    with pytest.raises(ValueError):
        friends_repo.add_friend(db_session, b"friend-pk")

    user_repo.create_user(db_session, "Player", "One")
    db_session.commit()

    friend_pk = b"friend-public-key-1"
    entry = friends_repo.add_friend(db_session, friend_pk, direction="INCOMING")
    db_session.commit()
    assert entry.status == "PENDING"
    assert len(friends_repo.get_friendsList(db_session)) == 0
    assert friends_repo.get_status(db_session, friend_pk) == "PENDING"
    assert friends_repo.get_createdAt(db_session, friend_pk) is not None
    assert len(friends_repo.get_pending_request(db_session)) == 1

    friends_repo.update_status(db_session, friend_pk, "ACCEPTED")
    friends_repo.update_acceptedAt(db_session, friend_pk)
    db_session.commit()
    assert len(friends_repo.get_friendsList(db_session)) == 1
    assert friends_repo.get_status(db_session, friend_pk) == "ACCEPTED"
    assert friends_repo.get_acceptedAt(db_session, friend_pk) is not None

    assert friends_repo.delete_friend(db_session, friend_pk) is True
    assert friends_repo.delete_friend(db_session, friend_pk) is False
