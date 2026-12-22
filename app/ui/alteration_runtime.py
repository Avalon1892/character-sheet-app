"""Shared ES5 subset: Acrobat and the offline HTML sheet use the same transitions."""
SHIFT_JS = r"""
function shiftState(m,base,checked,clicked,drain){
 var p=m.shift;
 if(!p)return null;
 var cl=Math.max(1,base.CL+p.cl-drain),tier=Math.floor(cl/5),limit=1+tier+p.extra;
 var opts=p.options,active={},k,t,form='',variant='',traits=[],flags={},size=p.size;
 var next=opts[clicked],reset=false,note='';
 for(k in opts)if(opts[k].form&&checked[k]){form=opts[k].form;variant=opts[k].variant;active[k]=true}
 if(next&&next.form){
  reset=!!active[clicked];active={};form='';variant='';
  if(!reset){form=next.form;variant=next.variant;active[clicked]=true}
 }
 var body=p.forms[form]||[],custom=p.custom[form],limbs=form?body[3]:'HAALL',baseAttack=body[2],used=0;
 if(custom||!p.groups['Alteration Sphere'])limit=0;
 var countActive=0,oldSize=false;
 for(k in opts)if(!opts[k].form&&checked[k]){countActive++;if(opts[k].size!==undefined)oldSize=true}
 if(next&&!next.form&&!checked[clicked]){
  if(countActive>=limit&&!(oldSize&&next.size!==undefined))note='Trait limit reached';
  if(next.size!==undefined&&!validSize(next.size))note='Outside size range at CL '+cl;
  if(note){clicked='';next=null}
 }
 function validSize(size){
  return Math.abs(size-p.size)<=tier+1&&((size>=2&&size<=5)||cl>=10)&&
    ((size>=1&&size<=6)||cl>=15)&&(size!=8||cl>=20)
 }
 function count(letter){return limbs.split(letter).length-1}
 function spend(letter,n){
  if(count(letter)<n)return false;
  while(n--)limbs=limbs.replace(letter,'');
  return true
 }
 if(baseAttack=='Bite')spend('H',1);
 if(baseAttack=='Slams')spend('A',2);
 if(baseAttack=='Talons')spend('L',2);
 var order=[];
 for(k in opts){
  t=opts[k];
  if(t.form||reset||!(k==clicked?!checked[k]:checked[k]))continue;
  if(next&&next.size!==undefined&&t.size!==undefined&&k!=clicked)continue;
  if(/^(Extra arm|Prehensile tail|Extra legs|Extra head|Aquatic Tail|Serpentine Tail|Wings)$/.test(t.label))order.unshift(k);
  else order.push(k);
 }
 for(var i=0;i<order.length;i++){
  k=order[i];t=opts[k];var label=t.label;
  var reason='';
  if(p.requiresForm&&!form)reason='Choose a form first';
  else if(used>=limit)reason='Trait limit reached';
  else if(t.size!==undefined){
   if(!validSize(t.size))reason='Outside size range at CL '+cl;
   else size=t.size;
  }
  else if(form=='Ooze'&&(p.attacks[label]||p.groups['Additional Limbs']&&p.groups['Additional Limbs'].indexOf(k)>=0))reason='No extra limbs or natural attacks';
  else if(label=='Extra arm')limbs+=count('A')?'A':'AA';
  else if(label=='Extra head')limbs+='H';
  else if(label=='Extra legs')limbs+='LL';
  else if(label=='Land speed'&&!count('L'))limbs+='LL';
  else if(label=='Wings')limbs+='WW';
  else if(/^(Prehensile tail|Aquatic Tail|Serpentine Tail)$/.test(label))limbs+='T';
  else if((label=='Bite'||label=='Gore')&&!spend('H',1))reason='Needs a free head';
  else if(label=='Claws'&&!spend('A',2)&&!(count('L')>=4&&spend('L',2)))reason='Needs arms or four legs';
  else if((label=='Slams'||label=='Pincers')&&!spend('A',2))reason='Needs two free arms';
  else if((label=='Tail slap'||label=='Stinger')&&!spend('T',1))reason='Needs a free tail';
  else if(label=='Wing attacks'&&!spend('W',2))reason='Needs wings';
  else if(label=='Hooves'&&!(count('L')>=4&&spend('L',2)))reason='Needs extra legs';
  else if(label=='Talons'&&!spend('L',2))reason='Needs two free legs';
  else if(label=='Breath Weapon'&&form=='Dragon')reason='Already granted';
  else if(label=='Double breath range'&&form!='Dragon'&&!flags['Breath Weapon'])reason='Needs a breath weapon';
  if(reason){if(k==clicked)note=reason;continue}
  active[k]=true;flags[label]=true;traits.push(label);used++;
 }
 if(next&&!next.form&&!checked[clicked]&&active[clicked]&&next.size===undefined){
  for(k in opts)if(checked[k]&&!active[k]){
   var original=shiftState(m,base,checked,'',drain);
   original.note='Remove '+opts[k].label+' first';
   return original;
  }
 }
 var meld=custom?custom.meld:!!form&&form!='Anthropomorphic';
 var delta=size-p.size,ac=p.modifiers[size]-p.modifiers[p.size];
 var natural=custom?custom.armor:form?(body[1]?body[1]+tier:0):p.natural;
 if(variant=='Earth')natural+=2;
 if(flags['Rigid Body'])natural=Math.max(natural,2+tier);
 if(flags.Barkskin)natural+=2;
 var dodge=(form=='Orb'?2+tier:0)+(flags.Dodge?2:0);
 var change=natural-p.natural-(meld?p.meld:0);
 var combat={ac:ac+change+dodge,touch_ac:ac+dodge+(flags['Warding Scales']?Math.floor(natural/2):0),
  flat_footed_ac:ac+change,initiative:flags.Initiative?Math.max(0,4-p.initiative):0,
  fortitude:flags['Giant Fortitude']?1+Math.floor(cl/10):0,cmb:-ac,cmd:-ac+dodge};
 var skills={fly:2*ac,stealth:4*ac+(form=='Orb'?4:0)+(flags.Camouflage||variant=='Gelatinous Cube'?5:0),
  swim:flags['Aquatic Tail']?1+tier:0,acrobatics:flags['Serpentine Tail']?1+tier:0,
  appraise:flags['Affinity for Treasure']?Math.floor(cl/2):0,diplomacy:flags['Appealing Visage']?2+Math.floor(cl/4):0};
 return {active:active,form:form,custom:custom,variant:variant,body:body,flags:flags,traits:traits,limit:limit,
  meld:meld,cl:cl,tier:tier,size:size,delta:delta,ac:ac,natural:natural,dodge:dodge,
  combat:combat,skills:skills,note:note,photo:p.photos[form]||p.photos['']||0};
}
function hideAttack(m,s,id){
 var name=m.shift.disabled[id];
 return !!s.form&&(/\b(bite|claws?|gore|slams?|talons?|pincers?|hooves|stinger|tail slap)\b/.test(name)||
  s.meld&&!s.flags['Gift of Hands']&&!/unarmed|kick|punch/.test(name));
}
function scoreBonus(s,a){
 if(s.custom)return s.custom[a]||0;
 return a=='strength'?2*s.delta:a=='dexterity'?-2*s.delta:0
}
function shiftedScore(s,a,v){
 if(!s)return v;
 if(scoreBonus(s,a))return Math.max(1,v+scoreBonus(s,a));
 if(a=='intelligence'){
  if(s.flags['Bestial Mind'])return 2;
  if(s.form=='Anthropomorphic'||s.flags['Gift of Mind'])return Math.max(6,v);
 }
 return v
}
function displayShift(m,row,s,mod,c){
 var p=m.shift,b=s.body,f=s.flags,form=s.form,v=s.variant,cl=s.cl,t=s.tier;
 var land=form?b[0]:num(row.Speed),moves={},k,i,traits=s.traits;
 if(form=='Animalistic'||f['Land speed'])land=40+20*t;
 if(v=='Fire'||f['Fire movement'])land=Math.max(land,40);
 if(form=='Avian'||f.Wings)moves[t?'Fly':'Glide']=t?20+20*t:30;
 if(v=='Air'||f['Air movement'])moves[t?'Fly':'Glide']=Math.max(moves[t?'Fly':'Glide']||0,30);
 if(form=='Orb'||f.Float)moves[form=='Orb'&&cl>=7?'Fly':'Float']=30+5*t;
 if(form=='Aquan'||f.Amphibious)moves.Swim=40+20*t;
 if(v=='Water'||f['Water movement'])moves.Swim=moves.Swim||30;
 if(v=='Amoeba'){moves.Swim=moves.Swim||20;moves.Climb=10}
 if(v=='Pudding'||form=='Serpentine')moves.Climb=20;
 if(form=='Vermin'){land=f['Land speed']?land:30+15*t;moves.Climb=30+15*t}
 if(f.Climb)moves.Climb=moves.Climb?moves.Climb+5*t:30+15*t;
 if(form=='Subterranean'||f.Burrow)moves.Burrow=15+15*t;
 if(v=='Earth'||f['Earth movement'])moves.Burrow=Math.max(moves.Burrow||0,30);
 var list=['Land '+c.speed(land)+' ft'];
 if(form||land!=num(row.Speed)){
  var run=Math.round(num(row.Run)/Math.max(1,num(row.Speed)));
  row.Speed=row.Unarmored=land+' ft';row.Run=land*(s.meld&&run==3?4:run||4)+' ft';
 }
 for(i=0;i<5;i++){
  k=['Fly','Climb','Swim','Burrow','Teleport'][i];
  if(moves[k])row[k]=moves[k]+' ft';
  else if(form&&row[k])row[k]='-';
 }
 for(k in moves)list.push(k+' '+c.speed(moves[k])+' ft');
 var title=s.custom?s.custom.name:form?form+(v?' / '+v:''):'Original';
 row.BodySize=p.sizes[s.size];
 row.BodyBadge=(s.custom?title.slice(0,19):form||'Original')+(s.limit?'  '+traits.length+'/'+s.limit:'');
 row.BodyForm=title+'   /   '+p.sizes[s.size]+(s.custom?'':'   /   CL '+cl)+(b[4]?'   /   '+b[4]:'');
 row.BodyMove=list.join('   /   ');
 row.BodyAC='Natural +'+s.natural+'   /   Dodge +'+s.dodge+(s.meld?'   /   Gear melded':'')+
  (f['Giant Fortitude']?'   /   '+cl+' temp HP':'')+(f['Fast Healing']?'   /   Fast healing '+(1+Math.floor(cl/10)):'');
 row.BodyTraits=(s.note?s.note+'   /   ':'')+traits.length+' of '+s.limit+'   '+traits.join(', ');
 for(i=0;i<p.continuations.length;i++)row[p.continuations[i]]=row.BodyTraits;
 var attacks=[],out=s.custom?s.custom.actions.slice():[],total=0;
 if(b[2])attacks.push(b[2]);
 for(i=0;i<traits.length;i++)if(p.attacks[traits[i]])attacks.push(traits[i]);
 for(i=0;i<attacks.length;i++)total+=p.attacks[attacks[i]][0];
 function sign(n){return n>=0?'+'+n:String(n)}
 var strength=mod.strength,dex=mod.dexterity;
 var hit=p.bab+p.modifiers[s.size]+(p.finesse?Math.max(strength,dex):strength)+row.inspired+c.melee;
 var ranged=p.bab+p.modifiers[s.size]+dex+c.attack;
 var dice4=p.dice['1d4'],dice6=p.dice['1d6'];
 for(i=0;i<attacks.length;i++){
  k=attacks[i];var data=p.attacks[k],secondary=data[2],die=data[1];
  if(!i&&b[2]=='Slams')die=6;
  var index=Math.min(8,s.size+(!i&&f['Powerful Claws']?1:0));
  var dice=(die==6?dice6:dice4)[index];
  if(k=='Tail slap'&&f['Piercing Tail']){secondary=false;dice=p.dice['2d6'][index]}
  if(total==1)secondary=false;
  var extra=strength<0?strength:Math.floor(strength*(secondary?0.5:total==1?1.5:1));
  extra+=row.inspired+c.damage;
  out.push((data[0]>1?'2x ':'')+k+'  '+sign(hit-(secondary?5:0))+'   '+dice+(extra?sign(extra):'')+
     (k=='Acid slam'||f['Acidic Body']&&k=='Slams'?' +1d4 acid':''));
 }
 if(form=='Dragon'||f['Breath Weapon'])out.push('Breath  '+Math.max(1,Math.floor(cl/2))+'d8  Ref DC '+(row.DC+p.dc));
 if(form=='Dragon'||f['Breath Weapon'])out[out.length-1]+=f['Double breath range']?'  120/60 ft':'  60/30 ft';
 if(f['Acid Spit'])out.push('Acid spit  '+sign(ranged)+'   '+Math.max(1,Math.floor(cl/2))+'d6');
 if(f.Shock)out.push('Shock  '+sign(hit)+'   '+(1+Math.ceil(cl/2))+'d8 electricity');
 if(f['Thorn Spray'])out.push('Thorn spray  '+Math.max(1,Math.floor(cl/2))+'d4  Ref DC '+(row.DC+p.dc));
 if(f.Pollen)out.push('Pollen  '+(5+5*Math.floor(cl/10))+' ft   Fort DC '+(row.DC+p.dc));
 if(f.Sporepod)out.push('Sporepod  '+sign(ranged)+'   20 ft increment');
 if(f.Beam)out.push('Beam  '+sign(ranged)+'   '+(1+Math.floor(cl/3))+'d6');
 if(f['Rock Throwing'])out.push('Rock  '+sign(ranged)+'   '+(s.size==3?'2d4':p.dice['2d6'][s.size])+sign(Math.floor(strength*1.5)+c.damage));
 if(f.Constrict||v=='Constrictor')out.push('Constrict   '+dice6[s.size]+sign(strength));
 for(i=0;i<8;i++)row['BodyStrike'+i]=out[i]||'';
 row.BodyQuick=out.length?out.slice(0,2).join('     /     ')+(out.length>2?'   +'+(out.length-2)+' more':''):title+'   /   '+row.BodyMove;
 for(k in p.options)row[k]=(s.active[k]?'ON   ':'')+p.options[k].label;
}
"""
