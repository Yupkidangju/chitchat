# src/chitchat/db/repositories.py
# [v1.0.0] Repository 패턴 구현 및 RepositoryRegistry
#
# 각 테이블에 대한 CRUD를 Repository 클래스로 캡슐화한다.
# RepositoryRegistry는 모든 Repository 인스턴스를 관리하는 단일 진입점이다.
# Service 계층은 RepositoryRegistry를 통해 데이터에 접근한다.

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TypeVar, TYPE_CHECKING

if TYPE_CHECKING:
    from chitchat.domain.scene import SceneState, TurnResult
    from chitchat.domain.dynamic_state import DynamicCharacterState

from sqlalchemy import LargeBinary, and_, cast, delete, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatMessageRow,
    ChatProfileRow,
    ChatSessionRow,
    DynamicStateRow,
    MemoryRow,
    LoreEntryRow,
    LorebookRow,
    ModelCacheRow,
    ModelProfileRow,
    PersonaCardRow,
    ProviderProfileRow,
    UserPersonaRow,
    WorldbookRow,
    WorldEntryRow,
    SceneStateRow,
    TurnResultRow,
)
from chitchat.domain.ids import new_id

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=Base)


@dataclass(frozen=True)
class ChatMessagePreview:
    id: str
    session_id: str
    role: str
    content: str
    original_content_bytes: int
    content_truncated: bool
    created_at: str


