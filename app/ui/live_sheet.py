"""Interactive overlays shared by the printable reference and offline phone sheet."""
import base64
import json
from io import BytesIO

from app.bonded_companion_rules import (
    bonded_companion_grants, bonded_companion_progression, calculate_familiar_statistics,
    familiar_entry,
)
from app.rules import prodigy_level, total_bab, total_base_save
from app.ui.export_conditions import CONDITIONS_JS, model_data
from app.ui.imbue_attacks import EDGE, edge_values


def render_familiar(sheet, s, calc):
    repo, cid = calc.repository, calc.character_id
    grant = bonded_companion_grants(repo, cid).get("familiar")
    if not grant:
        return
    pet = repo.get_bonded_companion(cid, "familiar")
    details = json.loads(pet.details_json or "{}")
    master = dict(maximum_hp=calc.hit_point_maximum(), bab=total_bab(s.classes),
                  character_level=sum(c.level for c in s.classes),
                  base_saves={k: total_base_save(s.classes, k) for k in ("fortitude", "reflex", "will")})
    stats = calculate_familiar_statistics(
        familiar_entry(details.get("familiar_key", "")),
        bonded_companion_progression("familiar", grant.level, grant.variant),
        master, variant=grant.variant, details=details, ability_overrides=details.get("abilities", {}))
    if stats:
        from app.ui.inquisitor_pdf import CompanionCard
        if sheet.y+228>745:
            sheet.start("Companions")
        else:
            sheet.y+=12
        card=CompanionCard(sheet,"Familiar",pet.name or pet.species,grant.level,"#345579","#e6eef7")
        card.strip([("HP",(pet.current_hp,stats.maximum_hp)),("AC",stats.armor_class),
                    ("Touch",stats.touch_ac),("Flat-footed",stats.flat_footed_ac),
                    ("Init",stats.initiative),("Speed",stats.speed)],True)
        card.combat(stats,list(stats.abilities.items()))
        notes=[("Senses",stats.senses),("Qualities",stats.special_qualities),("Master benefit",stats.familiar_special)]
        if pet.name:
            notes.insert(0,("Species",pet.species))
        card.notes([(label,value) for label,value in notes if value])
        return
    sheet.section("Familiar", [f"{pet.name}   {pet.species}    /    Level {grant.level}".strip()], prose=True)


def martial_dc_label(s):
    key = max(s.practitioner_abilities, key=lambda a: s.abilities[a].ability_modifier)
    modifier = s.abilities[key].ability_modifier
    half = total_bab(s.classes) // 2
    sign = "+" if modifier >= 0 else "-"
    return f"DC {10+half+modifier}  (10 + {half} [BAB/2] {sign} {abs(modifier)} {key[:3].upper()})"


ABILITY_JS = CONDITIONS_JS + """
function attackState(m,f,n,imbue){
 var id=f+':'+n,base=m.states[id],overrides=m.edge&&imbue===m.edge.key&&m.edge.states[id];
 if(!overrides)return base;
 var row={},k;
 for(k in base)row[k]=base[k];
 for(k in overrides)row[k]=overrides[k];
 return row;
}
function showAttacks(m,base,show){
 if(!m.edge)return;
 for(var id in m.edge.rows){
  var keys=m.edge.rows[id],visible=base['Hit'+id]!=='-';
  for(var i=0;i<keys.length;i++)show(keys[i],visible);
 }
}
function recover(m,maxHP,read,write,pool){
 write('HP',String(maxHP));write('Temp','');write('Nonlethal','');
 for(var i=0;i<m.companions.length;i++){
  var pet=m.companions[i];
  write(pet.CurrentLife,read(pet.MaximumLife));
  if(pet.PetTemp)write(pet.PetTemp,'');
 }
 for(var key in m.pools)pool(key,m.pools[key][2]);
}
function adjusted(m,base,read,shift,c){
 var row={},delta={},mod={},a,k;
 function signed(v){return v>0?'+'+v:String(v)}
 for(k in base)row[k]=base[k];
 for(a in m.scores){
  var v=Number(read('Score'+a));
  if(!isFinite(v)||v<0)v=m.scores[a];
  v=c.score(a,shift?shiftedScore(shift,a,v):v);
  row['Score'+a]=String(v);
  mod[a]=Math.floor((v-10)/2);
  delta[a]=mod[a]-Math.floor((m.scores[a]-10)/2);
  row['Mod'+a]=signed(mod[a]);
 }
 for(k in m.combat){
  var total=m.combat[k][0],deps=m.combat[k][1];
  for(var i=0;i<deps.length;i++){
   a=deps[i];
   var cap=k=='flat_footed_ac'?0:m.dexCap;
   var newCap=shift&&shift.meld&&k!='flat_footed_ac'?(m.shift.encCap==null?1000:m.shift.encCap):cap;
   total+=a=='dexterity'&&k.indexOf('ac')>=0?
    Math.min(newCap,mod[a])-Math.min(cap,mod[a]-delta[a]):delta[a];
  }
  if(shift)total+=shift.combat[k]||0;
  total+=c.combat[k]||0;
  if(c.deny&&k in m.conditions.dodge){
   var dexCap=k=='cmd'?1000:shift&&shift.meld?(m.shift.encCap==null?1000:m.shift.encCap):m.dexCap;
   if(deps.indexOf('dexterity')>=0)total-=Math.max(0,Math.min(dexCap,mod.dexterity));
   total-=m.conditions.dodge[k]+(shift?shift.dodge:0);
  }
  row['Stat'+k]=k=='cmd'||k.indexOf('ac')>=0?String(total):signed(total);
 }
 row.MaxHP=String(Math.max(1,m.maxHP+m.hpLevels*delta.constitution-5*c.drain));
 row.CL=Math.max(0,row.CL-c.drain);
 row.DC+=(delta[m.caster]||0)+Math.floor(row.CL/2)-Math.floor(base.CL/2);
 if(m.martialHeaders && m.martialHeaders.length){
  var best=m.practitioners[0];
  for(var j=1;j<m.practitioners.length;j++){
   var candidate=m.practitioners[j];
   if(mod[candidate]>mod[best])best=candidate;
  }
  var pm=mod[best],half=m.halfBAB;
  for(var j=0;j<m.martialHeaders.length;j++)
   row[m.martialHeaders[j]]='DC '+(10+half+pm)+'  (10 + '+half+' [BAB/2] '+(pm<0?'- ':'+ ')+Math.abs(pm)+' '+best.slice(0,3).toUpperCase()+')';
 }
 for(k in base.sphereStats){
  var stats=base.sphereStats[k],cl=Math.max(0,stats[0]-c.drain);
  var dc=stats[1]+(delta[m.caster]||0)+Math.floor(cl/2)-Math.floor(stats[0]/2);
  row[k]='CL '+cl+'   DC '+dc;
 }
 for(k in m.oracleDCs)row[k]='DC '+(m.oracleDCs[k]+delta.charisma);
 row.capacity=Math.max(0,m.capacity+(m.autoSP?delta[m.caster]||0:0));
 for(k in m.skills){
  var skill=m.skills[k];
  var ranks=Number(read('Ranks'+k.slice(5)));
  var bonus=skill[3]?3*(Number(ranks>0)-Number(skill[2]>0)):0;
  if(shift)bonus+=shift.skills[m.shift.skillNames[k]]||0;
  bonus+=c.skill(skill[0]);
  row[k]=skill[1]===null&&!ranks?'-':signed(skill[4]+ranks-skill[2]+bonus+(delta[skill[0]]||0));
 }
 for(k in m.weapons){
  var w=m.weapons[k],hit='Hit'+k,dmg='Damage'+k;
  if(row[hit]&&row[hit]!='-')row[hit]=signed(Number(row[hit])+(delta[w[0]]||0)+(shift?shift.ac:0)+attackPenalty(m,c,hit));
  if(shift&&shift.delta&&row[dmg]){
   row[dmg]=row[dmg].replace(/^[0-9]+d[0-9]+/,function(dice){
    var steps=m.shift.weaponDice[dice];
    return steps?steps[shift.size]:dice;
   });
  }
  a=w[1];
  var d=(a?Math.floor(mod[a]*w[2])-Math.floor((mod[a]-delta[a])*w[2]):0)+c.damage;
  if(d&&row[dmg]&&row[dmg]!='-'){
   var parts=row[dmg].match(/^([0-9]+d[0-9]+)([+-][0-9]+(?![0-9d]))?(.*)$/);
   if(parts){
    d+=Number(parts[2]||0);
    row[dmg]=parts[1]+(d?signed(d):'')+parts[3];
   }else row[dmg]=attackValue(dmg,row[dmg],d);
  }
 }
 if(shift)displayShift(m,row,shift,mod,c);
 if(c.noRun)row.Run='-';
 if(c.stop||c.half){
  for(k in row)if(/^(Speed|Unarmored|Fly|Swim|Climb|Burrow)$/.test(k)&&row[k]!='-')row[k]=c.speed(num(row[k]))+' ft';
 }
 return row;
}
function num(v){return Number(String(v).replace('/','').replace(' ft',''))||0}
function attackValue(key,base,bonus){
 if(!bonus||!base.trim())return base;
 if(/^[+-]?[0-9]+$/.test(base.trim())){
  var total=Number(base)+bonus;
  return total>0&&(key.indexOf('Hit')===0||base.charAt(0)==='+')?'+'+total:String(total);
 }
 return base+(bonus>0?'+':'')+bonus;
}
function offset(k,v,d){
 if(d===undefined||d==='')return v;
 var n=num(v)+Number(d);
 if(k==='MaxHP')return String(Math.max(1,n));
 if(k==='Speed')return n+' ft';
 return (n>0&&/^(Skill|Statinitiative|Statfortitude|Statreflex|Statwill|Statcmb)/.test(k)?'+':'')+n;
}
"""


