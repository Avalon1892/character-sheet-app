from itertools import permutations

from app.advancement_rules import calculate_advancement_budgets
from app.content import magic_entries, martial_entries
from app.drawback_rules import drawback_pools, drawback_talent_grant, magic_talent_restriction_reason
from app.models import MartialTalent, Spell


def records(sphere, *names, martial=False):
    entries = martial_entries(sphere) if martial else magic_entries(sphere)
    result = []
    for i, name in enumerate((sphere + " Sphere", *names)):
        e = next(entry for entry in entries if entry["name"] == name)
        metadata = dict(catalog_key=e["key"], catalog_category=e["category"])
        result.append(MartialTalent(i, name, sphere, **metadata) if martial else
                      Spell(i, name, "Sphere", school_or_sphere=sphere, **metadata))
    return result


def budgets(spells=(), martial=()):
    return {b.key: b for b in calculate_advancement_budgets(
        classes=(), class_lookup=lambda _: None, intelligence_modifier=0, race="",
        skill_ranks=0, favored_skill_points=0, feats=(), martial_talents=martial,
        spells=spells, traditions=(), adjustments={},
    )}


def test_personal_warp_only_excludes_space_from_its_own_grant():
    warp = records("Warp", "Personal Warp", "Blink (space)")
    entries = magic_entries("Warp")
    grant = drawback_talent_grant(next(e for e in entries if e["name"] == "Personal Warp"), entries)
    assert any(e["name"] == "Pouncing Teleport" for e in grant.candidates)
    assert all("(space)" not in e["name"] for e in grant.candidates)
    for e in entries:
        if e["name"] in {"Mass Teleport [mass]", "Swap Placement", "Unwilling Teleport"}:
            assert magic_talent_restriction_reason(e, warp)
            assert e not in grant.candidates
    result = budgets(warp + records("Life", "Revitalize"))
    assert result["talents:magic:Warp"].remaining == 1
    assert result["talents"].used == 4
    assert result["talents"].total == 0
    assert "talents:magic:Warp" not in budgets(warp[1:])


def test_both_warp_bonuses_are_used_before_general_in_any_order():
    base, *rest = records("Warp", "Limited Warp", "Personal Warp", "Pouncing Teleport", "Blink (space)")
    for order in permutations(rest):
        result = budgets([base, *order])
        assert result["talents"].used == 1
        pool = result["talents:magic:Warp"]
        assert pool.used == pool.total == 2
        assert "Personal Warp: Pouncing Teleport" in pool.explanation
        assert "Limited Warp: Blink (space)" in pool.explanation


def test_reallocation_frees_the_right_grant_for_review():
    warp = records("Warp", "Taxing Teleport", "Personal Warp", "Distant Teleport")
    pool, = drawback_pools([], warp)
    assert len(pool.spent) == 1
    assert any(e["name"] == "Quick Teleport" for e in pool.available)
    assert all("(space)" not in e["name"] for e in pool.available)


def test_martial_and_magic_named_bonuses_never_subsidize_other_purchases():
    boxing = records("Boxing", "Defensive Pugilist", "Cross Counter", "Tight Guard", martial=True)
    life = records("Life", "Slow Recovery", "Revitalize")
    before = budgets(life[:-1], boxing[:-1])
    assert before["talents"].used == 3
    assert before["talents:martial:Boxing"].remaining == before["talents:magic:Life"].remaining == 1
    after = budgets(life, boxing)
    assert after["talents"].used == 3
    assert after["talents:martial:Boxing"].remaining == after["talents:magic:Life"].remaining == 0


def test_double_and_non_talent_grants():
    death = records("Death", "Flesh Artisan", "Corpse Manipulation", "Tomb Of Flesh")
    weather = records("Weather", "Personal Mantle")
    tech = records("Tech", "Alternative-Craft", martial=True)
    result = budgets(death + weather, tech)
    assert result["talents:magic:Death"].used == 2
    assert "talents:magic:Weather" not in result
    assert "talents:martial:Tech" not in result
    assert result["talents"].used == 3


def test_combined_category_is_not_a_license_to_spend_on_every_subtype():
    pool, = drawback_pools([], records("Dark", "Shadow Master", "Black Lung (darkness)"))
    assert not pool.spent
    assert any(e["name"] == "Animated Shadow (shadow)" for e in pool.available)
