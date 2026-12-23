from sqlalchemy import select, func
from sqlalchemy.orm import Session
from database.models.room import Room
from database.models.room_settings import RoomSettings
from database.repositories.room_member_repo import RoomMemberRepo



class RoomSettingsRepo:
    # Create -----------------------------------------------------------------------

    def create_roomSettings(self, session: Session, roomID: str, roomStatus: str) -> RoomSettings:
        if not isinstance(roomID, str) or not roomID.strip():
            raise ValueError("ERROR: create_roomSettings() FAILED, invalid room id")

        if not isinstance(roomStatus, str) or not roomStatus.strip():
            raise ValueError("ERROR: create_roomSettings() FAILED, invalid room status")
        elif roomStatus not in ("PUBLIC", "PRIVATE"):
            raise ValueError("ERROR: create_roomSettings() FAILED, room status must be either 'PUBLIC' or 'PRIVATE'")


        query = select(Room).where(Room.room_id == roomID)
        room_to_check = session.scalar(query)

        if room_to_check is None:
            raise ValueError("ERROR: create_roomSettings() FAILED, room does not exist")

        
        query = select(RoomSettings).where(RoomSettings.room_id == roomID)
        check_for_settings = session.scalar(query)

        if check_for_settings is not None:
            raise ValueError( "ERROR: create_roomSettings() FAILED, settings already exist")


        # Public rooms are hard capped at 15 users or less to prevent public rooms from overfilling and private rooms have a large hidden cap (can't be modified)
        if roomStatus == "PUBLIC":
            room_cap = 15
        else:
            room_cap = 100
       
        newRoomSettings = RoomSettings(room_id = roomID, max_member_limit = room_cap, is_open = 1, room_status = roomStatus)


        session.add(newRoomSettings)
        return newRoomSettings
    
    # Read -----------------------------------------------------------------------

    def get_maxMemberLimit(self, session: Session, roomID: str) -> int:
        query = select(RoomSettings.max_member_limit).where(RoomSettings.room_id == roomID)
        return session.scalar(query)

    def get_isOpen(self, session: Session, roomID: str) -> int:
        query = select(RoomSettings.is_open).where(RoomSettings.room_id == roomID)
        return session.scalar(query)
    
    # Update -----------------------------------------------------------------------

    def update_maxMemberLimit(self, session: Session, roomID: str, newMaxLimit: int) -> RoomSettings | None:

        if type(newMaxLimit) is not int:
            raise TypeError(f"ERROR: update_maxMemberLimit() FAILED, new max limit must be an 'int', got  '{type(newMaxLimit).__name__}'")
        if not 2 <= newMaxLimit <= 15:
            raise ValueError(f"ERROR: update_maxMemberLimit() FAILED, member limit must be between 2 and 15 (inclusive), got '{newMaxLimit}'")



        query = select(RoomSettings).where(RoomSettings.room_id == roomID)
        max_limit = session.scalar(query)



        if max_limit is None:
            return None        

        if max_limit.room_status == "PRIVATE":
            return None



        # Check if room size can be adjusted
        members = RoomMemberRepo()
        current_room_size = members.get_memberCount(session, roomID)

        if current_room_size > newMaxLimit:
            raise ValueError(f"ERROR: update_maxMemeberLimit() FAILED, new member limit is less than the current number of members in the room.\n Current Size = {current_room_size}\nNew max limit = {newMaxLimit}")




        max_limit.max_member_limit = newMaxLimit
        

        return max_limit
    

    def update_isOpen(self, session: Session, roomID: str) -> bool:
        query = select(RoomSettings).where(RoomSettings.room_id == roomID)
        open_room = session.scalar(query)

        if open_room is None:
            return None
        
    
        open_room.is_open = int(not open_room.is_open) # Toggle
        return open_room