def finish(data, nav, repo, cid, s, sequence, mobile):
    from app.ui.play_pdf import Preview, combat_state
    limit = sequence.maximum if prodigy_level(s.classes) else 0
    focus = s.martial_focus
    if (limit+1)*(focus.maximum+1) > 160:
        raise ValueError("Too many combat states for interactive export.")
    states, names, edge_states = {}, {}, {}
    for f in range(focus.maximum+1):
        for n in range(limit+1):
            # A saved active imbue must not leak into previews of other imbues.
            base_repo = Preview(repo, cid, f, n, "") if nav.edge_records else repo
            snap, attacks = combat_state(base_repo, cid, f, n)
            if nav.edge_records and n:
                edge_states[f"{f}:{n}"] = edge_values(repo, cid, f, n, nav.edge_records)
            row = {"CL": snap.casting.caster_level, "DC": snap.casting.save_dc, "sphereStats": {},
                   "Focus": f"Martial focus   {f} / {focus.maximum}"}
            if nav.fields:
                from app.services.character_calculations import CharacterCalculationService
                preview = Preview(repo, cid, f, n)
                moves = CharacterCalculationService(preview, cid, sequence_active=n>0, sequence_links=n).movement_results()
                row["Speed"] = f"{snap.base_speed} ft"
                row.update({k[:-6].title(): f"{v} ft" for k,v in moves.items() if k.endswith("_speed")})
                row["Unarmored"] = f"{moves['unrestricted_land']} ft"
            for a in attacks:
                key = str(a.record.id)
                names[key] = a.record.name
                row["Hit"+key] = f"{a.result.attack_bonus:+}"
                row["Damage"+key] = a.result.damage_display
            for key in nav.fields:
                if key in nav.sphere_headers:
                    stats = snap.sphere_statistics[nav.sphere_headers[key]]
                    row["sphereStats"][key] = [stats.caster_level, stats.save_dc]
                    row[key] = f"CL {stats.caster_level}   DC {stats.save_dc}"
                if key in nav.oracle_dcs:
                    row[key] = f"DC {nav.oracle_dcs[key]}"
                if key.startswith("Count"):
                    row[key] = f"Links {n}/{limit}"
                elif key.startswith("Link"):
                    row[key] = "X" if int(key.split("_")[1]) <= n else ""
                elif key.startswith(("Hit","Damage")):
                    row.setdefault(key, "" if "Blank" in key else "-")
            states[f"{f}:{n}"] = row
    hp = s.hit_points
    model = dict(name=s.summary.name, states=states, names=names, limit=limit, maximum=focus.maximum,
                 f=focus.current, n=min(sequence.current, limit) if sequence.active else 0,
                 health=dict(HP=str(hp.current), Temp=str(hp.temporary or ""), Nonlethal=str(hp.nonlethal or "")),
                 maxHP=s.displayed_hit_point_maximum)
    if nav.edge_records:
        model["edge"] = dict(key=EDGE, rows=nav.edge_rows, states=edge_states)
    if nav.imbues:
        from app.prodigy_content import SPHERE_IMBUES, imbue_numeric_value
        model.update(imbues=nav.imbues, selected=sequence.imbue_key if sequence.active else "",
                     effects={a.key:[imbue_numeric_value(a,n,prodigy_level(s.classes)) for n in range(limit+1)]
                              for a in SPHERE_IMBUES if a.key in nav.imbues})
    from app.rules import prodigy_inspired_sequence_bonus
    model.update(points=s.casting_profile.spell_points_current, capacity=s.casting.spell_points_maximum,
                 martialHeaders=[k for k in nav.fields if k.startswith("MartialDC")],
                 practitioners=s.practitioner_abilities, halfBAB=total_bab(s.classes)//2,
                 pools=nav.pools, oracleDCs=nav.oracle_dcs, headers=[k for k in nav.fields if k.startswith("Casting")],
                 bonuses=[prodigy_inspired_sequence_bonus(prodigy_level(s.classes),n,n>0) for n in range(limit+1)])
    model["health"].update(nav.entries)
    from app.rules import _active_armor_components
    from app.services.character_calculations import CharacterCalculationService
    calc=CharacterCalculationService(repo,cid)
    caps=[a.max_dex_bonus for a in _active_armor_components(calc.resolved_equipment())]
    caps.append(calc.encumbrance().maximum_dexterity)
    combat={}
    for key,result in s.combat.items():
        deps=[a for a in s.abilities if any(c.applied and c.source.lower().startswith(a+" modifier")
                                          for c in result.contributions)]
        if key=="initiative" and "wisdom" not in deps and any(c.applied and "Cunning Initiative" in c.source for c in result.contributions):
            deps.append("wisdom")
        combat[key]=[result.total,deps]
    model.update(scores={k:a.total for k,a in s.abilities.items()},skills=nav.skills,combat=combat,
                 conditions=model_data(nav,s),companions=list(nav.rest_fields.values()),
                 weapons={str(a.record.id):[a.record.ability,a.record.damage_ability,a.record.damage_multiplier,
                            a.record.attack_type.lower()=='ranged'] for a in s.attacks},
                 caster=s.casting_profile.casting_ability,autoSP=s.casting_profile.auto_spell_points,
                 dexCap=min((x for x in caps if x is not None),default=1000),
                 hpLevels=sum(c.level for c in s.classes) if hp.auto_calculate else 0)
    for state, row in states.items():
        for header in model["martialHeaders"]:
            row[header] = martial_dc_label(s)
        if nav.shift:
            row["inspired"] = model["bonuses"][int(state.partition(":")[2])]
        row.update({"Mod"+k:f"{a.ability_modifier:+}" for k,a in s.abilities.items()})
        row.update({"Stat"+k:str(a.total) if "ac" in k or k=="cmd" else f"{a.total:+}" for k,a in s.combat.items()})
        row.update({k:f"{v:+}" if v is not None else "-" for k,(_,v,*_) in nav.skills.items()})
        row["MaxHP"]=str(model["maxHP"])
        row["HealthDivider"]="/"
    model["manual"]=[k for k in nav.fields if k.startswith(("Skill","Stat","Speed","MaxHP"))]
    if nav.shift:
        model["shift"] = nav.shift
        nav.shift["skillNames"] = nav.skill_names
        nav.shift["photos"] = {name: i for i, name in enumerate(nav.art, 1)}
        nav.shift["photos"].setdefault("", 0)
        nav.shift["disabled"] = {str(a.record.id): a.record.name.lower() for a in s.attacks}
        from app.alteration import weapon_dice
        nav.shift["weaponDice"] = weapon_dice(nav.shift, states.values())
        nav.shift["continuations"] = [k for k in nav.fields if k.startswith("BodyPage")]
        default = {"BodyBadge": "Original", "BodySize": s.details.size, "BodyQuick": "Natural attacks and special actions",
                   "BodyForm": "Original   /   " + s.details.size, "BodyMove": states[f"{model['f']}:{model['n']}"]["Speed"],
                   "BodyAC": "Natural +" + str(nav.shift["natural"]), "BodyTraits": "Select traits below"}
        default.update({f"BodyStrike{i}": "" for i in range(8)})
        default.update(dict.fromkeys(nav.shift["continuations"], default["BodyTraits"]))
        default.update({k:v["label"] for k,v in nav.shift["options"].items()})
        model["shiftInitial"] = default
    return phone(data, nav, model) if mobile else forms(data, nav, model)


