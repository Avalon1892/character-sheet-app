"""Theme-aware presentation adapter for the shared reference catalog."""
from app.reference_rules import reference_html
from app.ui.refined.theme import PALETTES

def reference_link_color(owner):
    widget = owner
    theme = "classic"
    while widget is not None:
        if hasattr(widget, "theme"):
            theme = widget.theme
            break
        widget = widget.parentWidget()
    return PALETTES.get(theme, PALETTES["classic"]).accent


def reference_document_html(owner, markup):
    """Apply the same readable type and link contrast to collection/index pages."""
    color = reference_link_color(owner)
    return '<div style="font-size:11pt">' + markup.replace('<a ', f'<a style="color:{color}" ') + '</div>'


def reference_details_html(owner, entry, **kwargs):
    return reference_html(entry, link_color=reference_link_color(owner), **kwargs)


def destructive_blast_details(owner):
    """Base blast, before any blast-type or shape modifications."""
    stats = owner.sphere_stats_table
    current = next((int(stats.item(r, 1).text()) for r in range(stats.rowCount())
                    if stats.item(r, 0).text() == "Destruction"), 0)
    colors = PALETTES.get(owner.theme, PALETTES["classic"])
    rows = []
    levels = list(range(1, 21))
    if current > 20:
        levels.append(current)
    for level in levels:
        bg = colors.selection if level == current else (colors.page if level % 2 else colors.surface)
        label = f"<b>{level} (you)</b>" if level == current else str(level)
        rows.append(f'<tr bgcolor="{bg}"><td align="center">{label}</td>'
                    f'<td align="center">{(level+1)//2}d6</td>'
                    f'<td align="center">{max(2, level)}d6</td></tr>')
    return f"""
        <h2>Destructive Blast</h2>
        <p><b>Destruction</b> · Standard action · Spell resistance applies</p>
        <p>Make a melee touch attack or a ranged touch attack within close range.
        The ranged attack counts as a ray. The basic blast deals bludgeoning damage
        and bypasses DR/magic, but not other damage reduction automatically.</p>
        <h3>Base damage by caster level</h3>
        <p>At will, gain one die at each odd caster level. Spend 1 SP for one die
        per caster level, with a minimum of 2d6.</p>
        <table width="100%" cellspacing="0" cellpadding="4">
        <tr bgcolor="{colors.magic}"><th>CL</th><th>0 SP</th><th>1 SP</th></tr>
        {''.join(rows)}</table>
        <h3>Modifying a blast</h3>
        <p>Apply at most one blast type and one blast shape. Combat maneuvers
        granted by either ignore normal size limits. The table excludes talent
        modifiers and additional costs.</p>"""
