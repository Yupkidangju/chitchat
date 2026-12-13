# src/chitchat/services/profile_service.py
# [v1.0.0] 프로필 CRUD 서비스 (UserPersona, AIPersona, Lorebook, Worldbook, ChatProfile)
#
# UI/ViewModel은 이 서비스만 호출하고, 직접 Repository를 사용하지 않는다.
# 각 엔티티의 CRUD와 Pydantic 검증을 오케스트레이션한다.

from __future__ import annotations

import json
import hashlib
import logging
from datetime import datetime, timezone

from chitchat.db.models import (
    AIPersonaRow,
    ChatProfileRow,
    LoreEntryRow,
    LorebookRow,
    ModelProfileRow,
    UserPersonaRow,
    WorldbookRow,
    WorldEntryRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.ids import new_id
from chitchat.domain.profiles import (
    LORE_KEY_MAX_LEN,
    LORE_KEYS_MAX_COUNT,
    LORE_KEYS_MIN_COUNT,
    normalize_lore_activation_keys,
    validate_lore_content,
)
from chitchat.domain.prompt_order import normalize_prompt_order
from chitchat.domain.provider_contracts import ModelGenerationSettings

logger = logging.getLogger(__name__)


class ProfileService:
    """프로필 CRUD 서비스.

    UserPersona, AIPersona, Lorebook, Worldbook, ChatProfile, ModelProfile의
    CRUD를 오케스트레이션한다.
    """

    def __init__(self, repos: RepositoryRegistry) -> None:
        self._repos = repos

    @staticmethod
    def _ensure_utf8(value: str, limit: int, field: str) -> None:
        if len(value.encode("utf-8")) > limit:
            raise ValueError(f"{field}는 UTF-8 {limit} bytes를 초과할 수 없습니다.")

    # --- UserPersona ---

    def get_all_user_personas(self) -> list[UserPersonaRow]:
        return self._repos.user_personas.get_all()

    def get_user_persona(self, id_: str) -> UserPersonaRow | None:
        return self._repos.user_personas.get_by_id(id_)

    def save_user_persona(
        self,
        name: str,
        description: str,
        speaking_style: str = "",
        boundaries: str = "",
        enabled: bool = True,
        existing_id: str | None = None,
    ) -> UserPersonaRow:
        for field, value, limit in (
            ("name", name, 320), ("description", description, 12_000),
            ("speaking_style", speaking_style, 6_000), ("boundaries", boundaries, 12_000),
        ):
            self._ensure_utf8(value, limit, field)
        row = UserPersonaRow(
            id=existing_id or new_id("up_"),
            name=name,
            description=description,
            speaking_style=speaking_style,
            boundaries=boundaries,
            enabled=int(enabled),
        )
        saved = self._repos.user_personas.upsert(row)
        logger.info("UserPersona 저장: %s", saved.name)
        return saved

    def delete_user_persona(self, id_: str) -> bool:
        """[v1.0.0] UserPersona를 삭제한다.

        채팅 세션이 이 UserPersona를 참조 중이면 삭제를 차단한다.
        """
        # 채팅 세션 참조 검사
        sessions = self._repos.chat_sessions.get_all()
        refs = [s.title for s in sessions if s.user_persona_id == id_]
        if refs:
            msg = f"UserPersona가 {len(refs)}개 세션에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        return self._repos.user_personas.delete_by_id(id_)

    # --- AIPersona ---

    def get_all_ai_personas(self) -> list[AIPersonaRow]:
        return self._repos.ai_personas.get_all()

    def get_ai_persona(self, id_: str) -> AIPersonaRow | None:
        return self._repos.ai_personas.get_by_id(id_)

    def save_ai_persona(
        self,
        name: str,
        role_name: str,
        personality: str,
        speaking_style: str,
        goals: str = "",
        restrictions: str = "",
        enabled: bool = True,
        existing_id: str | None = None,
        # [v0.2.0] Vibe Fill 확장 필드
        age: str = "",
        gender: str = "",
        appearance: str = "",
        backstory: str = "",
        relationships: str = "",
        skills: str = "",
        interests: str = "",
        weaknesses: str = "",
        source_persona_json: str = "{}",
    ) -> AIPersonaRow:
        self._ensure_utf8(source_persona_json, 256 * 1024, "source_persona_json")
        row = AIPersonaRow(
            id=existing_id or new_id("ai_"),
            name=name,
            role_name=role_name,
            personality=personality,
            speaking_style=speaking_style,
            goals=goals,
            restrictions=restrictions,
            enabled=int(enabled),
            # [v0.2.0] 확장 필드
            age=age,
            gender=gender,
            appearance=appearance,
            backstory=backstory,
            relationships=relationships,
            skills=skills,
            interests=interests,
            weaknesses=weaknesses,
            source_persona_json=source_persona_json,
        )
        saved = self._repos.ai_personas.upsert(row)
        logger.info("AIPersona 저장: %s", saved.name)
        return saved

    def delete_ai_persona(self, id_: str) -> bool:
        """[v1.0.0] AIPersona를 삭제한다.

        ChatProfile 또는 활성 세션의 DynamicState가 이 AIPersona를 참조 중이면 삭제를 차단한다. (FD-09)
        """
        # ChatProfile 참조 검사
        profiles = self._repos.chat_profiles.get_all()
        refs = [cp.name for cp in profiles if id_ in json.loads(cp.ai_persona_ids_json)]
        if refs:
            msg = f"AIPersona가 {len(refs)}개 채팅 프로필에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        # FD-09 / HIGH-08: 세션 DynamicState 참조 검사 (고아 상태 방지)
        ds_refs = self._repos.dynamic_states.get_by_character(id_)
        if ds_refs:
            msg = f"AIPersona가 {len(ds_refs)}개 세션의 동적 상태에서 사용 중입니다."
            raise ValueError(msg)
        return self._repos.ai_personas.delete_by_id(id_)

    # --- Lorebook ---

    def get_all_lorebooks(self) -> list[LorebookRow]:
        return self._repos.lorebooks.get_all()

    def get_lorebook(self, id_: str) -> LorebookRow | None:
        return self._repos.lorebooks.get_by_id(id_)

    def save_lorebook(
        self,
        name: str,
        description: str = "",
        existing_id: str | None = None,
    ) -> LorebookRow:
        existing = self._repos.lorebooks.get_by_id(existing_id) if existing_id else None
        now = datetime.now(timezone.utc).isoformat()
        row = LorebookRow(
            id=existing_id or new_id("lb_"),
            name=name,
            description=description,
            created_at=existing.created_at if existing is not None else now,
            updated_at=now,
        )
        saved = self._repos.lorebooks.upsert(row)
        logger.info("Lorebook 저장: %s", saved.name)
        return saved

    def delete_lorebook(self, id_: str) -> bool:
        """[v1.0.0] Lorebook을 삭제한다.

        ChatProfile이 이 Lorebook을 참조 중이면 삭제를 차단한다.
        삭제 시 하위 LoreEntry도 함께 삭제된다.
        """
        # ChatProfile 참조 검사
        profiles = self._repos.chat_profiles.get_all()
        refs = [cp.name for cp in profiles if id_ in json.loads(cp.lorebook_ids_json)]
        if refs:
            msg = f"Lorebook이 {len(refs)}개 채팅 프로필에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        return self._repos.lorebooks.delete_by_id(id_)

    def get_lore_entries(self, lorebook_id: str) -> list[LoreEntryRow]:
        return self._repos.lore_entries.get_by_lorebook(lorebook_id)

    def save_lore_entry(
        self,
        lorebook_id: str,
        title: str,
        activation_keys: list[str],
        content: str,
        priority: int = 100,
        enabled: bool = True,
        existing_id: str | None = None,
    ) -> LoreEntryRow:
        if self._repos.lorebooks.get_by_id(lorebook_id) is None:
            raise LookupError("Lorebook을 찾을 수 없습니다.")
        validate_lore_content(content)
        normalized_keys = normalize_lore_activation_keys(
            activation_keys, max_key_len=LORE_KEY_MAX_LEN,
        )
        if not LORE_KEYS_MIN_COUNT <= len(normalized_keys) <= LORE_KEYS_MAX_COUNT:
            raise ValueError("LoreEntry activation_keys가 유효하지 않습니다.")
        row = LoreEntryRow(
            id=existing_id or new_id("le_"),
            lorebook_id=lorebook_id,
            title=title,
            activation_keys_json=json.dumps(normalized_keys, ensure_ascii=False),
            content=content,
            priority=priority,
            enabled=int(enabled),
        )
        saved = self._repos.lore_entries.upsert(row)
        logger.info("LoreEntry 저장: %s", saved.title)
        return saved

    def delete_lore_entry(self, id_: str) -> bool:
        return self._repos.lore_entries.delete_by_id(id_)

    # --- Worldbook ---

    def get_all_worldbooks(self) -> list[WorldbookRow]:
        return self._repos.worldbooks.get_all()

    def get_worldbook(self, id_: str) -> WorldbookRow | None:
        return self._repos.worldbooks.get_by_id(id_)

    def save_worldbook(
        self,
        name: str,
        description: str = "",
        existing_id: str | None = None,
    ) -> WorldbookRow:
        existing = self._repos.worldbooks.get_by_id(existing_id) if existing_id else None
        now = datetime.now(timezone.utc).isoformat()
        row = WorldbookRow(
            id=existing_id or new_id("wb_"),
            name=name,
            description=description,
            created_at=existing.created_at if existing is not None else now,
            updated_at=now,
        )
        saved = self._repos.worldbooks.upsert(row)
        logger.info("Worldbook 저장: %s", saved.name)
        return saved

    def delete_worldbook(self, id_: str) -> bool:
        """[v1.0.0] Worldbook을 삭제한다.

        ChatProfile이 이 Worldbook을 참조 중이면 삭제를 차단한다.
        """
        # ChatProfile 참조 검사
        profiles = self._repos.chat_profiles.get_all()
        refs = [cp.name for cp in profiles if id_ in json.loads(cp.worldbook_ids_json)]
        if refs:
            msg = f"Worldbook이 {len(refs)}개 채팅 프로필에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        return self._repos.worldbooks.delete_by_id(id_)

    def get_world_entries(self, worldbook_id: str) -> list[WorldEntryRow]:
        return self._repos.world_entries.get_by_worldbook(worldbook_id)

    def save_world_entry(
        self,
        worldbook_id: str,
        title: str,
        content: str,
        category: str = "",
        priority: int = 100,
        enabled: bool = True,
        existing_id: str | None = None,
    ) -> WorldEntryRow:
        if self._repos.worldbooks.get_by_id(worldbook_id) is None:
            raise LookupError("Worldbook을 찾을 수 없습니다.")
        self._ensure_utf8(content, 16 * 1024, "WorldEntry.content")
        row = WorldEntryRow(
            id=existing_id or new_id("we_"),
            worldbook_id=worldbook_id,
            title=title,
            category=category,
            content=content,
            priority=priority,
            enabled=int(enabled),
        )
        saved = self._repos.world_entries.upsert(row)
        logger.info("WorldEntry 저장: %s", saved.title)
        return saved

    def save_lore_entries_batch(
        self,
        lorebook_id: str,
        entries: list[dict[str, object]],
        request_id: str,
    ) -> list[LoreEntryRow]:
        """승인된 Lore draft를 deterministic id로 원자적/idempotent 저장한다."""
        if self._repos.lorebooks.get_by_id(lorebook_id) is None:
            raise LookupError("Lorebook을 찾을 수 없습니다.")
        sf = self._repos.lore_entries._session_factory
        saved: list[LoreEntryRow] = []
        with sf() as session:
            for index, entry in enumerate(entries):
                digest = hashlib.sha256(f"{request_id}:{index}".encode()).hexdigest()[:24]
                row_id = f"le_{digest}"
                existing = session.get(LoreEntryRow, row_id)
                priority = entry["priority"]
                if isinstance(priority, bool) or not isinstance(priority, int):
                    raise ValueError("Lore priority가 유효하지 않습니다.")
                candidate = LoreEntryRow(
                    id=row_id, lorebook_id=lorebook_id, title=str(entry["title"]),
                    activation_keys_json=json.dumps(entry["activation_keys"], ensure_ascii=False),
                    content=str(entry["content"]), priority=priority, enabled=1,
                )
                if existing is not None:
                    if (
                        existing.lorebook_id != candidate.lorebook_id
                        or existing.title != candidate.title
                        or existing.activation_keys_json != candidate.activation_keys_json
                        or existing.content != candidate.content
                        or existing.priority != candidate.priority
                    ):
                        raise ValueError("request_id가 다른 Lore batch payload에 재사용됐습니다.")
                    saved.append(existing)
                else:
                    session.add(candidate)
                    saved.append(candidate)
            session.commit()
            for row in saved:
                session.refresh(row)
            return saved

    def save_world_entries_batch(
        self,
        worldbook_id: str,
        entries: list[dict[str, object]],
        request_id: str,
    ) -> list[WorldEntryRow]:
        """승인된 World draft를 category와 함께 원자적/idempotent 저장한다."""
        if self._repos.worldbooks.get_by_id(worldbook_id) is None:
            raise LookupError("Worldbook을 찾을 수 없습니다.")
        sf = self._repos.world_entries._session_factory
        saved: list[WorldEntryRow] = []
        with sf() as session:
            for index, entry in enumerate(entries):
                digest = hashlib.sha256(f"{request_id}:{index}".encode()).hexdigest()[:24]
                row_id = f"we_{digest}"
                existing = session.get(WorldEntryRow, row_id)
                priority = entry["priority"]
                if isinstance(priority, bool) or not isinstance(priority, int):
                    raise ValueError("World priority가 유효하지 않습니다.")
                candidate = WorldEntryRow(
                    id=row_id, worldbook_id=worldbook_id, title=str(entry["title"]),
                    category=str(entry["category"]), content=str(entry["content"]),
                    priority=priority, enabled=1,
                )
                if existing is not None:
                    if (
                        existing.worldbook_id != candidate.worldbook_id
                        or existing.title != candidate.title
                        or existing.category != candidate.category
                        or existing.content != candidate.content
                        or existing.priority != candidate.priority
                    ):
                        raise ValueError("request_id가 다른 World batch payload에 재사용됐습니다.")
                    saved.append(existing)
                else:
                    session.add(candidate)
                    saved.append(candidate)
            session.commit()
            for row in saved:
                session.refresh(row)
            return saved

    def delete_world_entry(self, id_: str) -> bool:
        return self._repos.world_entries.delete_by_id(id_)

    # --- ModelProfile ---

    def get_all_model_profiles(self) -> list[ModelProfileRow]:
        return self._repos.model_profiles.get_all()

    def get_model_profile(self, id_: str) -> ModelProfileRow | None:
        return self._repos.model_profiles.get_by_id(id_)

    def save_model_profile(
        self,
        name: str,
        provider_profile_id: str,
        model_id: str,
        settings_json: str,
        existing_id: str | None = None,
    ) -> ModelProfileRow:
        provider = self._repos.providers.get_by_id(provider_profile_id)
        if provider is None or not provider.enabled:
            raise ValueError("활성 Provider를 찾을 수 없습니다.")
        capability = self._repos.model_cache.get_by_provider_model(
            provider_profile_id, model_id,
        )
        if capability is None:
            raise ValueError("모델 capability cache가 없습니다. 연결 테스트 후 모델을 다시 가져오세요.")
        existing = self._repos.model_profiles.get_by_id(existing_id) if existing_id else None
        # PROV-H04: 기존 프로필 수정(PUT)에서 동일 (provider_profile_id, model_id)가 캐시에 존재하면
        # 24시간 TTL 만료만으로 파라미터 수정을 차단하지 않는다. (신규 생성·모델 변경은 TTL 유지)
        is_same_cached_model_edit = (
            existing is not None
            and existing.provider_profile_id == provider_profile_id
            and existing.model_id == model_id
        )
        try:
            fetched_at = datetime.fromisoformat(capability.fetched_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("모델 capability cache 시각이 유효하지 않습니다.") from exc
        if (
            not is_same_cached_model_edit
            and (datetime.now(timezone.utc) - fetched_at.astimezone(timezone.utc)).total_seconds() > 86400
        ):
            raise ValueError("모델 capability cache가 만료됐습니다. 모델을 다시 가져오세요.")
        try:
            raw_settings = json.loads(settings_json)
            settings = ModelGenerationSettings.model_validate(raw_settings)
        except Exception as exc:
            raise ValueError("모델 generation settings가 유효하지 않습니다.") from exc
        supported = set(json.loads(capability.supported_parameters_json))
        unsupported = set(settings.model_dump(exclude_unset=True)) - supported
        if unsupported:
            raise ValueError(f"모델이 지원하지 않는 설정입니다: {sorted(unsupported)}")
        if capability.max_output_tokens is not None and settings.max_output_tokens > capability.max_output_tokens:
            raise ValueError("max_output_tokens가 model capability를 초과합니다.")
        now = datetime.now(timezone.utc).isoformat()
        row = ModelProfileRow(
            id=existing_id or new_id("mp_"),
            name=name,
            provider_profile_id=provider_profile_id,
            model_id=model_id,
            settings_json=settings_json,
            created_at=existing.created_at if existing is not None else now,
            updated_at=now,
        )
        saved = self._repos.model_profiles.upsert(row)
        logger.info("ModelProfile 저장: %s", saved.name)
        return saved

    def delete_model_profile(self, id_: str) -> bool:
        """[v1.0.0] ModelProfile을 삭제한다.

        ChatProfile이 이 ModelProfile을 참조 중이면 삭제를 차단한다.
        """
        # ChatProfile 참조 검사
        profiles = self._repos.chat_profiles.get_all()
        refs = [cp.name for cp in profiles if cp.model_profile_id == id_]
        if refs:
            msg = f"ModelProfile이 {len(refs)}개 채팅 프로필에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        return self._repos.model_profiles.delete_by_id(id_)

    # --- ChatProfile ---

    def get_all_chat_profiles(self) -> list[ChatProfileRow]:
        return self._repos.chat_profiles.get_all()

    def get_chat_profile(self, id_: str) -> ChatProfileRow | None:
        return self._repos.chat_profiles.get_by_id(id_)

    def save_chat_profile(
        self,
        name: str,
        model_profile_id: str,
        ai_persona_ids: list[str],
        lorebook_ids: list[str],
        worldbook_ids: list[str],
        prompt_order_json: str,
        system_base: str,
        existing_id: str | None = None,
    ) -> ChatProfileRow:
        self._ensure_utf8(system_base, 64 * 1024, "ChatProfile.system_base")
        model_profile = self._repos.model_profiles.get_by_id(model_profile_id)
        if model_profile is None:
            raise ValueError("ModelProfile을 찾을 수 없습니다.")
        if not 1 <= len(ai_persona_ids) <= 5 or len(set(ai_persona_ids)) != len(ai_persona_ids):
            raise ValueError("ChatProfile은 중복 없는 활성 AIPersona 1~5개가 필요합니다.")
        for persona_id in ai_persona_ids:
            persona = self._repos.ai_personas.get_by_id(persona_id)
            if persona is None or not persona.enabled:
                raise ValueError(f"활성 AIPersona를 찾을 수 없습니다: {persona_id}")
        if len(lorebook_ids) > 10 or len(set(lorebook_ids)) != len(lorebook_ids):
            raise ValueError("ChatProfile의 lorebook_ids는 중복 없이 최대 10개까지 허용됩니다.")
        if len(worldbook_ids) > 10 or len(set(worldbook_ids)) != len(worldbook_ids):
            raise ValueError("ChatProfile의 worldbook_ids는 중복 없이 최대 10개까지 허용됩니다.")
        for lorebook_id in lorebook_ids:
            if self._repos.lorebooks.get_by_id(lorebook_id) is None:
                raise ValueError(f"Lorebook을 찾을 수 없습니다: {lorebook_id}")
        for worldbook_id in worldbook_ids:
            if self._repos.worldbooks.get_by_id(worldbook_id) is None:
                raise ValueError(f"Worldbook을 찾을 수 없습니다: {worldbook_id}")
        now = datetime.now(timezone.utc).isoformat()
        existing = self._repos.chat_profiles.get_by_id(existing_id) if existing_id else None
        try:
            raw_prompt_order = json.loads(prompt_order_json)
        except json.JSONDecodeError as exc:
            raise ValueError("prompt_order_json은 유효한 JSON이어야 합니다.") from exc
        prompt_order_json = json.dumps(
            normalize_prompt_order(raw_prompt_order), ensure_ascii=False,
        )
        row = ChatProfileRow(
            id=existing_id or new_id("cp_"),
            name=name,
            model_profile_id=model_profile_id,
            ai_persona_ids_json=json.dumps(ai_persona_ids),
            lorebook_ids_json=json.dumps(lorebook_ids),
            worldbook_ids_json=json.dumps(worldbook_ids),
            prompt_order_json=prompt_order_json,
            system_base=system_base,
            created_at=existing.created_at if existing is not None else now,
            updated_at=now,
        )
        saved = self._repos.chat_profiles.upsert(row)
        if existing is not None:
            # R2-M05: 기존 ChatProfile 수정 시 해당 프로필을 사용하는 비스트리밍 세션의 신규 캐릭터 DynamicState/SceneState 동기화
            self._sync_sessions_for_chat_profile(saved.id, ai_persona_ids, now)
        logger.info("ChatProfile 저장: %s", saved.name)
        return saved

    def _sync_sessions_for_chat_profile(
        self,
        chat_profile_id: str,
        active_persona_ids: list[str],
        now_iso: str,
    ) -> None:
        from chitchat.db.models import DynamicStateRow
        from chitchat.domain.scene import SceneState
        from chitchat.services.dynamic_state_engine import DynamicStateEngine
        from chitchat.services.state_codec import decode_scene_state

        dse = DynamicStateEngine()
        active_set = set(active_persona_ids)
        sessions = [
            s for s in self._repos.chat_sessions.get_all()
            if s.chat_profile_id == chat_profile_id and s.status != "streaming"
        ]
        for session in sessions:
            for pid in active_persona_ids:
                if self._repos.dynamic_states.get_by_character_session(pid, session.id) is None:
                    persona = self._repos.ai_personas.get_by_id(pid)
                    if persona is not None and persona.enabled:
                        init_state = dse.create_initial_state_from_persona(persona, session.id)
                        self._repos.dynamic_states.upsert(DynamicStateRow(
                            id=new_id("state_"),
                            character_id=pid,
                            session_id=session.id,
                            state_blob=dse.compress_state(init_state),
                            version=init_state.version,
                            turn_count=0,
                            updated_at=now_iso,
                        ))
            scene_row = self._repos.scene_states.get_by_session_id(session.id)
            if scene_row is not None:
                scene = decode_scene_state(scene_row.state_blob, expected_session_id=session.id)
                kept = [cid for cid in scene.present_character_ids if cid in active_set]
                for pid in active_persona_ids:
                    if pid not in kept:
                        kept.append(pid)
                if kept != scene.present_character_ids:
                    merged = scene.model_dump()
                    merged["present_character_ids"] = kept
                    merged["revision"] = scene.revision + 1
                    merged["updated_at_iso"] = now_iso
                    next_scene = SceneState.model_validate(merged)
                    self._repos.cas_update_scene_state(
                        session_id=session.id,
                        expected_revision=scene.revision,
                        next_scene=next_scene,
                    )

    def delete_chat_profile(self, id_: str) -> bool:
        """[v1.0.0] ChatProfile을 삭제한다.

        채팅 세션이 이 ChatProfile을 참조 중이면 삭제를 차단한다.
        """
        # 채팅 세션 참조 검사
        sessions = self._repos.chat_sessions.get_all()
        refs = [s.title for s in sessions if s.chat_profile_id == id_]
        if refs:
            msg = f"ChatProfile이 {len(refs)}개 세션에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)
        return self._repos.chat_profiles.delete_by_id(id_)

    def update_chat_profile_prompt_order(self, profile_id: str, prompt_order_json: str) -> ChatProfileRow:
        """[v0.1.3] ChatProfile의 prompt_order_json만 정규화·검증 후 갱신한다. (R2-M06)"""
        cp = self._repos.chat_profiles.get_by_id(profile_id)
        if not cp:
            msg = f"ChatProfile을 찾을 수 없습니다: {profile_id}"
            raise LookupError(msg)
        try:
            raw_prompt_order = json.loads(prompt_order_json)
        except json.JSONDecodeError as exc:
            raise ValueError("prompt_order_json은 유효한 JSON이어야 합니다.") from exc
        cp.prompt_order_json = json.dumps(
            normalize_prompt_order(raw_prompt_order), ensure_ascii=False,
        )
        saved = self._repos.chat_profiles.upsert(cp)
        logger.info("ChatProfile 프롬프트 순서 갱신: %s", saved.name)
        return saved