class BaseRepository:
    """모든 Repository의 기반 클래스.

    세션 팩토리를 주입받아 CRUD 작업을 수행한다.
    각 메서드는 자체 세션을 열고 닫는다 (단위 작업 패턴).
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def _get_session(self) -> Session:
        """새 세션을 생성한다."""
        return self._session_factory()


class ProviderProfileRepository(BaseRepository):
    """Provider 프로필 Repository."""

    def get_all(self) -> list[ProviderProfileRow]:
        """모든 Provider 프로필을 반환한다."""
        with self._get_session() as session:
            stmt = select(ProviderProfileRow).order_by(ProviderProfileRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> ProviderProfileRow | None:
        """ID로 Provider 프로필을 조회한다."""
        with self._get_session() as session:
            return session.get(ProviderProfileRow, id_)

    def upsert(self, row: ProviderProfileRow) -> ProviderProfileRow:
        """Provider 프로필을 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        """ID로 Provider 프로필을 삭제한다. 삭제 성공 시 True."""
        with self._get_session() as session:
            row = session.get(ProviderProfileRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

class ModelCacheRepository(BaseRepository):
    """모델 캐시 Repository."""

    def get_by_provider(self, provider_profile_id: str) -> list[ModelCacheRow]:
        """특정 Provider의 모든 모델 캐시를 반환한다."""
        with self._get_session() as session:
            stmt = (
                select(ModelCacheRow)
                .where(ModelCacheRow.provider_profile_id == provider_profile_id)
                .order_by(ModelCacheRow.display_name)
            )
            return list(session.execute(stmt).scalars().all())

    def get_by_provider_model(
        self, provider_profile_id: str, model_id: str,
    ) -> ModelCacheRow | None:
        with self._get_session() as session:
            stmt = select(ModelCacheRow).where(
                ModelCacheRow.provider_profile_id == provider_profile_id,
                ModelCacheRow.model_id == model_id,
            )
            return session.execute(stmt).scalars().first()

    def upsert(self, row: ModelCacheRow) -> ModelCacheRow:
        """모델 캐시를 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_provider(self, provider_profile_id: str) -> int:
        """특정 Provider의 모든 모델 캐시를 삭제한다. 삭제된 행 수를 반환한다."""
        with self._get_session() as session:
            rows = (
                session.execute(
                    select(ModelCacheRow)
                    .where(ModelCacheRow.provider_profile_id == provider_profile_id)
                )
                .scalars()
                .all()
            )
            count = len(rows)
            for row in rows:
                session.delete(row)
            session.commit()
            return count

    def replace_for_provider(
        self, provider_profile_id: str, rows: list[ModelCacheRow],
    ) -> list[ModelCacheRow]:
        """Provider cache 전체를 한 transaction으로 교체한다."""
        if any(row.provider_profile_id != provider_profile_id for row in rows):
            raise ValueError("ModelCache provider identity가 일치하지 않습니다.")
        with self._get_session() as session:
            session.execute(delete(ModelCacheRow).where(
                ModelCacheRow.provider_profile_id == provider_profile_id,
            ))
            session.add_all(rows)
            session.commit()
            for row in rows:
                session.refresh(row)
            return rows


class ModelProfileRepository(BaseRepository):
    """모델 프로필 Repository."""

    def get_all(self) -> list[ModelProfileRow]:
        with self._get_session() as session:
            stmt = select(ModelProfileRow).order_by(ModelProfileRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> ModelProfileRow | None:
        with self._get_session() as session:
            return session.get(ModelProfileRow, id_)

    def upsert(self, row: ModelProfileRow) -> ModelProfileRow:
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(ModelProfileRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class UserPersonaRepository(BaseRepository):
    """사용자 페르소나 Repository."""

    def get_all(self) -> list[UserPersonaRow]:
        with self._get_session() as session:
            stmt = select(UserPersonaRow).order_by(UserPersonaRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> UserPersonaRow | None:
        with self._get_session() as session:
            return session.get(UserPersonaRow, id_)

    def upsert(self, row: UserPersonaRow) -> UserPersonaRow:
        with self._get_session() as session:
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(UserPersonaRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class AIPersonaRepository(BaseRepository):
    """AI 페르소나 Repository."""

    def get_all(self) -> list[AIPersonaRow]:
        with self._get_session() as session:
            stmt = select(AIPersonaRow).order_by(AIPersonaRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> AIPersonaRow | None:
        with self._get_session() as session:
            return session.get(AIPersonaRow, id_)

    def upsert(self, row: AIPersonaRow) -> AIPersonaRow:
        with self._get_session() as session:
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(AIPersonaRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class LorebookRepository(BaseRepository):
    """로어북 Repository."""

    def get_all(self) -> list[LorebookRow]:
        with self._get_session() as session:
            stmt = select(LorebookRow).order_by(LorebookRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> LorebookRow | None:
        with self._get_session() as session:
            return session.get(LorebookRow, id_)

    def upsert(self, row: LorebookRow) -> LorebookRow:
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(LorebookRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class LoreEntryRepository(BaseRepository):
    """로어 엔트리 Repository."""

    def get_by_lorebook(self, lorebook_id: str) -> list[LoreEntryRow]:
        with self._get_session() as session:
            stmt = (
                select(LoreEntryRow)
                .where(LoreEntryRow.lorebook_id == lorebook_id)
                .order_by(LoreEntryRow.priority.desc(), LoreEntryRow.title)
            )
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> LoreEntryRow | None:
        """ID로 로어 엔트리를 조회한다."""
        with self._get_session() as session:
            return session.get(LoreEntryRow, id_)

    def upsert(self, row: LoreEntryRow) -> LoreEntryRow:
        with self._get_session() as session:
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(LoreEntryRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class WorldbookRepository(BaseRepository):
    """월드북 Repository."""

    def get_all(self) -> list[WorldbookRow]:
        with self._get_session() as session:
            stmt = select(WorldbookRow).order_by(WorldbookRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> WorldbookRow | None:
        with self._get_session() as session:
            return session.get(WorldbookRow, id_)

    def upsert(self, row: WorldbookRow) -> WorldbookRow:
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(WorldbookRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class WorldEntryRepository(BaseRepository):
    """월드 엔트리 Repository."""

    def get_by_worldbook(self, worldbook_id: str) -> list[WorldEntryRow]:
        with self._get_session() as session:
            stmt = (
                select(WorldEntryRow)
                .where(WorldEntryRow.worldbook_id == worldbook_id)
                .order_by(WorldEntryRow.priority.desc(), WorldEntryRow.title)
            )
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> WorldEntryRow | None:
        """ID로 월드 엔트리를 조회한다."""
        with self._get_session() as session:
            return session.get(WorldEntryRow, id_)

    def upsert(self, row: WorldEntryRow) -> WorldEntryRow:
        with self._get_session() as session:
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(WorldEntryRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class ChatProfileRepository(BaseRepository):
    """채팅 프로필 Repository."""

    def get_all(self) -> list[ChatProfileRow]:
        with self._get_session() as session:
            stmt = select(ChatProfileRow).order_by(ChatProfileRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> ChatProfileRow | None:
        with self._get_session() as session:
            return session.get(ChatProfileRow, id_)

    def upsert(self, row: ChatProfileRow) -> ChatProfileRow:
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        with self._get_session() as session:
            row = session.get(ChatProfileRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class ChatSessionRepository(BaseRepository):
    """채팅 세션 Repository."""

    def get_all(self) -> list[ChatSessionRow]:
        with self._get_session() as session:
            stmt = select(ChatSessionRow).order_by(ChatSessionRow.created_at.desc())
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> ChatSessionRow | None:
        with self._get_session() as session:
            return session.get(ChatSessionRow, id_)

    def upsert(self, row: ChatSessionRow) -> ChatSessionRow:
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def create_with_scene(
        self,
        row: ChatSessionRow,
        state: SceneState,
        dynamic_states: list[DynamicCharacterState] | None = None,
    ) -> ChatSessionRow:
        """ChatSession, SceneState와 selected character state를 원자적으로 생성한다."""
        from chitchat.services.state_codec import encode_scene_state
        from chitchat.services.dynamic_state_engine import DynamicStateEngine

        with self._get_session() as session:
            session.add(row)
            session.add(SceneStateRow(
                id=new_id("scene_"),
                session_id=row.id,
                state_blob=encode_scene_state(state),
                revision=1,
                updated_turn=0,
                updated_at=state.updated_at_iso,
            ))
            engine = DynamicStateEngine()
            for dynamic_state in dynamic_states or []:
                if dynamic_state.session_id != row.id:
                    raise ValueError("초기 DynamicState session identity가 일치하지 않습니다.")
                session.add(DynamicStateRow(
                    id=new_id("state_"),
                    character_id=dynamic_state.character_id,
                    session_id=dynamic_state.session_id,
                    state_blob=engine.compress_state(dynamic_state),
                    version=dynamic_state.version,
                    turn_count=dynamic_state.turn_count,
                    updated_at=dynamic_state.updated_at_iso,
                ))
            session.commit()
            session.refresh(row)
            return row

    def delete_by_id(self, id_: str) -> bool:
        """[v0.1.2] ID로 채팅 세션을 삭제한다."""
        with self._get_session() as session:
            row = session.get(ChatSessionRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def delete_graph(self, session_id: str) -> bool:
        """세션의 상태·결과·메시지를 FK-safe 단일 transaction으로 삭제한다."""
        with self._get_session() as session:
            if session.get(ChatSessionRow, session_id) is None:
                return False
            dynamic_ids = select(DynamicStateRow.id).where(
                DynamicStateRow.session_id == session_id,
            )
            session.execute(delete(TurnResultRow).where(TurnResultRow.session_id == session_id))
            session.execute(delete(MemoryRow).where(MemoryRow.dynamic_state_id.in_(dynamic_ids)))
            session.execute(delete(DynamicStateRow).where(DynamicStateRow.session_id == session_id))
            session.execute(delete(SceneStateRow).where(SceneStateRow.session_id == session_id))
            session.execute(delete(ChatMessageRow).where(ChatMessageRow.session_id == session_id))
            session.execute(delete(ChatSessionRow).where(ChatSessionRow.id == session_id))
            session.commit()
            return True


class ChatMessageRepository(BaseRepository):
    """채팅 메시지 Repository."""

    def get_by_session(self, session_id: str) -> list[ChatMessageRow]:
        """세션의 모든 메시지를 생성 순서로 반환한다."""
        with self._get_session() as session:
            stmt = (
                select(ChatMessageRow)
                .where(ChatMessageRow.session_id == session_id)
                .order_by(ChatMessageRow.created_at)
            )
            return list(session.execute(stmt).scalars().all())

    def get_recent_by_session(self, session_id: str, limit: int = 64) -> list[ChatMessageRow]:
        """최근 메시지만 bounded query한 뒤 오래된 순서로 반환한다."""
        bounded_limit = max(1, min(limit, 64))
        with self._get_session() as session:
            stmt = (
                select(ChatMessageRow)
                .where(ChatMessageRow.session_id == session_id)
                .order_by(ChatMessageRow.created_at.desc(), ChatMessageRow.id.desc())
                .limit(bounded_limit)
            )
            return list(reversed(session.execute(stmt).scalars().all()))

    def get_page_by_session(
        self, session_id: str, *, limit: int = 50, before_id: str | None = None,
    ) -> tuple[list[ChatMessageRow], bool]:
        """cursor 이전의 message page를 최신순 query 후 시간순으로 반환한다."""
        bounded_limit = max(1, min(limit, 100))
        with self._get_session() as session:
            stmt = select(ChatMessageRow).where(ChatMessageRow.session_id == session_id)
            if before_id:
                cursor = session.get(ChatMessageRow, before_id)
                if cursor is None or cursor.session_id != session_id:
                    raise ValueError("유효하지 않은 message cursor입니다.")
                stmt = stmt.where(or_(
                    ChatMessageRow.created_at < cursor.created_at,
                    and_(
                        ChatMessageRow.created_at == cursor.created_at,
                        ChatMessageRow.id < cursor.id,
                    ),
                ))
            stmt = stmt.order_by(
                ChatMessageRow.created_at.desc(), ChatMessageRow.id.desc(),
            ).limit(bounded_limit + 1)
            rows = list(session.execute(stmt).scalars().all())
            has_more = len(rows) > bounded_limit
            return list(reversed(rows[:bounded_limit])), has_more

    def get_preview_page_by_session(
        self,
        session_id: str,
        *,
        limit: int = 50,
        before_id: str | None = None,
        preview_bytes: int = 256 * 1024,
    ) -> tuple[list[ChatMessagePreview], bool]:
        """원문 전체를 materialize하지 않는 bounded message preview page."""
        bounded_limit = max(1, min(limit, 100))
        bounded_preview = max(1, min(preview_bytes, 256 * 1024))
        with self._get_session() as session:
            stmt = select(
                ChatMessageRow.id,
                ChatMessageRow.session_id,
                ChatMessageRow.role,
                func.substr(
                    cast(ChatMessageRow.content, LargeBinary), 1, bounded_preview,
                ).label("content_prefix"),
                func.length(cast(ChatMessageRow.content, LargeBinary)).label("content_bytes"),
                ChatMessageRow.created_at,
            ).where(ChatMessageRow.session_id == session_id)
            if before_id:
                cursor = session.execute(select(
                    ChatMessageRow.session_id,
                    ChatMessageRow.created_at,
                    ChatMessageRow.id,
                ).where(ChatMessageRow.id == before_id)).first()
                if cursor is None or cursor.session_id != session_id:
                    raise ValueError("유효하지 않은 message cursor입니다.")
                stmt = stmt.where(or_(
                    ChatMessageRow.created_at < cursor.created_at,
                    and_(
                        ChatMessageRow.created_at == cursor.created_at,
                        ChatMessageRow.id < cursor.id,
                    ),
                ))
            rows = session.execute(stmt.order_by(
                ChatMessageRow.created_at.desc(), ChatMessageRow.id.desc(),
            ).limit(bounded_limit + 1)).all()
            has_more = len(rows) > bounded_limit
            previews: list[ChatMessagePreview] = []
            for row in rows[:bounded_limit]:
                prefix = row.content_prefix
                if isinstance(prefix, bytes):
                    content = prefix.decode("utf-8", errors="ignore")
                    prefix_size = len(prefix)
                else:
                    content = str(prefix)
                    prefix_size = len(content.encode("utf-8"))
                original_size = int(row.content_bytes)
                previews.append(ChatMessagePreview(
                    id=row.id,
                    session_id=row.session_id,
                    role=row.role,
                    content=content,
                    original_content_bytes=original_size,
                    content_truncated=original_size > prefix_size,
                    created_at=row.created_at,
                ))
            return list(reversed(previews)), has_more

    def count_by_session_role(self, session_id: str, role: str) -> int:
        with self._get_session() as session:
            stmt = select(func.count()).select_from(ChatMessageRow).where(
                ChatMessageRow.session_id == session_id,
                ChatMessageRow.role == role,
            )
            return int(session.execute(stmt).scalar_one())

    def insert(self, row: ChatMessageRow) -> ChatMessageRow:
        """메시지를 삽입한다. 메시지는 수정 불가이므로 insert만 제공한다."""
        with self._get_session() as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def delete_by_session(self, session_id: str) -> int:
        """[v0.1.2] 특정 세션의 모든 메시지를 삭제한다. 삭제된 행 수를 반환한다."""
        with self._get_session() as session:
            rows = (
                session.execute(
                    select(ChatMessageRow)
                    .where(ChatMessageRow.session_id == session_id)
                )
                .scalars()
                .all()
            )
            count = len(rows)
            for row in rows:
                session.delete(row)
            session.commit()
            return count

    def get_by_id(self, id_: str) -> ChatMessageRow | None:
        """ID로 메시지를 조회한다."""
        with self._get_session() as session:
            return session.get(ChatMessageRow, id_)


# [v1.0.0] VibeSmith 페르소나 카드 Repository
class PersonaCardRepository(BaseRepository):
    """PersonaCard CRUD Repository.

    9섹션 VibeSmith 페르소나 카드를 관리한다.
    persona_json에 전체 PersonaCard JSON이 저장된다.
    """

    def get_all(self) -> list[PersonaCardRow]:
        """모든 페르소나 카드를 반환한다."""
        with self._get_session() as session:
            stmt = select(PersonaCardRow).order_by(PersonaCardRow.name)
            return list(session.execute(stmt).scalars().all())

    def get_by_id(self, id_: str) -> PersonaCardRow | None:
        """ID로 페르소나 카드를 조회한다."""
        with self._get_session() as session:
            return session.get(PersonaCardRow, id_)

    def upsert(self, row: PersonaCardRow) -> PersonaCardRow:
        """페르소나 카드를 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        """ID로 페르소나 카드를 삭제한다."""
        with self._get_session() as session:
            row = session.get(PersonaCardRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class RepositoryRegistry:
    """모든 Repository 인스턴스를 관리하는 단일 진입점.

    Service 계층은 이 레지스트리를 통해 데이터에 접근한다.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.providers = ProviderProfileRepository(session_factory)
        self.model_cache = ModelCacheRepository(session_factory)
        self.model_profiles = ModelProfileRepository(session_factory)
        self.user_personas = UserPersonaRepository(session_factory)
        self.ai_personas = AIPersonaRepository(session_factory)
        self.lorebooks = LorebookRepository(session_factory)
        self.lore_entries = LoreEntryRepository(session_factory)
        self.worldbooks = WorldbookRepository(session_factory)
        self.world_entries = WorldEntryRepository(session_factory)
        self.chat_profiles = ChatProfileRepository(session_factory)
        self.chat_sessions = ChatSessionRepository(session_factory)
        self.chat_messages = ChatMessageRepository(session_factory)
        # [v1.0.0] VibeSmith 페르소나 카드
        self.persona_cards = PersonaCardRepository(session_factory)
        # [v1.0.0] 동적 상태 (ZSTD 압축 blob)
        self.dynamic_states = DynamicStateRepository(session_factory)
        # [v1.2.0] 장면 상태 및 턴 결과
        self.scene_states = SceneStateRepository(session_factory)
        self.turn_results = TurnResultRepository(session_factory)

    @staticmethod
    def _validate_turn_attribution(session: Session, turn_result: TurnResult) -> None:
        user_message = session.get(ChatMessageRow, turn_result.user_message_id)
        assistant_message = session.get(ChatMessageRow, turn_result.assistant_message_id)
        if (
            user_message is None
            or assistant_message is None
            or user_message.session_id != turn_result.session_id
            or assistant_message.session_id != turn_result.session_id
            or user_message.role != "user"
            or assistant_message.role != "assistant"
        ):
            raise ValueError("TurnResult message/session attribution이 일치하지 않습니다.")

    def apply_post_turn_result(
        self,
        *,
        turn_result: TurnResult,
        next_scene_state: SceneState | None,
        dynamic_state_updates: list[DynamicCharacterState],
    ) -> None:
        """한 턴의 후처리 분석 결과를 하나의 DB 트랜잭션 내에서 원자적으로 적용한다.

        이 중 하나의 작업이라도 실패하면 전체 작업은 롤백된다. (TR-SC08 준수)
        """
        import sqlalchemy as sa
        from datetime import datetime, timezone
        from chitchat.db.models import TurnResultRow, SceneStateRow, DynamicStateRow, MemoryRow
        from chitchat.services.dynamic_state_engine import DynamicStateEngine
        from chitchat.services.state_codec import encode_scene_state

        session_factory = self.chat_sessions._session_factory

        with session_factory() as session:
            try:
                self._validate_turn_attribution(session, turn_result)
                # 1. TurnResult 저장
                # 동일한 assistant_message_id에 대해 이미 결과가 있으면 충돌 거부
                existing_tr = session.execute(
                    select(TurnResultRow).where(TurnResultRow.assistant_message_id == turn_result.assistant_message_id)
                ).scalars().first()
                if existing_tr is not None:
                    raise ValueError(f"TurnResult 충돌: 이미 '{turn_result.assistant_message_id}' 에 대한 결과가 있습니다.")
                existing_user_result = session.execute(select(TurnResultRow).where(
                    TurnResultRow.session_id == turn_result.session_id,
                    TurnResultRow.user_message_id == turn_result.user_message_id,
                )).scalars().first()
                if existing_user_result is not None:
                    raise ValueError("같은 user message에 대한 TurnResult가 이미 존재합니다.")

                # DB에서 기존 scene_state 조회
                stmt_scene = select(SceneStateRow).where(SceneStateRow.session_id == turn_result.session_id)
                scene_row = session.execute(stmt_scene).scalars().first()

                source_rev = 1
                if scene_row is not None:
                    source_rev = scene_row.revision

                # TurnResultRow 생성 및 삽입
                tr_row = TurnResultRow(
                    id=new_id("turn_"),
                    session_id=turn_result.session_id,
                    user_message_id=turn_result.user_message_id,
                    assistant_message_id=turn_result.assistant_message_id,
                    result_json=turn_result.model_dump_json(),
                    analysis_status=turn_result.analysis_status,
                    source_scene_revision=source_rev,
                    applied_scene_revision=next_scene_state.revision if (next_scene_state is not None and turn_result.analysis_status == "applied") else None,
                    created_at=datetime.now(timezone.utc).isoformat()
                )

                # 2. SceneState 업데이트 (next_scene_state가 주어지면)
                if next_scene_state is not None:
                    if next_scene_state.session_id != turn_result.session_id:
                        raise ValueError("next SceneState session identity가 일치하지 않습니다.")
                    if scene_row is None:
                        raise ValueError(f"세션 '{turn_result.session_id}' 에 해당하는 SceneState가 존재하지 않습니다.")

                    if scene_row.revision != next_scene_state.revision - 1:
                        raise ValueError(f"SceneState revision 충돌: current={scene_row.revision}, expected={next_scene_state.revision - 1}")

                    scene_update = session.execute(update(SceneStateRow).where(
                        SceneStateRow.session_id == turn_result.session_id,
                        SceneStateRow.revision == next_scene_state.revision - 1,
                    ).values(
                        state_blob=encode_scene_state(next_scene_state),
                        revision=next_scene_state.revision,
                        updated_turn=next_scene_state.updated_turn,
                        updated_at=datetime.now(timezone.utc).isoformat(),
                    ))
                    if getattr(scene_update, "rowcount", 0) != 1:
                        raise ValueError("SceneState revision CAS 충돌")

                session.add(tr_row)

                # 3. DynamicState 업데이트 (dynamic_state_updates 리스트가 주어지면)
                for ds_update in dynamic_state_updates:
                    if ds_update.session_id != turn_result.session_id:
                        raise ValueError("DynamicState update session identity가 일치하지 않습니다.")
                    DynamicStateEngine().bound_live_state(ds_update)
                    stmt_ds = select(DynamicStateRow).where(
                        DynamicStateRow.character_id == ds_update.character_id,
                        DynamicStateRow.session_id == ds_update.session_id
                    )
                    ds_row = session.execute(stmt_ds).scalars().first()

                    now_str = datetime.now(timezone.utc).isoformat()
                    if ds_row is None:
                        ds_row = DynamicStateRow(
                            id=new_id("state_"),
                            character_id=ds_update.character_id,
                            session_id=ds_update.session_id,
                            version=ds_update.version,
                            turn_count=ds_update.turn_count,
                            updated_at=now_str,
                            state_blob=DynamicStateEngine().compress_state(ds_update),
                        )
                        session.add(ds_row)
                        session.flush()
                    else:
                        expected_version = ds_update.version - 1
                        ds_result = session.execute(update(DynamicStateRow).where(
                            DynamicStateRow.id == ds_row.id,
                            DynamicStateRow.version == expected_version,
                        ).values(
                            version=ds_update.version,
                            turn_count=ds_update.turn_count,
                            updated_at=now_str,
                            state_blob=DynamicStateEngine().compress_state(ds_update),
                        ))
                        if getattr(ds_result, "rowcount", 0) != 1:
                            raise ValueError("DynamicState version CAS 충돌")

                    # MemoryRow 동기화
                    session.execute(
                        sa.delete(MemoryRow).where(MemoryRow.dynamic_state_id == ds_row.id)
                    )

                    for mem in ds_update.memories:
                        mem_row = MemoryRow(
                            id=new_id("mem_"),
                            dynamic_state_id=ds_row.id,
                            trigger_type=mem.trigger_type,
                            content=mem.content,
                            emotional_impact=mem.emotional_impact,
                            turn_number=mem.turn_number,
                            created_at=mem.created_at_iso
                        )
                        session.add(mem_row)

                session.commit()
            except Exception as e:
                session.rollback()
                logger.error(f"apply_post_turn_result 저장 실패, 전체 롤백 수행: {e}", exc_info=True)
                raise e

    def record_failed_turn_result(self, turn_result: TurnResult) -> None:
        """state transaction 실패 뒤 durable failed 결과를 보상 transaction으로 기록한다."""
        if turn_result.analysis_status != "failed":
            raise ValueError("failed TurnResult만 보상 기록할 수 있습니다.")
        session_factory = self.chat_sessions._session_factory
        with session_factory() as session:
            self._validate_turn_attribution(session, turn_result)
            exists = session.execute(select(TurnResultRow).where(
                TurnResultRow.assistant_message_id == turn_result.assistant_message_id,
            )).scalars().first()
            if exists is not None:
                return
            scene = session.execute(select(SceneStateRow).where(
                SceneStateRow.session_id == turn_result.session_id,
            )).scalars().first()
            session.add(TurnResultRow(
                id=new_id("turn_"),
                session_id=turn_result.session_id,
                user_message_id=turn_result.user_message_id,
                assistant_message_id=turn_result.assistant_message_id,
                result_json=turn_result.model_dump_json(),
                analysis_status="failed",
                source_scene_revision=scene.revision if scene else 1,
                applied_scene_revision=None,
                created_at=datetime.now(timezone.utc).isoformat(),
            ))
            session.commit()



class DynamicStateRepository:
    """DynamicStateRow CRUD — ZSTD 압축 blob 기반 동적 상태 영속화.

    character_id + session_id 조합으로 고유한 상태를 관리한다.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def _get_session(self) -> Session:
        return self._sf()

    def get_by_session(self, session_id: str) -> DynamicStateRow | None:
        """세션 ID로 동적 상태를 조회한다."""
        with self._get_session() as session:
            stmt = select(DynamicStateRow).where(
                DynamicStateRow.session_id == session_id,
            )
            return session.execute(stmt).scalars().first()

    def get_all_by_session(self, session_id: str) -> list[DynamicStateRow]:
        """세션의 모든 character state를 deterministic character 순서로 반환한다."""
        with self._get_session() as session:
            stmt = (
                select(DynamicStateRow)
                .where(DynamicStateRow.session_id == session_id)
                .order_by(DynamicStateRow.character_id)
            )
            return list(session.execute(stmt).scalars().all())

    def get_by_character_session(
        self, character_id: str, session_id: str,
    ) -> DynamicStateRow | None:
        """캐릭터 + 세션 조합으로 동적 상태를 조회한다."""
        with self._get_session() as session:
            stmt = select(DynamicStateRow).where(
                DynamicStateRow.character_id == character_id,
                DynamicStateRow.session_id == session_id,
            )
            return session.execute(stmt).scalars().first()

    def upsert(self, row: DynamicStateRow) -> DynamicStateRow:
        """동적 상태를 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            existing = session.execute(select(DynamicStateRow).where(
                DynamicStateRow.character_id == row.character_id,
                DynamicStateRow.session_id == row.session_id,
                DynamicStateRow.id != row.id,
            )).scalars().first()
            if existing is not None:
                raise ValueError("해당 session/character DynamicState가 이미 존재합니다.")
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged

    def delete_by_id(self, id_: str) -> bool:
        """ID로 동적 상태를 삭제한다."""
        with self._get_session() as session:
            row = session.get(DynamicStateRow, id_)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True


class SceneStateRepository(BaseRepository):
    """장면 상태 Repository. [v1.2.0]"""

    def get_by_session_id(self, session_id: str) -> SceneStateRow | None:
        """세션 ID로 장면 상태를 조회한다."""
        with self._get_session() as session:
            stmt = select(SceneStateRow).where(SceneStateRow.session_id == session_id)
            return session.execute(stmt).scalars().first()

    def upsert(self, row: SceneStateRow) -> SceneStateRow:
        """장면 상태를 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            row.updated_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged


class TurnResultRepository(BaseRepository):
    """턴 후처리 결과 Repository. [v1.2.0]"""

    def get_by_assistant_message_id(self, assistant_message_id: str) -> TurnResultRow | None:
        """어시스턴트 메시지 ID로 턴 결과를 조회한다."""
        with self._get_session() as session:
            stmt = select(TurnResultRow).where(TurnResultRow.assistant_message_id == assistant_message_id)
            return session.execute(stmt).scalars().first()

    def get_by_session_id(self, session_id: str) -> list[TurnResultRow]:
        """세션 ID로 모든 턴 결과를 조회한다."""
        with self._get_session() as session:
            stmt = select(TurnResultRow).where(TurnResultRow.session_id == session_id).order_by(TurnResultRow.created_at)
            return list(session.execute(stmt).scalars().all())

    def upsert(self, row: TurnResultRow) -> TurnResultRow:
        """턴 결과를 삽입하거나 업데이트한다."""
        with self._get_session() as session:
            row.created_at = datetime.now(timezone.utc).isoformat()
            merged = session.merge(row)
            session.commit()
            session.refresh(merged)
            return merged
