"""Condition choices and shared, reversible adjustments for interactive exports."""
from app.models import CONDITION_PRESETS

# PF1 Core Rulebook pp. 565-568 plus Battered. Only unconditional totals are
# folded into the character. Short cues keep target/action-specific rules local.
CUES = {
    "Battered": "CMD -2; no maneuver AoO",
    "Bleed": "Take bleed at turn start",
    "Blinded": "Sight fails; opposed Percept. -4",
    "Broken": "Apply to affected item only",
    "Confused": "Roll d% for this turn",
    "Cowering": "No actions; lose Dex to AC",
    "Dazed": "No actions",
    "Dazzled": "Sight Perception -1",
    "Dead": "Cannot act or heal normally",
    "Deafened": "Sound fails; verbal failure 20%",
    "Disabled": "Move or standard; exertion 1 HP",
    "Dying": "Unconscious; check to stabilize",
    "Energy Drained": "One negative level per slot",
    "Entangled": "Half speed; no run or charge",
    "Exhausted": "Half speed; no run or charge",
    "Fascinated": "Reactive skill checks -4",
    "Fatigued": "No run or charge",
    "Flat-Footed": "Lose Dex to AC; no AoO",
    "Frightened": "Flee if possible",
    "Grappled": "Grapple / escape: ignore -2",
    "Helpless": "Melee attackers get +4",
    "Incorporeal": "Ignore nonmagical attacks",
    "Invisible": "Vs sighted: +2 hit, deny Dex",
    "Nauseated": "Move only; no spells or attacks",
    "Panicked": "Drop items and flee",
    "Paralyzed": "Helpless; mental actions only",
    "Petrified": "Stone; unconscious",
    "Pinned": "No movement; limited casting",
    "Prone": "Only crossbows at range",
    "Shaken": "-2 attacks, checks and saves",
    "Sickened": "-2 attacks, damage and checks",
    "Stable": "Not dying; still unconscious",
    "Staggered": "Move or standard only",
    "Stunned": "Drop items; no actions",
    "Unconscious": "Helpless; no actions",
}


class Unconditioned:
    """Read a clean base for all sequence/focus previews without changing the save."""
    def __init__(self, repo):
        self.repo = repo

    def __getattr__(self, key):
        return getattr(self.repo, key)

    def list_conditions(self, character_id):
        return []


