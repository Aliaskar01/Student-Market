from datetime import datetime, timezone
from typing import Annotated, Iterable, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app import schemas
from app.auth.dependencies import get_current_user, resolve_token_student
from app.database import get_db
from app.models import Conversation, Listing, Message, Student

router = APIRouter(tags=["Chats"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Student, Depends(get_current_user)]


class ChatConnectionManager:
    """In-memory WebSocket connection registry for real-time buyer-seller messaging."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = {}

    async def connect(self, student_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.setdefault(student_id, set()).add(websocket)

    def disconnect(self, student_id: int, websocket: WebSocket) -> None:
        sockets = self._connections.get(student_id)
        if not sockets:
            return
        sockets.discard(websocket)
        if not sockets:
            self._connections.pop(student_id, None)

    async def broadcast_to_users(
        self, user_ids: Iterable[int], payload: dict
    ) -> None:
        dead: list[tuple[int, WebSocket]] = []
        for uid in set(user_ids):
            for ws in list(self._connections.get(uid, ())):
                try:
                    await ws.send_json(payload)
                except Exception:
                    dead.append((uid, ws))
        for uid, ws in dead:
            self.disconnect(uid, ws)


chat_manager = ChatConnectionManager()


def _canonical_pair(user_a_id: int, user_b_id: int) -> tuple[int, int]:
    return (user_a_id, user_b_id) if user_a_id < user_b_id else (user_b_id, user_a_id)


def _serialize_listing_summary(
    listing: Optional[Listing],
) -> Optional[schemas.ChatListingSummary]:
    if not listing:
        return None
    first_photo = listing.photos[0].image_reference if listing.photos else None
    return schemas.ChatListingSummary(
        listing_id=listing.listing_id,
        title=listing.title,
        price=listing.price,
        image_url=first_photo,
        status=listing.status,
    )


def _serialize_message(msg: Message) -> schemas.ChatMessageResponse:
    return schemas.ChatMessageResponse(
        message_id=msg.message_id,
        conversation_id=msg.conversation_id,
        sender_id=msg.sender_id,
        listing_id=msg.listing_id,
        content=msg.content,
        is_read=msg.is_read,
        created_at=msg.created_at,
        listing=_serialize_listing_summary(msg.listing),
    )


def _get_conversation_for_participant(
    db: Session, conversation_id: int, student_id: int
) -> Conversation:
    conv = db.scalar(
        select(Conversation)
        .options(joinedload(Conversation.user1), joinedload(Conversation.user2))
        .where(Conversation.conversation_id == conversation_id)
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if student_id not in (conv.user1_id, conv.user2_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this conversation.",
        )
    return conv


@router.post("/api/chats/start", response_model=schemas.ChatStartResponse)
def start_or_get_chat(
    payload: schemas.ChatStartRequest,
    current_user: CurrentUser,
    db: DbSession,
):
    if payload.seller_id == current_user.student_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot start a chat with yourself.",
        )

    other_user = db.get(Student, payload.seller_id)
    if not other_user or not other_user.is_active:
        raise HTTPException(status_code=404, detail="Seller not found.")

    listing_summary: Optional[schemas.ChatListingSummary] = None
    if payload.listing_id is not None:
        listing = db.scalars(
            select(Listing)
            .options(selectinload(Listing.photos))
            .where(Listing.listing_id == payload.listing_id)
        ).unique().first()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")
        listing_summary = _serialize_listing_summary(listing)

    u1, u2 = _canonical_pair(current_user.student_id, other_user.student_id)
    conv = db.scalar(
        select(Conversation).where(
            Conversation.user1_id == u1,
            Conversation.user2_id == u2,
        )
    )
    if not conv:
        now = datetime.now(timezone.utc)
        conv = Conversation(user1_id=u1, user2_id=u2, created_at=now, updated_at=now)
        db.add(conv)
        try:
            db.commit()
            db.refresh(conv)
        except IntegrityError:
            db.rollback()
            conv = db.scalar(
                select(Conversation).where(
                    Conversation.user1_id == u1,
                    Conversation.user2_id == u2,
                )
            )

    return schemas.ChatStartResponse(
        conversation_id=conv.conversation_id,
        other_user=schemas.ChatParticipantInfo.model_validate(other_user),
        listing=listing_summary,
    )


@router.get("/api/chats/unread-count", response_model=schemas.ChatUnreadCountResponse)
def get_unread_chat_count(current_user: CurrentUser, db: DbSession):
    conv_ids_subquery = select(Conversation.conversation_id).where(
        or_(
            Conversation.user1_id == current_user.student_id,
            Conversation.user2_id == current_user.student_id,
        )
    )
    count = (
        db.scalar(
            select(func.count(Message.message_id)).where(
                Message.conversation_id.in_(conv_ids_subquery),
                Message.sender_id != current_user.student_id,
                Message.is_read.is_(False),
            )
        )
        or 0
    )
    return schemas.ChatUnreadCountResponse(unread_count=int(count))


@router.get("/api/chats", response_model=list[schemas.ChatConversationSummary])
def list_conversations(current_user: CurrentUser, db: DbSession):
    conversations = (
        db.scalars(
            select(Conversation)
            .options(joinedload(Conversation.user1), joinedload(Conversation.user2))
            .where(
                or_(
                    Conversation.user1_id == current_user.student_id,
                    Conversation.user2_id == current_user.student_id,
                )
            )
            .order_by(Conversation.updated_at.desc(), Conversation.conversation_id.desc())
        )
        .unique()
        .all()
    )

    if not conversations:
        return []

    conv_ids = [c.conversation_id for c in conversations]

    # Batch-fetch unread counts per conversation
    unread_rows = db.execute(
        select(Message.conversation_id, func.count(Message.message_id))
        .where(
            Message.conversation_id.in_(conv_ids),
            Message.sender_id != current_user.student_id,
            Message.is_read.is_(False),
        )
        .group_by(Message.conversation_id)
    ).all()
    unread_by_conv = {row[0]: int(row[1]) for row in unread_rows}

    # Fetch all messages for these conversations ordered latest-first to compute last message & latest product card
    all_messages = (
        db.scalars(
            select(Message)
            .options(selectinload(Message.listing).selectinload(Listing.photos))
            .where(Message.conversation_id.in_(conv_ids))
            .order_by(Message.created_at.desc(), Message.message_id.desc())
        )
        .unique()
        .all()
    )

    last_msg_by_conv: dict[int, Message] = {}
    latest_listing_by_conv: dict[int, Listing] = {}
    for msg in all_messages:
        if msg.conversation_id not in last_msg_by_conv:
            last_msg_by_conv[msg.conversation_id] = msg
        if msg.conversation_id not in latest_listing_by_conv and msg.listing is not None:
            latest_listing_by_conv[msg.conversation_id] = msg.listing

    summaries: list[schemas.ChatConversationSummary] = []
    for conv in conversations:
        other = (
            conv.user2 if conv.user1_id == current_user.student_id else conv.user1
        )
        last_msg = last_msg_by_conv.get(conv.conversation_id)
        latest_listing = latest_listing_by_conv.get(conv.conversation_id)

        summaries.append(
            schemas.ChatConversationSummary(
                conversation_id=conv.conversation_id,
                other_user=schemas.ChatParticipantInfo.model_validate(other),
                last_message_content=last_msg.content if last_msg else None,
                last_message_sender_id=last_msg.sender_id if last_msg else None,
                last_message_at=last_msg.created_at if last_msg else None,
                unread_count=unread_by_conv.get(conv.conversation_id, 0),
                latest_listing=_serialize_listing_summary(latest_listing),
                updated_at=conv.updated_at,
            )
        )
    return summaries


@router.get(
    "/api/chats/{conversation_id}/messages",
    response_model=list[schemas.ChatMessageResponse],
)
async def get_conversation_messages(
    conversation_id: int,
    current_user: CurrentUser,
    db: DbSession,
):
    conv = _get_conversation_for_participant(db, conversation_id, current_user.student_id)

    unread_incoming = db.scalars(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.sender_id != current_user.student_id,
            Message.is_read.is_(False),
        )
    ).all()

    marked_any = False
    if unread_incoming:
        for msg in unread_incoming:
            msg.is_read = True
        db.commit()
        marked_any = True

    messages = (
        db.scalars(
            select(Message)
            .options(selectinload(Message.listing).selectinload(Listing.photos))
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.message_id.asc())
        )
        .unique()
        .all()
    )

    if marked_any:
        other_id = (
            conv.user2_id if conv.user1_id == current_user.student_id else conv.user1_id
        )
        await chat_manager.broadcast_to_users(
            [other_id],
            {
                "type": "messages_read",
                "conversation_id": conversation_id,
                "reader_id": current_user.student_id,
            },
        )

    return [_serialize_message(m) for m in messages]


@router.post(
    "/api/chats/{conversation_id}/messages",
    response_model=schemas.ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_chat_message(
    conversation_id: int,
    payload: schemas.ChatMessageCreate,
    current_user: CurrentUser,
    db: DbSession,
):
    conv = _get_conversation_for_participant(db, conversation_id, current_user.student_id)
    cleaned_content = payload.content.strip()
    if not cleaned_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message cannot be empty.",
        )

    listing_id: Optional[int] = None
    if payload.listing_id is not None:
        listing = db.get(Listing, payload.listing_id)
        if not listing:
            raise HTTPException(status_code=404, detail="Referenced listing not found.")
        listing_id = listing.listing_id

    now = datetime.now(timezone.utc)
    msg = Message(
        conversation_id=conversation_id,
        sender_id=current_user.student_id,
        listing_id=listing_id,
        content=cleaned_content,
        is_read=False,
        created_at=now,
    )
    conv.updated_at = now
    db.add(msg)
    db.commit()

    saved = db.scalars(
        select(Message)
        .options(selectinload(Message.listing).selectinload(Listing.photos))
        .where(Message.message_id == msg.message_id)
    ).unique().first()

    serialized = _serialize_message(saved)

    await chat_manager.broadcast_to_users(
        [conv.user1_id, conv.user2_id],
        {
            "type": "new_message",
            "conversation_id": conversation_id,
            "message": serialized.model_dump(mode="json"),
        },
    )

    return serialized


@router.websocket("/api/ws/chats")
async def chats_websocket(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    db_factory = websocket.app.dependency_overrides.get(get_db, get_db)
    db_gen = db_factory()
    db = next(db_gen)
    try:
        student = resolve_token_student(token, db)
        student_id = student.student_id
    except HTTPException:
        await websocket.close(code=4401, reason="Unauthorized")
        return
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass

    await chat_manager.connect(student_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        chat_manager.disconnect(student_id, websocket)
    except Exception:
        chat_manager.disconnect(student_id, websocket)