def initial_values(model):
    """Render saved conditions using the same logic as subsequent selections."""
    state = model["states"][f"{model['f']}:{model['n']}"]
    slots = model["conditions"]["slots"]
    initial = {**state, **model["health"], **slots, **model.get("shiftInitial", {})}
    if model.get("selected") == EDGE and "edge" in model:
        initial.update(model["edge"]["states"].get(f"{model['f']}:{model['n']}", {}))
    initial["ClearConditions"] = ""
    initial["Rest"] = ""
    initial.update({f"Cue{i}": "" for i in range(len(slots))})
    if any(v != "None" for v in slots.values()):
        from PySide6.QtQml import QJSEngine
        engine = QJSEngine()
        engine.globalObject().setProperty("payload", json.dumps(model))
        result = engine.evaluate(ABILITY_JS + """
            var m=JSON.parse(payload),values=m.conditions.slots,c=conditionEffects(m,values);
            var row=adjusted(m,attackState(m,m.f,m.n,m.selected),function(k){return m.health[k]},null,c);
            conditionCues(m,row,values,c);
            JSON.stringify(row)
        """)
        if result.isError():
            raise ValueError(result.toString())
        initial.update(json.loads(result.toString()))
        if model.get("shift"):
            initial["BodyMove"] = initial["Speed"]
    return initial


def hidden_attack_fields(model, initial):
    return {key for attack, keys in model.get("edge", {}).get("rows", {}).items()
            if initial["Hit"+attack] == "-" for key in keys}


def marker_art(key, active):
    """Draw the PDF control in a 16-unit square without relying on glyphs."""
    blue = ".145 .349 .537"
    teal = ".067 .408 .392"
    ink = ".078 .18 .22"
    circle = "8 1.4 m 11.65 1.4 14.6 4.35 14.6 8 c 14.6 11.65 11.65 14.6 8 14.6 c 4.35 14.6 1.4 11.65 1.4 8 c 1.4 4.35 4.35 1.4 8 1.4 c h"
    if key.startswith("SP"):
        dot = f"q .72 0 0 .72 2.24 2.24 cm {blue} rg {circle} f Q" if active else ""
        return f"1 g 0 0 16 16 re f {blue} RG 1.3 w {circle} B {dot}"
    if key.startswith("Pool"):
        return f"{blue} RG {blue if active else '1 1 1'} rg 1 1 14 14 re B"
    box = "3 1 m 13 1 l 15 1 15 3 v 15 13 l 15 15 13 15 v 3 15 l 1 15 1 13 v 1 3 l 1 1 3 1 v h"
    mark = "8 13 m 13 8 l 8 3 l 3 8 l h f" if key.startswith("Link") else "2 w 1 J 1 j 4 8 m 7 5 l 12 11 l S"
    fill = "1 .812 .502" if active else "1 1 1"
    return f"{teal} RG {fill} rg {box} B {ink} rg {ink} RG " + (mark if active else "")


