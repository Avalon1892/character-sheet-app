"""One-time, conservative default upgrades; explicit user layouts always win."""
from __future__ import annotations

import json


def migrate_talents_page(presentation, character_id, state):
    """Merge the retired Magic page without dropping blocks or their styling."""
    tabs=presentation.list_tabs(character_id)
    for tab in tabs:
        if tab.key=="abilities" and tab.name in ("Ability","Abilities","Martial"):
            presentation.rename_tab(character_id,"abilities","Talents")
    with presentation.connection.batch():
        for instance in presentation.list_instances(character_id):
            snapshot=instance.template_snapshot
            if snapshot.get("default_tab")=="magic":
                presentation.connection.execute(
                    "UPDATE sheet_block_instances SET template_snapshot_json=? WHERE id=?",
                    (json.dumps({**snapshot,"default_tab":"abilities"}),instance.id),
                )
        if any(tab.key=="magic" for tab in tabs):
            presentation.remove_tab(character_id,"magic",move_to="abilities")
    layout=state.get("layout",{})
    try:
        freeform=json.loads(layout.get("freeform","{}") or "{}")
        order=json.loads(layout.get("layout","{}") or "{}")
    except (TypeError,ValueError):
        return
    if isinstance(freeform,dict):
        for value in freeform.values():
            if value.get("page")=="magic":
                value["page"]="abilities"
        if freeform:
            layout["freeform"]=json.dumps(freeform)
    if isinstance(order,dict):
        if "magic_main" in order:
            order["magic_talents_column"]=order.pop("magic_main")
        entries=order.get("abilities_main",[])
        martial=[entry for entry in entries
                 if (entry if isinstance(entry,str) else entry.get("section"))
                 in ("martial_talents","moldable_talents")]
        if martial:
            order["martial_talents_column"]=martial
            order["abilities_main"]=[entry for entry in entries if entry not in martial]
        if order:
            layout["layout"]=json.dumps(order)
    if state.get("page")=="magic":
        state["page"]="abilities"


def migrate_character_page_split(presentation, character_id, state):
    """Move factory blocks only; keep edited layouts and tracker data intact."""
    from .pages import PLACEMENTS
    connection = presentation.connection
    key = "character-page-split-v1"
    if connection.execute(
        "SELECT 1 FROM sheet_presentation_migrations WHERE character_id=? AND migration_key=?",
        (character_id, key),
    ).fetchone():
        return
    layout = state.get("layout", {})
    try:
        freeform = json.loads(layout.get("freeform", "{}") or "{}")
        order = json.loads(layout.get("layout", "{}") or "{}")
    except (TypeError, ValueError):
        return
    destinations = {section: page for page in ("traditions_casting",)
                    for section in PLACEMENTS[page]}
    with connection.batch():
        tabs = [tab.key for tab in presentation.list_tabs(character_id)]
        if "advancement" in tabs:
            destinations.update({s: "advancement" for s in PLACEMENTS["build"] if s != "overview"})
        if "progression" in tabs:
            added = [page for page in ("advancement", "traditions_casting") if page in tabs]
            tabs = [page for page in tabs if page not in added]
            index = tabs.index("progression") + 1
            tabs[index:index] = added
            presentation.reorder_tabs(character_id, tabs)
        for instance in presentation.list_instances(character_id):
            snapshot = instance.template_snapshot
            section = snapshot.get("section_key")
            if (section not in destinations and section != "custom_trackers"):
                continue
            if (order or not isinstance(freeform, dict) or section in freeform
                    or layout.get("sizes/" + section)
                    or instance.tab_key != "build" or snapshot.get("default_tab") != "build"
                    or not instance.visible or (instance.x, instance.y) != (24, 24)
                    or (instance.width, instance.height) != (snapshot.get("width"), snapshot.get("height"))
                    or presentation.list_cell_overrides(instance.id)):
                continue
            if section == "custom_trackers":
                presentation.set_instance_visible(instance.id, False)
            else:
                destination = destinations[section]
                connection.execute(
                    "UPDATE sheet_block_instances SET tab_key=?,template_snapshot_json=? WHERE id=?",
                    (destination, json.dumps({**snapshot, "default_tab": destination}), instance.id),
                )
        connection.execute(
            "INSERT INTO sheet_presentation_migrations (character_id,migration_key) VALUES (?,?)",
            (character_id, key),
        )


SKILLS_REFERENCE_LAYOUT = "skills-reference-columns-v1"


def merge_character_tabs(presentation, character_id, state):
    """Retire empty factory pages, keeping explicitly positioned custom blocks accessible."""
    from .pages import PLACEMENTS
    old = {"progression", "advancement"}
    tabs = {t.key for t in presentation.list_tabs(character_id)}
    if not old.intersection(tabs):
        return
    try:
        free = json.loads(state.get("layout", {}).get("freeform") or "{}")
    except (TypeError, ValueError):
        return
    connection = presentation.connection
    with connection.batch():
        retained = set()
        for instance in presentation.list_instances(character_id):
            if instance.tab_key not in old:
                continue
            snapshot = instance.template_snapshot
            section = snapshot.get("section_key")
            if section not in PLACEMENTS["build"] or section in free:
                retained.add(instance.tab_key)
                continue
            connection.execute(
                "UPDATE sheet_block_instances SET tab_key=?, template_snapshot_json=? WHERE id=?",
                ("build", json.dumps({**snapshot, "default_tab": "build"}), instance.id),
            )
        for key in old.intersection(tabs) - retained:
            connection.execute("DELETE FROM sheet_tabs WHERE character_id=? AND tab_key=? AND builtin=1",
                               (character_id, key))
            if state.get("page") == key:
                state["page"] = "build"