def panel(sheet):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen
    selected = sheet.nav.conditions
    rows = max(2, (len(selected)+1)//2)
    height = rows*19
    if sheet.y+height+6 > 745:
        sheet.start("Conditions")
    sheet.p.fillRect(0, sheet.y, 74, height-1, QColor("#723648"))
    sheet.centered(37, sheet.y+height//2-7, "CONDITIONS", 9, "white", True)
    # One list-and-cross icon under a transparent control in both formats.
    top = sheet.y + height//2 - 4
    p = sheet.p
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#fbe9df"))
    p.drawRoundedRect(QRectF(15, top, 44, 19), 5, 5)
    p.setPen(QPen(QColor("#723648"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for y, end in ((5, 35), (9, 33), (13, 31)):
        p.drawLine(25, top+y, end, top+y)
    p.drawLine(40, top+5, 48, top+13)
    p.drawLine(40, top+13, 48, top+5)
    p.restore()
    sheet.field("ClearConditions", 3, top-1, 68, 22)
    for i in range(rows*2):
        x, y = 77 + i%2*230, sheet.y + i//2*19
        sheet.p.fillRect(x, y, 227, 18, QColor("#fbf3ee"))
        sheet.p.fillRect(x, y, 100, 18, QColor("#f2e3dd"))
        sheet.field(f"Condition{i}", x, y, 100, 18)
        sheet.field(f"Cue{i}", x+101, y, 126, 18)
    sheet.y += height+4


def model_data(nav, sheet):
    slots = [key for key in nav.fields if key.startswith("Condition")]
    preset = {name: dict(values) for name, values in CONDITION_PRESETS.items()}
    for name in ("Frightened", "Panicked"):
        preset[name] = preset["Shaken"]
    preset["Grappled"] = preset["Entangled"]
    dodge = {k: sum(c.value for c in sheet.combat[k].contributions
                    if c.applied and c.bonus_type == "dodge") for k in ("ac", "touch_ac", "cmd")}
    return dict(cues=CUES, presets=preset, dodge=dodge,
                slots={k: nav.conditions[i] if i < len(nav.conditions) else "None" for i,k in enumerate(slots)})


CONDITIONS_JS = r"""
function conditionEffects(m,values){
 var data=m.conditions,seen={},pen={},drain=0,key,name;
 for(key in data.slots){
  name=values[key];
  if(name=='Energy Drained')drain++;
  if(data.cues[name])seen[name]=true;
 }
 var ignored={Fatigued:seen.Exhausted,Grappled:seen.Pinned,
  Shaken:seen.Frightened||seen.Panicked,Frightened:seen.Panicked};
 for(name in seen){
  if(ignored[name]||name=='Prone')continue;
  var preset=data.presets[name]||{};
  for(key in preset){
   if(name=='Blinded'&&key=='skills')continue;
   pen[key]=(pen[key]||0)+preset[key];
  }
 }
 var helpless=seen.Helpless||seen.Paralyzed||seen.Petrified||seen.Unconscious||seen.Dying||seen.Stable&&!seen.Disabled;
 var deny=helpless||seen['Flat-Footed']||seen.Blinded||seen.Pinned||seen.Cowering||seen.Stunned;
 var ac=(pen.ac||0)-(seen.Pinned?4:0)-(seen.Cowering?2:0)-(seen.Stunned?2:0);
 var attack=(pen.attack||0)-drain;
 var check=(pen.skills||0)-drain;
 var stop=helpless||seen.Grappled||seen.Pinned||seen.Dead||seen.Stunned||seen.Dazed||seen.Cowering||seen.Fascinated;
 var half=seen.Exhausted||seen.Entangled;
 var prone=seen.Prone?data.presets.Prone.attack:0;
 return {
  ignored:ignored,pen:pen,drain:drain,deny:deny,damage:pen.damage||0,attack:attack,
  melee:attack+prone,stop:stop,half:half,noRun:stop||half||seen.Fatigued||seen.Prone||seen.Staggered||seen.Disabled||seen.Nauseated,
  combat:{ac:ac,touch_ac:ac,flat_footed_ac:ac,cmd:ac+(pen.cmd||0)-drain,cmb:attack+prone,
   fortitude:(pen.fortitude||0)-drain,reflex:(pen.reflex||0)-drain,will:(pen.will||0)-drain,
   initiative:check-(seen.Deafened?4:0)},
  score:function(a,v){
   if(a=='dexterity'&&helpless||a=='strength'&&seen.Paralyzed)return 0;
   return Math.max(0,v+(pen[a]||0));
  },
  speed:function(v){return stop?0:half?Math.floor(v/2):v},
  skill:function(a){return check+(seen.Blinded&&(a=='strength'||a=='dexterity')?data.presets.Blinded.skills:0)}
 };
}
function conditionCues(m,row,values,c,armor){
 var seen={},i=0;
 var ac=num(armor===undefined?row.Statac:armor);
 for(var key in m.conditions.slots){
  var name=values[key],cue=m.conditions.cues[name]||'';
  if(name=='Prone')cue='AC '+(ac-4)+' melee / '+(ac+4)+' ranged';
  if(c.ignored[name])cue='Superseded';
  if(seen[name]&&cue&&name!='Energy Drained')cue='Already applied';
  seen[name]=true;
  row['Cue'+i++]=cue;
 }
}
function scoreInput(shift,c,attr,val){
 return Math.max(0,Number(val)-(shift?scoreBonus(shift,attr):0)-(c.pen[attr]||0));
}
function attackPenalty(m,c,key){
 var w=m.weapons[key.replace(/^(Hit|Damage)/,'')];
 return key.indexOf('Damage')===0?c.damage:w&&w[3]?c.attack:c.melee;
}
"""