def forms(data, nav, model):
    from pypdf import PdfWriter
    from pypdf.generic import (ArrayObject, DictionaryObject, NameObject, NumberObject,
                               TextStringObject, RectangleObject, DecodedStreamObject)
    def obj(**kwargs):
        return DictionaryObject({NameObject("/"+k): v for k,v in kwargs.items()})

    N, T, I = NameObject, TextStringObject, NumberObject
    pdf = PdfWriter(clone_from=BytesIO(data))
    add = pdf._add_object
    font = add(obj(Type=N("/Font"), Subtype=N("/Type1"), BaseFont=N("/Helvetica-Bold")))
    regular = add(obj(Type=N("/Font"), Subtype=N("/Type1"), BaseFont=N("/Helvetica"),Encoding=N("/WinAnsiEncoding")))
    resources = obj(Font=obj(Helv=font,Body=regular))
    fields = ArrayObject()
    pdf.root_object[N("/AcroForm")] = add(obj(Fields=fields, DR=resources, DA=T("/Helv 11 Tf 0 g")))
    f = model["f"]
    initial = initial_values(model)
    hidden = hidden_attack_fields(model, initial)
    selected = model.get("selected", "")
    labels = model.get("imbues", {})
    points = model["points"]
    for k in model["headers"]:
        initial[k]=f"CL {initial['CL']}    SP {points}/{model['capacity']}    DC {initial['DC']}"
    for k,(label,current,maximum) in model["pools"].items():
        initial[k]=f"{label} {current}/{maximum}"
        for j in range(1,maximum+1):
            initial[f"{k}_{j}"]="X" if j<=current else "O"
    initial.update(Points=f"Spell points {points}/{model['capacity']}", Selected=labels.get(selected, "-"))
    for key in nav.fields:
        if key.startswith("SP"):
            initial[key] = "X" if int(key[2:]) <= points else "O"
        elif key.startswith("Imbue:"):
            initial[key] = "X" if key[6:] == selected else ""
    count = next((k for k in nav.fields if k.startswith("Count")), "Count1")
    script = """
(function(doc){
if(doc.sheetUpdating)return;
doc.sheetUpdating=true;
try{
var m=%s, k=event.target.name;
function field(a){return doc.getField(a);}
function number(a){var b=field(a);return b?Number(b.buttonGetCaption().match(/[0-9]+/)[0]):0;}
var f=number("Focus"),n=number(%s),sp=number("Points"),selected="";
if(/^(Score|Ranks)/.test(k)&&!/^[0-9]+$/.test(event.value)){event.rc=false;return;}
if(/^(HP$|CurrentLife)/.test(k)&&!/^[-]?[0-9]+$/.test(event.value)){event.rc=false;return;}
if(/^(MaxHP$|MaximumLife)/.test(k)&&(!/^[0-9]+$/.test(event.value)||Number(event.value)<1)){event.rc=false;return;}
for(var id in m.imbues){
 var box=field("Imbue:"+id);
 if(box && box.isBoxChecked(0))selected=id;
}
if(k=="Focus") f=(f+1)%%(m.maximum+1);
if(k.indexOf("Link")==0){var i=Number(k.split("_")[1]);n=i==n?n-1:i;}
if(k.indexOf("Count")==0)n=0;
function setPoint(i,current){return i<=current?i-1:i;}
if(k.indexOf("SP")==0)sp=setPoint(Number(k.slice(2)),sp);
if(k=="Points"){
 var v=app.response("Remaining spell points","Spell points",String(sp));
 if(v===null||!/^[0-9]+$/.test(v))return;
 sp=Number(v);
}
if(k.indexOf("Imbue:")==0){
 if(!field(k).isBoxChecked(0)){selected="";n=0;}
 else if(m.limit){selected=k.slice(6);n=n||1;}
}
var rest=k=="Rest";
if(rest){f=m.maximum;n=0;}
if(!n)selected="";
var values={};
for(var key in m.conditions.slots){
 if(rest||k=="ClearConditions")field(key).value="None";
 values[key]=k==key?event.value:field(key).valueAsString;
}
var c=conditionEffects(m,values);
var base=attackState(m,f,n,selected), shift=null;
showAttacks(m,base,function(key,on){field(key).display=on?0:1;});
if(m.shift){
 var on={};
 for(var key in m.shift.options)on[key]=!rest&&field(key).buttonGetCaption().indexOf("ON   ")===0;
 shift=shiftState(m,base,on,k,c.drain);
 for(var id in m.shift.photos){
  var idx=m.shift.photos[id];
  if(idx)field("Photo"+idx).display=idx==shift.photo?0:1;
 }
 for(var id in m.shift.disabled){
  var cover=field("Meld"+id);
  if(cover)cover.display=hideAttack(m,shift,id)?0:1;
 }
}
if(k.indexOf("Score")==0&&Number(event.value)!=Number(field(k).valueAsString))
 field("Adjust"+k).value=scoreInput(shift,c,k.slice(5),event.value);
var row=adjusted(m,base,function(key){
 if(key.indexOf("Score")==0)return field("Adjust"+key).valueAsString;
 return k==key?event.value:field(key).valueAsString;
},shift,c);
if(k.indexOf("Score")==0)event.value=row[k];
for(var a in row){
 if(!/^(Hit|Damage)/.test(a))continue;
 var saved=field("Adjust"+a);
 if(!saved)continue;
 if(a==k&&String(event.value)!=field(a).valueAsString)saved.value=event.value;
 if(saved.valueAsString!=="")row[a]=attackValue(a,saved.valueAsString,m.bonuses[n]+attackPenalty(m,c,a));
 if(a==k)event.value=row[a];
}
for(var j=0;j<m.manual.length;j++){
 var key=m.manual[j],off=field("Adjust"+key);
 if(key==k)off.value=event.value===""?"":String(num(event.value)-num(row[key]));
 row[key]=offset(key,row[key],off.valueAsString);
 if(key==k)event.value=row[key];
}
conditionCues(m,row,values,c);
if(rest){
 sp=row.capacity;
 recover(m,row.MaxHP,function(key){return field(key).valueAsString},
  function(key,v){if(key=="HP")field("AdjustHP").value=v;else row[key]=v},
  function(key,max){
   row[key]=m.pools[key][0]+" "+max+"/"+max;
   for(var i=1;i<=max;i++)row[key+"_"+i]="X";
  });
}
if(k=="HP")field("AdjustHP").value=num(event.value)+5*c.drain;
var hp=num(field("AdjustHP").valueAsString)-5*c.drain;
row.HP=String(hp);
for(var j=0;j<40;j++)field("Heart"+j).display=j<Math.round(40*hp/num(row.MaxHP))?0:1;
var slots=m.capacity;m.capacity=row.capacity;sp=Math.min(sp,m.capacity);
if(field("FocusMark"))field("FocusMark").display=f?0:1;
if(field("Focus"))field("Focus").fillColor=f?["RGB",0.12,0.33,0.56]:["RGB",0.65,0.16,0.2];
for(var h=0;h<m.headers.length;h++)row[m.headers[h]]="CL "+row.CL+"    SP "+sp+"/"+m.capacity+"    DC "+row.DC;
if(k.indexOf("Pool")==0){
 var parts=k.split("_"),pool=parts[0],info=m.pools[pool];
 var current=Number(field(pool).valueAsString.match(/([0-9]+)\\//)[1]);
 current=setPoint(Number(parts[1]),current);
 row[pool]=info[0]+" "+current+"/"+info[2];
 for(var j=1;j<=info[2];j++)row[pool+"_"+j]=j<=current?"X":"O";
}
row.Points="Spell points "+sp+"/"+m.capacity;
for(var j=1;j<=slots;j++)row["SP"+j]=j<=sp?"X":j<=m.capacity?"O":"-";
for(var id in m.imbues)row["Imbue:"+id]=selected==id?"X":"";
row.Selected=m.imbues[selected]||"-";
if(selected=="warp_step_between"||selected=="nature_tunnel")row.Selected+=" / "+m.effects[selected][n]+" ft";
for(var a in row){
 var b=field(a);if(!b||a==k&&event.name=="Validate")continue;
 if(b.type!="button"&&String(b.valueAsString)==String(row[a]))continue;
 if(b.type=="checkbox")b.checkThisBox(0,row[a]=="X");
 else if(b.type=="button")b.buttonSetCaption(String(row[a]));else b.value=String(row[a]);
}
for(var i=0;i<%d;i++)field("Gate"+i).display=f?1:0;
}finally{doc.sheetUpdating=false;}
})(this);
""" % (json.dumps({**model,"imbues":labels}), json.dumps(count),len(nav.gates))
    from app.ui.alteration_runtime import SHIFT_JS
    action = add(obj(S=N("/JavaScript"), JS=T((SHIFT_JS if nav.shift else "")+ABILITY_JS+script)))
    page,x,y,w,h=nav.heart
    bounds=RectangleObject((*nav.point(x,y+h),*nav.point(x+w,y)))
    for j in range(40):
        band=DecodedStreamObject()
        band[N("/Subtype")]=N("/Form")
        band[N("/BBox")]=RectangleObject((0,0,80,54))
        band.set_data((f"0 {2+j*1.25} 80 1.6 re W n {0.64+j*.006} 0.16 0.25 rg "
                       "40 2 m -38 35 16 67 40 44 c 64 67 118 35 40 2 c f").encode())
        visible=j<round(40*int(initial["HP"])/max(1,model["maxHP"]))
        ref=add(obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T(f"Heart{j}"),
                    Rect=bounds,F=I(4 if visible else 2),Ff=I(1),AP=obj(N=add(band)),P=pdf.pages[page].indirect_reference))
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"),ArrayObject()).append(ref)
    attack_fields = [key for key in nav.fields if key.startswith(("Hit","Damage"))]
    scores = ["Score"+key for key in model["scores"]] + ["HP"]
    for key in model["manual"] + attack_fields + scores:
        empty=DecodedStreamObject()
        empty[N("/Subtype")]=N("/Form")
        empty[N("/BBox")]=RectangleObject((0,0,1,1))
        empty.set_data(b"q Q")
        ref=add(obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T("Adjust"+key),
                    Rect=RectangleObject((0,0,1,1)),F=I(2),V=T(str(model["health"][key]) if key in scores else ""),AP=obj(N=add(empty)),P=pdf.pages[page].indirect_reference))
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"),ArrayObject()).append(ref)
    for key,(page,x,y,w,h) in nav.fields.items():
        rect = RectangleObject((*nav.point(x,y+h), *nav.point(x+w,y)))
        value = str(initial[key])
        editable = key in model["health"] or key in model["manual"] or key in attack_fields
        dark = key.startswith(("HP","MaxHP","Hit","Focus","Link","Casting","MartialDC","Stat","Mod","Score")) and key not in ("Stattouch_ac","Statflat_footed_ac")
        bg = "0.58 0.21 0.28" if key=="HP" else "0.06 0.34 0.34" if dark else "0.96 0.94 0.89"
        if key=="MaxHP":
            bg="0.58 0.21 0.28"
        if key=="Focus":
            bg="0.12 0.33 0.56" if f else "0.65 0.16 0.2"
        size = min(17 if key.startswith(("Stat","Speed","Score","Mod","HP")) else 12, h*.8, (w-2)/(.61*max(1,len(value))))
        if key.startswith(("Casting","MartialDC","SphereStats")):
            size = min(size, 10)
        body = key.startswith(("Item","Attack"))
        left = key.startswith("Detail_") or (body and key.endswith("_0"))
        if body:
            size=min(size,11)
        elif left:
            size=min(size,10)
        if key.startswith(("Vital_","Badge_","MaximumLife","CurrentLife","MaxHP","HealthDivider")):
            size=min(16,(w-4)/(.6*max(1,len(value))))
        if key=="HealthDivider":
            size,dark=13,True
        dark = dark or key.startswith("Badge_")
        face = "Body" if body else "Helv"
        ink = "0.09 0.18 0.21 rg" if body else f"{int(bool(dark))} g"
        da = f"/{face} {size:.2f} Tf {ink}"
        if key.startswith(("Body","Shift")):
            size = 10
            da = f"/Helv {size} Tf 0.08 0.25 0.32 rg"
        if key.startswith(("Condition","Cue")):
            size = 9 if key.startswith("Condition") else 7.6
            da = f"/{'Helv' if size==9 else 'Body'} {size} Tf 0.30 0.13 0.18 rg"
            left = True
        stream = DecodedStreamObject()
        stream[N("/Resources")] = resources
        stream[N("/Subtype")] = N("/Form")
        stream[N("/BBox")] = RectangleObject((0,0,w,h))
        line = f"0.3 G 1 1 m {w-1} 1 l S" if key.startswith(("Training","PetNote")) else ""
        fill=f"{bg} rg 0 0 {w} {h} re f" if key.startswith(("Focus","Pool","Link","Points","SP","Count","Imbue","Selected")) else ""
        pos = 1 if left else max(1,(w-len(value)*size*.55)/2)
        if body and key.startswith("Item") and key.endswith(("_2","_3","_4")):
            # Helvetica tabular digits, punctuation and spaces have different advances.
            advance = sum(.278 if c in " .," else .556 for c in value)
            pos = max(1,(w-advance*size)/2)
        if key=="Focus":
            pos=39
        stream.set_data((f"{fill} {line} BT {da} {pos} {(h-size*.7)/2} Td "
                         f"<{value.encode('cp1252','replace').hex()}> Tj ET").encode())
        field = obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T(key),V=T(value),
                    Rect=rect, F=I(2 if key in hidden else 4), Ff=I(0 if editable else 1), Q=I(0 if left else 1), DA=T(da),
                    MK=obj(),
                    AP=obj(N=add(stream)), P=pdf.pages[page].indirect_reference)
        if key.startswith(("Score","Ranks","HP","CurrentLife","MaximumLife")) or key in model["manual"] or key in attack_fields:
            field[N("/AA")]=obj(V=action)
        if key in ("ClearConditions","Rest"):
            field.update(obj(FT=N("/Btn"), Ff=I(1<<16), A=action, TU=T("Full rest" if key=="Rest" else "Clear all conditions")))
            del field[N("/V")]
        elif key in model["conditions"]["slots"]:
            field.update(obj(FT=N("/Ch"), Ff=I((1<<17)|(1<<26)), AA=obj(V=action),
                             TU=T("Condition " + str(int(key[9:])+1)), DV=T(value),
                             Opt=ArrayObject([T("None"), *map(T,model["conditions"]["cues"])])))
        elif key.startswith(("Link","SP","Imbue:")) or (key.startswith("Pool") and "_" in key):
            appearances=obj()
            for state in ("Off","Yes"):
                icon=DecodedStreamObject()
                icon[N("/Subtype")]=N("/Form")
                icon[N("/BBox")]=RectangleObject((0,0,16,16))
                icon.set_data(marker_art(key,state=="Yes").encode())
                appearances[N("/"+state)]=add(icon)
            field[N("/AP")]=obj(N=appearances)
            field[N("/FT")]=N("/Btn")
            field[N("/Ff")]=I(0)
            field[N("/V")]=field[N("/AS")]=N("/Yes" if value=="X" else "/Off")
            field[N("/A")]=action
        elif key.startswith(("Focus","Count","Points","Shift")):
            field[N("/A")] = action
            field[N("/FT")] = N("/Btn")
            field[N("/Ff")] = I(65536)
            field[N("/MK")][N("/CA")] = T(value)
            del field[N("/V")]
        ref = add(field)
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"), ArrayObject()).append(ref)
        if key=="Focus":
            symbol=DecodedStreamObject()
            symbol[N("/Subtype")]=N("/Form")
            symbol[N("/BBox")]=RectangleObject((0,0,16,16))
            symbol.set_data(b"1 G 1.5 w 8 1 m 12 1 15 4 15 8 c 15 12 12 15 8 15 c 4 15 1 12 1 8 c 1 4 4 1 8 1 c S 1 g 8 12 m 12 8 l 8 4 l 4 8 l h f")
            marker=add(obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T("FocusMark"),
                           Rect=RectangleObject((*nav.point(x+11,y+22),*nav.point(x+25,y+8))),
                           F=I(4 if f else 2),Ff=I(1),AP=obj(N=add(symbol)),P=pdf.pages[page].indirect_reference))
            fields.append(marker)
            pdf.pages[page]["/Annots"].append(marker)
    for index,(page,x,y,w,h) in enumerate(nav.gates):
        shade = DecodedStreamObject()
        shade[N("/Subtype")] = N("/Form")
        shade[N("/BBox")] = RectangleObject((0,0,w,h))
        from pypdf.generic import FloatObject
        shade[N("/Resources")] = obj(ExtGState=obj(Fade=obj(ca=FloatObject(.58))))
        shade.set_data(f"/Fade gs 0.78 g 0 0 {w} {h} re f".encode())
        ref = add(obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T(f"Gate{index}"),
                      Rect=RectangleObject((*nav.point(x,y+h),*nav.point(x+w,y))),
                      F=I(2 if f else 4), Ff=I(1), AP=obj(N=add(shade)), P=pdf.pages[page].indirect_reference))
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"), ArrayObject()).append(ref)
    if nav.shift:
        from app.ui.alteration_export import pdf_overlays
        pdf_overlays(pdf, nav, fields)
    out = BytesIO()
    pdf.write(out)
    return out.getvalue()