def migrate_feats_traits_skills_page(presentation, character_id, state):
    """Move old default blocks, preserving explicitly customized placements."""
    connection = presentation.connection
    key = "feats-traits-skills-page-v1"
    if connection.execute(
        "SELECT 1 FROM sheet_presentation_migrations WHERE character_id=? AND migration_key=?",
        (character_id, key),
    ).fetchone():
        return
    layout = state.get("layout", {})
    try:
        freeform = json.loads(layout.get("freeform", "{}") or "{}")
        order = json.loads(layout.get("layout", "{}") or "{}")
    except (TypeError, ValueError):
        return
    with connection.batch():
        for instance in presentation.list_instances(character_id):
            snapshot = instance.template_snapshot
            section = snapshot.get("section_key")
            if (section in ("feats", "traits") and not order
                    and isinstance(freeform, dict) and section not in freeform
                    and not layout.get("sizes/" + section)
                    and instance.tab_key == snapshot.get("default_tab") == "abilities"
                    and (instance.x, instance.y) == (24, 24)
                    and (instance.width, instance.height) == (snapshot.get("width"), snapshot.get("height"))
                    and not presentation.list_cell_overrides(instance.id)):
                connection.execute(
                    "UPDATE sheet_block_instances SET tab_key=?,template_snapshot_json=? WHERE id=?",
                    ("skills", json.dumps({**snapshot, "default_tab": "skills"}), instance.id),
                )
        connection.execute(
            "INSERT INTO sheet_presentation_migrations (character_id,migration_key) VALUES (?,?)",
            (character_id, key),
        )


def migrate_traditions_character_page(presentation, character_id):
    """Correct the old Equipment default without moving user-placed blocks."""
    connection = presentation.connection
    key = 'traditions-character-page-v1'
    if connection.execute(
        'SELECT 1 FROM sheet_presentation_migrations WHERE character_id=? AND migration_key=?',
        (character_id, key),
    ).fetchone():
        return
    with connection.batch():
        for instance in presentation.list_instances(character_id):
            snapshot = instance.template_snapshot
            if (snapshot.get('section_key') in ('traditions', 'optional_traditions')
                    and instance.tab_key == 'inventory' and snapshot.get('default_tab') == 'inventory'
                    and (instance.x, instance.y) == (24, 24)):
                connection.execute(
                    'UPDATE sheet_block_instances SET tab_key=?,template_snapshot_json=? WHERE id=?',
                    ('build', json.dumps({**snapshot, 'default_tab': 'build'}), instance.id),
                )
        connection.execute(
            'INSERT INTO sheet_presentation_migrations (character_id,migration_key) VALUES (?,?)',
            (character_id, key),
        )


def migrate_skills_reference_layout(presentation, character_id, state):
    """Move only an untouched old Special Abilities block to its new default.

    The saved template records which factory composition a character started
    with. Keeping that snapshot for customized characters lets the UI preserve
    their previous baseline without inventing absolute positions for it.
    """
    connection=presentation.connection
    if connection.execute(
        "SELECT 1 FROM sheet_presentation_migrations WHERE character_id=? AND migration_key=?",
        (character_id,SKILLS_REFERENCE_LAYOUT),
    ).fetchone():
        return
    instances={instance.template_snapshot.get("section_key"):instance
               for instance in presentation.list_instances(character_id)}
    abilities=instances.get("special_abilities")
    skills=instances.get("skills")
    layout=state.get("layout",{})
    try:
        freeform=json.loads(layout.get("freeform","{}") or "{}")
        order=json.loads(layout.get("layout","{}") or "{}")
    except (TypeError,ValueError):
        freeform=None
        order=None
    untouched=isinstance(freeform,dict) and not order
    for key,instance,old_page in (("skills",skills,"skills"),
                                  ("special_abilities",abilities,"abilities")):
        if instance is None:
            untouched=False
            continue
        snapshot=instance.template_snapshot
        untouched=untouched and (
            instance.tab_key==old_page
            and snapshot.get("default_tab")==old_page
            and instance.visible
            and (instance.x,instance.y)==(24,24)
            and (instance.width,instance.height)==(snapshot.get("width"),snapshot.get("height"))
            and key not in (freeform or {})
            and not layout.get("sizes/"+key)
            and not presentation.list_cell_overrides(instance.id)
        )
    with connection.batch():
        if untouched:
            snapshot={**abilities.template_snapshot,"default_tab":"skills"}
            connection.execute(
                "UPDATE sheet_block_instances SET tab_key=?,template_snapshot_json=? WHERE id=?",
                ("skills",json.dumps(snapshot),abilities.id),
            )
        connection.execute(
            "INSERT INTO sheet_presentation_migrations (character_id,migration_key) VALUES (?,?)",
            (character_id,SKILLS_REFERENCE_LAYOUT),
        )
