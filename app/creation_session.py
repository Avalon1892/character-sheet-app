"""An isolated character, shared by every step until explicit creation."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.character_creation import CharacterCreationDraft, apply_character_creation_draft
from app.class_capabilities import ClassCapabilities, resolve_sphere_capabilities
from app.content import archetype_entry, class_entry
from app.database import CharacterRepository
from app.transfer import export_character, import_character


class CreationSession:
    def __init__(self):
        self._directory = TemporaryDirectory(prefix="character-builder-")
        self.path = Path(self._directory.name)
        self.repository = CharacterRepository(self.path / "draft.db")
        self.character_id = None
        self.last = None
        self.capabilities = ClassCapabilities()

    def close(self):
        self.repository.close()
        self._directory.cleanup()

    def sync(self, draft: CharacterCreationDraft):
        if self.last == draft:
            return
        repo = self.repository
        if self.character_id is None:
            self.character_id = repo.create_character(draft.name or "Draft", draft.character_type)
        cid = self.character_id
        existing = repo.list_class_levels(cid)
        old = existing[0] if existing else None
        # Older drafts used short preset names. Resolving the same catalog class
        # must not delete its attached choices when a draft is resumed.
        old_key = (class_entry(old.preset_key) or {}).get("key", old.preset_key) if old else None
        if old and (not draft.class_values or draft.class_values["preset_key"] not in (old.preset_key, old_key)):
            repo.delete_class_level(cid, old.id)
            old = None
        # Editing a name or an ability must not reinitialize class choices.
        same_class = self.last and all(
            getattr(self.last, field) == getattr(draft, field)
            for field in ("class_values", "archetype_keys", "optional_feature_keys", "archetype_choice_values")
        )
        apply_character_creation_draft(
            repo, cid, replace(draft, class_values=None) if same_class else draft,
            existing_class_id=old.id if old else None,
        )
        if not same_class:
            classes = repo.list_class_levels(cid)
            self.capabilities = resolve_sphere_capabilities(
                classes, repo.list_class_archetype_keys(cid),
                {key: archetype_entry(key) for key in draft.archetype_keys},
                {item.preset_key: class_entry(item.preset_key) or {} for item in classes},
            )
            # Only derived casting fields belong to the outgoing class. Do not
            # delete independently selected spells, talents or traditions.
            profile = repo.get_casting_profile(cid)
            if not self.capabilities.magic:
                repo.update_casting_profile(replace(profile, auto_spell_points=False,
                    casting_class_levels=0, caster_level=0, spell_points_current=0,
                    spell_points_maximum=0))
        self.last = draft

    def save(self, path: Path, settings: dict):
        export_character(self.repository, self.character_id, self.path / "export.json")
        data = json.loads((self.path / "export.json").read_text(encoding="utf-8"))
        data["character"].update(name=self.last.name, character_type=self.last.character_type)
        data["creator"] = settings
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def resume(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("creator"), dict):
            raise ValueError("Choose a saved character draft.")
        cid = import_character(self.repository, path)
        self.character_id = cid
        return data["creator"]

    def commit(self, target):
        if not self.last or not self.last.name:
            raise ValueError("A name is required.")
        path = self.path / "finished.json"
        self.save(path, {})
        return import_character(target, path)