def range_mentions(text):
    """Keep range changes and lists, but not sizes or phrases like 'as long as'."""
    import re
    word = r"(?:close|medium|long)"
    for match in re.finditer(r"\b" + word + r"\b", text, re.I):
        before = text[max(0, match.start()-65):match.start()].lower()
        after = text[match.end():match.end()+42].lower()
        if (re.match(r"[\s-]+ranges?\b", after)
                or re.search(r"\brange\b[^.!?;:]{0,40}\b(?:to|of|from|is|or|instead of)\s*$|\brange\s*[:/]?\s*$", before)
                or re.search(r"\b(?:within|up to)\s*$", before) and re.match(r"[.,;)]", after)
                or re.match(r"\s*(?:to|/|,|or)\s*" + word + r"\b", after)
                or re.search(word + r"\s*(?:to|/|,|or)\s*$", before)):
            yield match


def page_art(data, nav):
    """Render a page once for HTML, keeping its form controls in PDF coordinates."""
    from PySide6.QtCore import QBuffer, QIODevice, QSize
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtGui import QImage, QPainter

    source = QBuffer()
    source.setData(data)
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    doc = QPdfDocument()
    doc.load(source)
    for i in range(doc.pageCount()):
        size = doc.pagePointSize(i)
        width, height = size.width(), size.height()

        def region(x,y,w,h):
            l,t = nav.point(x,y)
            r,b = nav.point(x+w,y+h)
            return (f'left:{100*l/width}%;top:{100*(1-t/height)}%;'
                    f'width:{100*(r-l)/width}%;height:{100*(t-b)/height}%')

        canvas = QImage(QSize(900,1274), QImage.Format.Format_RGB32)
        canvas.fill(0xffffff)
        painter = QPainter(canvas)
        painter.drawImage(0,0,doc.render(i,canvas.size()))
        painter.end()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        canvas.save(buf,"PNG")
        png = base64.b64encode(bytes(buf.data())).decode()
        yield doc, i, region, (f'<section id="p{i}"><img width="900" height="1274" alt="Sheet page {i+1}" loading="lazy" src="data:image/png;base64,{png}">')


