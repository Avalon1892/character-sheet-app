"""Export saved Destructive Edge attacks, including ones hidden at export time."""
from app.rules import prodigy_level
from app.services.character_calculations import CharacterCalculationService
from app.services.sheet_presentation import presented_attacks
from app.ui.play_pdf import Preview


EDGE = "destruction_destructive_edge"


def edge_records(snapshot, calc):
    if prodigy_level(snapshot.classes) < 2 or not any(
        spell.catalog_category == "Base Sphere" and spell.school_or_sphere == "Destruction"
        for spell in snapshot.spells
    ):
        return ()
    formulas = calc.repository.numeric_formulas(calc.character_id, "attack")
    return tuple(a for a in calc.attacks() if any(
        EDGE in expression.casefold() for expression in (
            a.visibility_condition, formulas.get(("attack", a.id, "attack_bonus"), ""),
            formulas.get(("attack", a.id, "damage_bonus"), ""),
        )
    ))


def edge_values(repo, cid, focus, links, records):
    preview = Preview(repo, cid, focus, links, EDGE)
    calc = CharacterCalculationService(preview, cid, sequence_active=True, sequence_links=links)
    values = {}
    for attack in presented_attacks(calc, records):
        key = str(attack.record.id)
        visible = calc.attack_is_visible(attack.record)
        values["Hit"+key] = f"{attack.result.attack_bonus:+}" if visible else "-"
        values["Damage"+key] = attack.result.damage_display if visible else "-"
    return values
