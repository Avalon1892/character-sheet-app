from app.class_proficiencies import resolved_proficiencies
from app.content import archetype_entry, class_entry
from app.database import CharacterRepository
from app.models import ManualProficiency
from app.proficiency_rules import _discipline, _discipline_rules, _feature, _trait, proficiency_grants
from app.services.character_state import CharacterStateSnapshot
from app.transfer import export_character, import_character


def test_proficiency_sources_refresh_and_transfer(tmp_path):
    repo = CharacterRepository(tmp_path / "test.db")
    try:
        cid = repo.create_character("Combined", "Pathfinder 1e")
        repo.add_class_level(cid, "Prodigy", 1, "3/4", "Poor", "Good", "Good", "prodigy", 8, 8)
        repo.add_feat(cid, "Exotic Weapon Proficiency", choice="Whip")
        repo.add_trait(cid, "Shoanti Tattoo")
        repo.add_martial_talent(cid, "Armor Training", "Equipment")
        repo.save_manual_proficiencies(ManualProficiency(cid, "Net", "Bone armor", "House rule"))

        def ledger():
            return proficiency_grants(repo, CharacterStateSnapshot.load(repo, cid), ())

        rows = ledger()
        assert rows[0].armor == "Light armor, Bucklers"
        assert rows[-1].armor == "Medium armor, Heavy armor"
        assert any(r.weapons == "Whip" for r in rows)
        assert any("klar" in r.weapons for r in rows)
        repo.set_feat_enabled(cid, repo.list_feats(cid)[0].id, False)
        repo.delete_trait(cid, repo.list_traits(cid)[0].id)
        repo.delete_class_level(cid, repo.list_class_levels(cid)[0].id)
        rows = ledger()
        assert len(rows) == 2 and rows[0].weapons == "Net"
        assert rows[-1].armor == "Light armor, Medium armor"
        path = tmp_path / "export.character.json"
        export_character(repo, cid, path)
        copy = import_character(repo, path)
        assert repo.manual_proficiencies(copy) == ManualProficiency(copy, "Net", "Bone armor", "House rule")
        repo.save_manual_proficiencies(ManualProficiency(cid))
        assert [r.source for r in ledger()] == ["Equipment · Armor Training"]
        assert repo.manual_proficiencies(copy).weapons == "Net"
    finally:
        repo.close()


def test_archetype_removes_tower_shields_and_structured_data_wins():
    fighter = class_entry("fighter")
    dragoon = archetype_entry("pathfinder-archetype:pathfinder-class:fighter:dragoon")
    assert "Tower shields" in resolved_proficiencies(fighter, [])[1]
    assert resolved_proficiencies(fighter, [dragoon])[1] == ("Light armor", "Medium armor", "Heavy armor", "Shields")
    explicit = dict(dragoon, class_modifications={"proficiencies": {"mode": "replace", "weapons": ["Net"]}})
    assert resolved_proficiencies(fighter, [explicit]) == (("Net",), ())
    herald = archetype_entry("pathfinder-archetype:pathfinder-class:cleric:herald-caller")
    assert resolved_proficiencies(class_entry("cleric"), [herald])[1] == ("Light armor",)


def test_feature_grants_are_not_prerequisites_or_familiarity_categories():
    assert _feature("Medium Armor", "At 7th level, a magus gains proficiency with medium armor.", False) == ("", "Medium armor")
    assert _feature("Heavy Armor", "At 13th level, the sphere magus gains proficiency with heavy armor.", False) == ("", "Heavy armor")
    assert _feature("Skill at Arms", "", False) == ("Martial weapons", "Heavy armor")
    assert not any(_feature("Example", "Prerequisites: proficiency with light armor.", False))
    assert not any(_feature("Example", "You gain proficiency with it.", False))
    assert _feature("Weapon Familiarity", "Elves are proficient with longbows and treat elven weapons as martial.", True) == ("longbows", "")
    assert not _trait("heirloom weapon", "Attacks of opportunity: Longsword")
    assert _trait("heirloom weapon", "Proficiency: Longsword")[0] == "Longsword (heirloom only)"
    assert _trait("regional recluse", "Ilsurian")[1] == "Light shields"
    assert _trait("well-balanced blade", "Katana")[0] == "Katana (one-handed)"


def test_equipment_discipline_grants_and_repeated_picks():
    assert len(_discipline_rules()) >= 40
    for name in _discipline_rules():
        assert any(_discipline(name, "Net", 1)), name
    assert "two-handed only" in _discipline("knightly training", "", 1)[0]
    assert "one-handed" in _discipline("ninjutsu training", "", 2)[0]
    assert _discipline("custom training", "Net / Whip", 1)[0] == "Net / Whip"
    assert "tower shields" in _discipline("shield training", "", 1)[1]