def phone(data, nav, model):
    from html import escape
    from app.ui.alteration_export import PORTRAIT
    from app.ui.alteration_runtime import SHIFT_JS
    initial = initial_values(model)
    hidden = hidden_attack_fields(model, initial)
    initial["Points"] = f"Spell points {model['points']}/{model['capacity']}"
    initial["Selected"] = model.get("imbues",{}).get(model.get("selected"),"—")
    for k in model["headers"]:
        initial[k]=f"CL {initial['CL']}   SP {model['points']}/{model['capacity']}   DC {initial['DC']}"
    for k,(label,current,maximum) in model["pools"].items():
        initial[k]=f"{label} {current}/{maximum}"
        for j in range(1,maximum+1):
            initial[f"{k}_{j}"]="●" if j<=current else ""
    for k in nav.fields:
        if k.startswith("SP"):
            initial[k]="●" if int(k[2:])<=model["points"] else ""
        if k.startswith("Imbue:"):
            initial[k]="✓" if k[6:]==model.get("selected") else ""
        if k.startswith("Link"):
            initial[k]="◆" if initial[k] else ""
    import hashlib
    from PySide6.QtCore import QBuffer, QIODevice
    parts = []
    for doc, i, region, art in page_art(data, nav):
        parts.append(art)
        if i in nav.returns:
            size = doc.pagePointSize(i)
            width, height = size.width(), size.height()
            parts.append(f'<button class="return" style="{region(0,746,160,29)}">‹ Back to sheet</button>')
            text = doc.getAllText(i).text()
            for match in range_mentions(text):
                offset = len(text[:match.start()].encode("utf-16-le")) // 2
                selection = doc.getSelectionAtIndex(i, offset, len(match[0]))
                rect = selection.boundingRectangle()
                if selection.text() != match[0] or rect.isEmpty():
                    continue
                area = (f"left:{100*rect.x()/width}%;top:{100*rect.y()/height}%;"
                        f"width:{100*rect.width()/width}%;height:{100*rect.height()/height}%")
                parts.append(f'<a href="#magic-ranges" class="range-jump" aria-label="{match[0]} range" style="{area}"></a>')
        if nav.shift:
            if not i:
                for name, image in nav.art.items():
                    if not name:
                        continue
                    buf = QBuffer()
                    buf.open(QIODevice.OpenModeFlag.WriteOnly)
                    image.save(buf, "PNG")
                    encoded = bytes(buf.data().toBase64()).decode("ascii")
                    parts.append(f'<img class="form-art" alt="{escape(nav.shift["custom"].get(name, {}).get("name", name))}" data-photo="{nav.shift["photos"][name]}" '
                                 f'style="{region(*PORTRAIT)}" hidden src="data:image/png;base64,{encoded}">')
            for page,x,y,w,h,ident in nav.attack_areas:
                if page == i:
                    parts.append(f'<span data-meld="{ident}" style="{region(x,y,w,h)}" hidden></span>')
        for page,x,y,w,h in nav.gates:
            if page == i:
                parts.append(f'<span class="gate" style="{region(x,y,w,h)}"></span>')
        if i==nav.heart[0]:
            parts.append(f'<svg id="heart" viewBox="0 0 80 54" style="{region(*nav.heart[1:])}"><defs><linearGradient id="ruby" x2="0" y2="1"><stop stop-color="#f35464"/><stop offset="1" stop-color="#941b39"/></linearGradient></defs><path fill="url(#ruby)" d="M40 52 C-38 19 16 -13 40 10 C64 -13 118 19 40 52"/></svg>')
        for key,page,x,y,w,h in nav.sources:
            if page == i and key in nav.targets:
                target, top = nav.targets[key]
                anchor = f'r{target}-{int(top)}'
                parts.append(f'<a href="#{anchor}" style="{region(x,y,w,h)}"></a>')
        for target,top in set(nav.targets.values()):
            if target == i:
                parts.append(f'<span id="r{i}-{int(top)}" style="{region(0,top,1,1)}"></span>')
        for key,(page,x,y,w,h) in nav.fields.items():
            if page == i:
                value = escape(str(initial.get(key,"")))
                if key == "Rest":
                    parts.append(f'<button id="rest" aria-label="Full rest" style="{region(x,y,w,h)}"></button>')
                    continue
                if key == "ClearConditions":
                    parts.append(f'<button id="clearConditions" title="Clear all conditions" '
                                 f'aria-label="Clear all conditions" style="{region(x,y,w,h)}"></button>')
                    continue
                if key in model["conditions"]["slots"]:
                    options = "".join(f'<option{" selected" if v==value else ""}>{v}</option>'
                                      for v in ["None", *model["conditions"]["cues"]])
                    parts.append(f'<select aria-label="Condition {int(key[9:])+1}" data-key="{key}" '
                                 f'style="{region(x,y,w,h)}">{options}</select>')
                    continue
                tag = "input" if key in model["health"] or key in model["manual"] or key.startswith(("Hit","Damage")) else "button" if key.startswith(("Focus","Link","SP","Points","Count","Imbue","Pool","Shift")) else "output"
                end = f' value="{value}">' if tag=="input" else f'>{value}</{tag}>'
                active = model["f"] if key=="Focus" else key.startswith(("SP","Link","Imbue:","Pool")) and value in ("●","✓","◆")
                visibility = " hidden" if key in hidden else ""
                parts.append(f'<{tag} aria-label="{escape(key)}" data-key="{escape(key)}"{visibility} class="{"on" if active else ""}" style="{region(x,y,w,h)}"{end}')
        parts.append('</section>')
    if nav.returns:
        cl = int(initial["CL"])
        parts.append(f"""<article id="magic-ranges">
        <button class="range-back">‹ Back to reference</button>
        <h2>Magic ranges</h2>
        <p>Maximum distance from the caster. Use the effect’s own caster level if it differs from the sheet’s current CL.</p>
        <label>Caster level <input id="range-level" type="number" min="0" placeholder="{cl}"></label>
        <p><b>Close</b><output>{25+5*(cl//2)} ft</output>25 ft + 5 ft per two full caster levels</p>
        <p><b>Medium</b><output>{100+10*cl} ft</output>100 ft + 10 ft per caster level</p>
        <p><b>Long</b><output>{400+40*cl} ft</output>400 ft + 40 ft per caster level</p></article>""")
    model["id"] = hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest()[:20]
    before, after = TEMPLATE.split("@pages", 1)
    script = after.replace("@abilities", (SHIFT_JS if nav.shift else "") + ABILITY_JS)
    return (before + "".join(parts) + script.replace("@model", json.dumps(model).replace("<", r"\u003c"))).encode()


TEMPLATE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Field sheet</title>
<style>
body{margin:auto;max-width:860px;background:#142e38;color:#142e38;font:16px system-ui}
section{position:relative;margin-bottom:10px;container-type:inline-size;isolation:isolate}
img{display:block;width:100%;height:auto}
section .form-art{position:absolute}
section [hidden]{display:none!important}
section [data-meld]{background:#d6d6d6be;z-index:4}
section button[data-key^=Shift]{background:transparent;color:#174553;font-size:1.75cqw}
section button[data-key^=Shift].on{color:white;background:#14665f}
section output[data-key^=Body]{font-size:1.65cqw;overflow:hidden}
button,input,output{box-sizing:border-box;font:bold 16px system-ui;border:0;text-align:center;padding:0;
color:inherit;background:#f6f2e8;border-radius:0;appearance:none}
button{cursor:pointer;touch-action:manipulation}
section>*:not(img){position:absolute;font-size:1.75cqw;display:grid;place-items:center;white-space:nowrap}
section a{z-index:1}section button,section input{z-index:2}
section input{border-bottom:1px solid #142e38}
section input:focus{font-size:16px;min-width:60px;min-height:32px;z-index:5;outline:2px solid #c68130}
section [data-key=HP]{background:#943747;color:white;border:0;font-size:2.2cqw}
section [data-key=Speed]{background:#142e38;color:white;font-size:2.35cqw}
[data-key^=Hit],[data-key=Focus],[data-key^=Count]{background:#116864;color:white}
[data-key^=Damage]{background:#f8eadd}
[data-key^=Link].on{background:#ffcf80;color:#142e38}
[data-key=Focus]{background:#aa2835;color:white}
[data-key^=Stat],[data-key^=Mod]{background:#142e38;color:white}
[data-key=MaxHP]{background:#943747;color:white}
[data-key=Focus].on,[data-key^=Pool].on{background:#20558e;color:white}
section output[data-key^=Casting],section output[data-key^=MartialDC]{background:transparent;color:white;font:700 1.74cqw/1 "Segoe UI",sans-serif;white-space:pre}
section output[data-key^=SphereStats]{color:#285882;font-size:1.74cqw;white-space:pre}
[data-key^=Pool]{border:1px solid #20558e;font-size:1.55cqw}
section input{min-width:0;font-size:1.55cqw}
section select[data-key]{display:block;border:0;border-radius:0;padding:0 0 0 .4cqw;background:#f2e3dd;color:#56263a;font:bold 1.65cqw system-ui;cursor:pointer}
section select[data-key].on{background:#723648;color:white}
#clearConditions{background:transparent;border-radius:5px}
#clearConditions:hover,#clearConditions:focus-visible{outline:2px solid #ebba75}
#clearConditions:active{background:#72364844}
#rest{background:transparent}
#rest:hover,#rest:focus-visible{outline:2px solid white}
#rest:active{background:#72364844}
section output[data-key^=Cue]{font:1.29cqw system-ui;color:#56263a;overflow:hidden}
section input[data-key^=Item]{font:400 1.84cqw "Segoe UI",sans-serif}
section input[data-key^=Item][data-key$="_0"]{text-align:left}
section input[data-key^=Attack][data-key$="_0"]{text-align:left;font:500 1.48cqw "Segoe UI",sans-serif}
section input[data-key^=Gear],section input[data-key^=Training],section input[data-key^=PetNote]{text-align:left}
[data-key^=Link],[data-key^=Imbue],[data-key^=SP]{background:white;border:1px solid #116864;border-radius:15%}
[data-key^=SP]{border-radius:50%;border-color:#255989}
[data-key^=SP].on{background:#255989;box-shadow:inset 0 0 0 1px white}
[data-key^=Imbue].on{background:#ffcf80}
section button[data-key^=Link]{font-size:0;line-height:0}
section button[data-key^=Link].on::after{content:"";position:absolute;inset:26%;background:#142e38;transform:rotate(45deg)}
section input[data-key^=Skill],section input[data-key^=Ranks]{font-size:1.55cqw;line-height:1}
.gate{pointer-events:none;z-index:3}
.spent .gate{backdrop-filter:grayscale(1);-webkit-backdrop-filter:grayscale(1);background:#ddd9}

section input,section output:not([data-key^=Casting]):not([data-key=Selected]){background:transparent!important;border:none}
section [data-key^=Score],section [data-key^=Mod],section [data-key^=Stat],section [data-key=HP]{color:white;font-size:2.25cqw}
section [data-key=Speed],section [data-key=Stattouch_ac],section [data-key=Statflat_footed_ac]{color:#145658;font-size:2.55cqw}
section input:hover{outline:1px solid #c68130}
section input:focus{background:white!important;color:#142e38!important;font-size:16px}
#heart{transition:clip-path .22s ease;pointer-events:none}
section input[data-key^="Detail_"]{display:block;place-items:normal;text-align:left;font-size:1.78cqw;font-weight:500}
section input[data-key^=Badge_]{color:white;font-size:2.8cqw}
section input[data-key^=Vital_],section input[data-key^=CurrentLife],section input[data-key^=MaximumLife],section input[data-key=MaxHP]{font-size:2.35cqw}
section output[data-key=HealthDivider]{color:white;pointer-events:none;font-size:2.2cqw;user-select:none}
section input[data-key^=PetStat_]{font-size:1.93cqw}
section input:focus{color:#142e38!important;font-size:16px!important}
aside{background:#ffdfaa;padding:12px;font:14px system-ui}

body:not(.ready) section{pointer-events:none}
body.ready aside{display:none}
.range-jump{background:#0b8caa21;outline:1px solid transparent;border-bottom:2px solid #08788c;cursor:pointer}
.range-jump:hover,.range-jump:focus-visible{background:#ffbb4544;outline-color:#08788c}
#magic-ranges{background:white;padding:5%;min-height:96vh;box-sizing:border-box}
#magic-ranges p{padding:1em;background:#eff4f1;line-height:1.55}
#magic-ranges b{display:block;color:#14665f}
#magic-ranges output,.range-back{float:right;padding:.4em .8em;color:white;background:#14665f}
#magic-ranges p{display:flow-root}
#range-level{width:5em;padding:.5em}
</style>
<aside>Read-only preview. For interactive play, share this file to a local HTML viewer with JavaScript enabled.</aside>
@pages
<script>
@abilities
const m=@model;
let f=m.f,n=m.n,health={...m.health},sp=m.points,imbue=m.selected,originY=0,checked={},values={...m.conditions.slots};
try{
 const saved=JSON.parse(localStorage.getItem(m.id));
 if(saved && m.states[saved.f+':'+saved.n])({f,n,health,sp,imbue,checked={},values={...m.conditions.slots}}=saved);
}catch{}
document.title=m.name;
let rangeOrigin=0;
document.querySelectorAll('a').forEach(a=>a.onclick=()=>{if(a.hash==='#magic-ranges')rangeOrigin=scrollY;else originY=scrollY});
document.querySelectorAll('.range-back').forEach(b=>b.onclick=()=>scrollTo(0,rangeOrigin));
function ranges(cl){
 document.querySelectorAll('#range-level').forEach(input=>{
  input.placeholder=cl;
  input.oninput=()=>{
   const level=Math.max(0,Math.floor(input.value||cl));
   const feet=[25+5*Math.floor(level/2),100+10*level,400+40*level];
   document.querySelectorAll('#magic-ranges output').forEach((el,i)=>el.textContent=feet[i]+' ft');
  };
  input.oninput();
 });
}
document.querySelectorAll('.return').forEach(b=>b.onclick=()=>scrollTo(0,originY));

function save(){
 try{localStorage.setItem(m.id,JSON.stringify({f,n,health,sp,imbue,checked,values}))}catch{}
}
function draw(clicked){
 const c=conditionEffects(m,values);
 const base=attackState(m,f,n,imbue),shift=m.shift&&shiftState(m,base,checked,clicked,c.drain);
 showAttacks(m,base,(key,on)=>{document.querySelector('[data-key="'+key+'"]').hidden=!on});
 const row=adjusted(m,base,k=>health[k],shift,c);
 ranges(row.CL);
 if(clicked==='Rest'){
  sp=row.capacity;
  recover(m,offset('MaxHP',row.MaxHP,health.MaxHP),k=>health[k],
          (k,v)=>health[k]=v,(k,max)=>health[k]=max);
 }
 conditionCues(m,row,values,c,offset('Statac',row.Statac,health.Statac));
 if(shift){
  checked=shift.active;
  document.querySelectorAll('[data-photo]').forEach(pic=>pic.hidden=+pic.dataset.photo!==shift.photo);
  document.querySelectorAll('[data-meld]').forEach(mask=>mask.hidden=!hideAttack(m,shift,mask.dataset.meld));
 }
 const heart=()=>document.getElementById('heart').style.clipPath='inset('+(96-92*Math.min(1,Math.max(0,(num(health.HP)-5*c.drain)/num(offset('MaxHP',row.MaxHP,health.MaxHP)))))+'% 0 0)';
 heart();
 sp=Math.min(sp,row.capacity);
 document.body.classList.toggle('spent',!f);
 document.querySelectorAll('[data-key]').forEach(b=>{
  const k=b.dataset.key;
  if(b.tagName==='SELECT'){
   b.value=values[k];b.classList.toggle('on',b.value!=='None');
   b.onchange=()=>{values[k]=b.value;draw()};
   return;
  }
  if(b.tagName==='INPUT'){
   const attack=k.startsWith('Hit')||k.startsWith('Damage');
   const manual=m.manual.includes(k);
   const raw=()=>manual?offset(k,row[k],health[k]):health[k]??(attack?(row[k]==='-'?'':row[k]||''):'');
   const display=()=>{
    if(k.startsWith('Score'))return row[k];
    if(k==='HP')return num(health.HP)-5*c.drain;
    const base=raw(),bonus=m.bonuses[n]+(attack?attackPenalty(m,c,k):0);
    return attack&&k in health?attackValue(k,base,bonus):base;
   };
   b.value=display();
   if(k.startsWith('Score')){
    b.inputMode='numeric';
    b.onfocus=()=>b.select();
    b.onblur=()=>{
     if(/^[0-9]+$/.test(b.value)&&Number(b.value)!==Number(row[k])){
      health[k]=String(scoreInput(shift,c,k.slice(5),b.value));
     }
     draw();
    };
    b.onkeydown=e=>{if(e.key==='Enter')b.blur()};
    return;
   }
   if(/^(HP$|MaxHP$|CurrentLife|MaximumLife)/.test(k)){
    const max=/^(MaxHP$|MaximumLife)/.test(k);
    b.inputMode=max?'numeric':'text';
    b.onfocus=()=>b.select();
    b.oninput=()=>{
     if(!/^-?[0-9]+$/.test(b.value)||(max&&Number(b.value)<1))return;
     health[k]=k==='HP'?String(num(b.value)+5*c.drain):manual?Number(b.value)-num(row[k]):b.value;
     heart();save()
    };
    b.onblur=()=>{b.value=display()};
    b.onkeydown=e=>{if(e.key==='Enter')b.blur()};
    return
   }
   b.onfocus=()=>{b.value=raw();b.select()};
   b.onblur=()=>{if(k.startsWith('Ranks')){if(!/^[0-9]+$/.test(health[k]))health[k]=m.health[k];draw()}else if(k==='Statac')draw();else b.value=display()};
   b.oninput=()=>{health[k]=manual&&b.value!==''?num(b.value)-num(row[k]):b.value;heart();save()};
   b.onkeydown=e=>{if(e.key==='Enter')b.blur()};
   return
  }
  let active=false,value=row[k]??'';
  if(k.startsWith('Shift')){
   active=!!checked[k];value=m.shift.options[k].label;
   b.setAttribute('aria-label',value);b.setAttribute('aria-pressed',String(active));
   b.onclick=()=>draw(k);
  }else if(k.startsWith('Link')){
   const i=Number(k.split('_')[1]);active=i<=n;value=active?'◆':'';
   b.onclick=()=>{n=i===n?n-1:i;if(!n)imbue='';draw()}
  }else if(k.startsWith('Count')){
   b.onclick=()=>{n=0;imbue='';draw()}
  }else if(k==='Focus'){
   active=f>0;if(active)value='◉   '+value;b.onclick=()=>{f=(f+1)%(m.maximum+1);draw()}
  }else if(k.startsWith('Casting')){
   value='CL '+row.CL+'    SP '+sp+'/'+row.capacity+'    DC '+row.DC;
  }else if(k.startsWith('Pool')){
   const [key,num]=k.split('_'),[label,initial,max]=m.pools[key],current=health[key]??initial;
   if(num){active=+num<=current;b.onclick=()=>{health[key]=active?num-1:+num;draw()}}
   else value=label+' '+current+'/'+max;
  }else if(k==='Points'){
   value='Spell points  '+sp+'/'+row.capacity;
   b.onclick=()=>{const v=prompt('Remaining spell points',sp);if(v!==null&&Number.isInteger(+v)&&+v>=0&&+v<=row.capacity){sp=+v;draw()}}
  }else if(k.startsWith('SP')){
   const i=Number(k.slice(2));active=i<=sp;b.disabled=i>row.capacity;
   b.onclick=()=>{sp=active?i-1:i;draw()}
  }else if(k.startsWith('Imbue:')){
   const id=k.slice(6);active=id===imbue;value=active?'✓':'';
   b.onclick=()=>{if(active){imbue='';n=0}else if(m.limit){imbue=id;n=n||1}draw()}
  }else if(k==='Selected'){
   value=m.imbues[imbue]||'—';
   if(imbue==='warp_step_between'||imbue==='nature_tunnel')value+=' · '+m.effects[imbue][n]+' ft'
  }
  b.classList.toggle('on',active);b.textContent=value;
 });
 save()
}
document.getElementById('rest').onclick=()=>{
 f=m.maximum;n=0;imbue='';checked={};
 for(const key in m.conditions.slots)values[key]='None';
 draw('Rest');
};
document.getElementById('clearConditions').onclick=()=>{
 for(const key in m.conditions.slots)values[key]='None';
 draw();
};
draw()
document.body.classList.add('ready')
</script>"""
