"""Offline, template-based CPS2 editor. No radio I/O."""
from __future__ import annotations
import copy, json, os, tempfile, re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xctb_core import XCTB, records, record, child, value, set_value, clone_record, reindex, stable_fingerprint, DBNODE_PATTERN

# Explicit allowlist; no unrestricted XML editing.
SCHEMA = {
 'GeneralSettings': ('General','RC_RADIOALIAS_CPS'),
 'ConventionalPersonality': ('Channels','CP_CNVPERSALIAS'),
 'Zone': ('Zones','ZP_ZONEALIAS'),
 'ScanItems': ('Scan lists','SP_SCANLISTALIAS'),
 'RoamList': ('Roam lists','SSP_SCANLISTALIAS'),
 'PCRContacts': ('Contacts','ContactName'),
 'DigitalRXGroupList': ('Receive groups','RXTG_RXTGLISTALIAS'),
 'CapacityPlusSiteList': ('Capacity Plus site lists','LCPSTLST_ALIAS'),
 'CapacityPlusVoiceList': ('Capacity Plus voice lists','TP_TRUNKPERALIAS'),
 'CapacityPlusDataList': ('Capacity Plus data lists','DATAREVERT_TRUNKPERALIAS'),
 'CapacityPlusRXGroupList': ('Capacity Plus receive groups','CAPPLUS_RXTG_RXTGLISTALIAS'),
 'FlexibleCapacityPlusRXGroupList': ('Flexible Capacity Plus RX groups','FlexibleCapacityPlusRXGroupListAlias'),
 'FiveToneSystems': ('Five-tone systems','S5SS_SYSALIAS'),
 'MDCSystems': ('MDC systems','MDCSYS_MDCSYSALIAS'),
 'QuikCallIISystems': ('Quick Call II systems','QCIISYS_QCIISYSALIAS'),
 'SignalingSystems': ('Signaling systems','DSS_ALIAS'),
 'PhoneSystems': ('Phone systems','CS_CNVSYSALIAS'),
 'DigitalEmergencySystems': ('Digital emergency systems','DESS_ALIAS'),
 'CapacityPlusEmergencySystems': ('Capacity Plus emergency systems','CAPPLUSESS_ALIAS'),
}
MEMBERS = {
 'ScanItems': ('ScanListItems','SP_CNVPERCOMP','SP_CNVPERCOMP_Zone',16),
 'RoamList': ('RoamListItems','SSP_CNVPERCOMP','SSP_CNVPERCOMP_Zone',16),
 'DigitalRXGroupList': ('DigitalRXGroupListItems','RXTG_DGUCLCOMP',None,32),
}
ADMIT={'ANLGCONV':{'ALWAYS':'Always','ONCHNNLFREE':'Channel Free','ONCORRCTPL':'Correct PL'},
       'DGTLCONV6PT25':{'ALWAYS':'Always','ONCHNNLFREE':'Channel Free','MTCHCLRCD':'Color Code Free'}}
BOOL_FIELDS={'CP_MLTSTPSNLTIND','CP_PRVTCLSTPOP','CP_DEVMEDFORINDDATACALL','CP_VOICEPRIVACYEN','RAS_ENABLED'}
KEY_FIELDS={'PRIVACY_KEY':('EnhancedPrivacyKeys','ENHPRI_PKEYALIAS'),'RAS_KEY':('RASKeys','RASDATA_RASALIAS')}
SECURITY_FIELDS=set(KEY_FIELDS)|{'CP_VOICEPRIVACYEN','RAS_ENABLED'}
QC_TX={'QU_TONEATXFRE':('Tone A (Hz)','QU_CODEA'),'QU_TONEBTXFRE':('Tone B (Hz)','QU_CODEB')}
QC_RX={f'QCIISYS_TONE{x}RF':(f'Receive tone {x} (Hz)',f'QCIISYS_CODE{x}') for x in 'ABCD'}
ENUM = {'CP_TXPWR':('LOWPWR','HIGHPWR'), 'CP_RXONLY':('False','True'),
        'CP_SLTASSGMNT':('SLOT1','SLOT2')}
FIELDS = {'GeneralSettings':{'RC_SUBSCRIBERID_CPS':'Radio ID'},'ConventionalPersonality':{
 'CP_CHNLBWDTH':'Bandwidth (kHz)', 'CP_RXFREQ':'RX frequency (MHz)', 'CP_TXFREQ':'TX frequency (MHz)',
 'CP_RXONLY':'Receive only', 'CP_TXPWR':'Power', 'CP_COLORCODE':'Color code',
 'CP_SLTASSGMNT':'Time slot','CP_TOT':'Timeout (seconds)',
 'CP_UKPPERS':'TX contact', 'CP_SCNROAMLISTIT':'Scan / roam assignment',
 'CP_TGLISTIT':'RX group', 'CP_MLTSTPSNLTIND':'IP Site Connect', 'RX_TONE':'RX tone', 'TX_TONE':'TX tone',
 'CP_TXINHXPLEN':'Admit criteria','CP_MYCALLADCRTR':'In-call criteria',
 'CP_PRVTCLSTPOP':'Private call confirmed (verify CPS)',
 'CP_DEVMEDFORINDDATACALL':'Data call confirmed (verify CPS)'},
 'PCRContacts':{'DIGITAL_ID':'DMR call ID'},
 'RoamList':{'SSP_RSSITHRFORROAM':'RSSI threshold (dBm)'},
 'CapacityPlusVoiceList':{'TP_ACCEPTABLETHRESHOLD':'Acceptable RSSI (dBm)'},
 'CapacityPlusSiteList':{'LCPSTLST_GDSRRITHSHD':'Roaming RSSI (dBm)'}}
BANDWIDTH_FIELD='CP_CHNLBWDTH'
# Confirmed by operator's matching FM export samples.
CPS_BANDWIDTH={'12.5':'STR_12PT5KHZ','25':'STR_25KHZ'}
def bandwidth_label(raw):
 # Only interpret tokens whose text explicitly identifies the bandwidth.
 # Never assign numeric enum ordinals or infer wide/narrow from mode.
 if raw in CPS_BANDWIDTH.values():return next(k for k,v in CPS_BANDWIDTH.items() if v==raw)
 token=re.sub(r'[ -]', '', str(raw or '').upper()).replace('12P5','12.5').replace('12_5','12.5')
 m=re.fullmatch(r'(?:BW|BANDWIDTH)?(12\.5|25)(?:KHZ)?',token)
 return m.group(1) if m else None

# Only use verified tone pairs from the source itself; static map is not used.
def namecheck(s):
 s=str(s).strip()
 if not 1<=len(s)<=16 or any(ord(c)<32 for c in s): raise ValueError('Name must be 1–16 printable characters')
 return s
def integer(s,lo,hi):
 s=str(s)
 if not s.lstrip('-').isascii() or not s.lstrip('-').isdigit(): raise ValueError('Expected a whole number')
 n=int(s)
 if not lo<=n<=hi: raise ValueError(f'Expected {lo} through {hi}')
 return str(n)
def dec(s):
 try: n=Decimal(str(s))
 except InvalidOperation: raise ValueError('Invalid frequency') from None
 if not n.is_finite() or n.as_tuple().exponent < -6: raise ValueError('Frequency must have at most six decimal places')
 return n
def uid(r): return r.get('UUID')
class Editor:
 def __init__(self,path,band=None):
  self.doc=XCTB(Path(path)); self.doc.validate()
  self.band=tuple(map(dec,band)) if band else None
  if self.band and not (0<self.band[0]<self.band[1]<=1300): raise ValueError('Invalid explicit radio band')
  self.original=stable_fingerprint(self.doc.db)
  self.saved_fingerprint=self.original
  self.undo_stack=[]
  self.qc_tones=self._qc_observed_tones()
  self._bandwidth_tokens=self._observed_bandwidth_choices()
  general=records(self.doc.groups.get('GeneralSettings'))
  self.general_original={k:value(general[0],k) for k in ('RC_RADIOALIAS_CPS','RC_SUBSCRIBERID_CPS')} if len(general)==1 else {}
 def _qc_observed_tones(self):
  candidates={}
  def add(r,pairs):
   for freq,(_,code) in pairs.items():
    hz=value(r,freq);token=value(r,code)
    if hz is None or not token:continue
    try:n=dec(hz)
    except ValueError:continue
    if n>0:candidates.setdefault(n,set()).add(token)
  for c in records(self.doc.groups.get('PCRContacts')):
   for q in records(child(c,'QuikCallIICalls')):add(q,QC_TX)
  for q in records(self.doc.groups.get('QuikCallIISystems')):add(q,QC_RX)
  return {n:next(iter(codes)) for n,codes in candidates.items() if len(codes)==1}
 def qc_choices(self):
  return [format(n,'f') for n in sorted(self.qc_tones)]
 def _qc_tone(self,r,key,s,pairs):
  n=dec(s)
  if n not in self.qc_tones:raise ValueError('Quick Call II frequency/code pair is not uniquely observed in the source codeplug; use a supported tone')
  set_value(r,key,format(n,'f'));set_value(r,pairs[key][1],self.qc_tones[n])
 @property
 def dirty(self):
  """Compare content with the last successful verified save, not undo history."""
  return stable_fingerprint(self.doc.db)!=self.saved_fingerprint
 def codeplug_password(self):
  """Return existing plaintext codeplug password only for matching known mirrors.
  Deliberately not part of fields(), search, CSV, or editable settings.
  """
  general=records(self.doc.groups.get('GeneralSettings'))
  outer=self.doc.outer_root.findall('.//{*}CodeplugPassword')
  if len(general)!=1 or len(outer)!=1:raise ValueError('Codeplug password field is not available in this format')
  inner=value(general[0],'RC_CPPASSWORD')
  if inner is None:raise ValueError('Codeplug password field is not available in this format')
  if inner!=(outer[0].text or ''):raise ValueError('Codeplug password fields disagree; inspect original archive in CPS')
  return inner
 def group(self,g):
  if g not in SCHEMA or g not in self.doc.groups: raise ValueError('Unsupported or missing group')
  return self.doc.groups[g]
 def rows(self,g): return records(self.group(g))
 def get(self,g,i):
  result=[r for r in self.rows(g) if uid(r)==i]
  if len(result)!=1: raise ValueError('Unknown or ambiguous record ID')
  return result[0]
 def label(self,g,r): return value(r,SCHEMA[g][1]) or '(unnamed)'
 def zone_members(self):
  ps={uid(p):p for p in self.rows('ConventionalPersonality')}
  return [(z,m,ps[value(m,'ZP_PERSIT')]) for z in self.rows('Zone') for m in records(child(z,'ZoneItems'))]
 def owner(self,i):
  return next((z for z,m,p in self.zone_members() if uid(p)==i),None)
 def choices(self,g):
  if g=='ConventionalPersonality': return [(uid(p),f'{self.label("Zone",z)} / {self.label(g,p)}') for z,m,p in self.zone_members()]
  return [(uid(r),self.label(g,r)) for r in self.rows(g)]
 def member_choices(self,g):
  if g=='DigitalRXGroupList':
   return [(uid(c),self.label('PCRContacts',c)) for c in self.rows('PCRContacts') if any(value(d,'DU_CALLTYPE')=='GRPCALL' for d in records(child(c,'DigitalCalls')))]
  return [(uid(m),f'{self.label("Zone",z)} / {self.label("ConventionalPersonality",p)}') for z,m,p in self.zone_members() if g!='RoamList' or (value(p,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(p,'CP_MLTSTPSNLTIND')=='True')]
 def selected_slot(self,g,r):
  # The prior converters and real archive represent Selected via the
  # designated-TX setting, not as a fake zone-member UUID.
  return (g=='ScanItems' and value(r,'SP_DSGTXMEM')=='SELECTED') or (g=='RoamList' and value(r,'SSP_DSGTXMEMTYPE')=='SELECTED')
 def member_limit(self,g,r):
  return MEMBERS[g][3]-int(self.selected_slot(g,r))
 def key_choices(self,field):
  # Only aliases and existing record UUIDs, never the key material.
  coll,alias=KEY_FIELDS[field]
  security=self.doc.groups.get('Security')
  return [(uid(k),value(k,alias) or '(unnamed CPS key)') for r in records(security) for k in records(child(r,coll)) if uid(k)]
 def _observed_bandwidth_choices(self):
  observed={}
  for r in self.rows('ConventionalPersonality'):
   if value(r,'CP_PERSTYPE')!='ANLGCONV':continue
   raw=value(r,BANDWIDTH_FIELD);label=bandwidth_label(raw)
   if label:observed.setdefault(label,set()).add(raw)
  # A recognizable STR token establishes the confirmed enum family, even
  # if all FM channels in the file currently have the same bandwidth.
  if observed and all(v=={CPS_BANDWIDTH[k]} for k,v in observed.items()):return dict(CPS_BANDWIDTH)
  return {k:next(iter(v)) for k,v in sorted(observed.items(),key=lambda x:Decimal(x[0])) if len(v)==1}
 def bandwidth_choices(self):
  return dict(self._bandwidth_tokens)
 def bandwidth_token(self,requested):
  choices=self.bandwidth_choices()
  label=bandwidth_label(requested)
  if label not in choices:raise ValueError('Bandwidth token not uniquely observed in a known analog channel; add a verified CPS template for that bandwidth')
  return choices[label]
 def admit_choices(self,ids):
  modes=[value(self.get('ConventionalPersonality',i),'CP_PERSTYPE') for i in ids]
  if not modes:return {}
  return {k:v for k,v in ADMIT.get(modes[0],{}).items() if all(k in ADMIT.get(m,{}) for m in modes)}
 def zone_channel_ids(self,i):
  return [value(m,'ZP_PERSIT') for m in records(child(self.get('Zone',i),'ZoneItems'))]
 def fields(self,g,r):
  out={SCHEMA[g][1]:('Radio alias' if g=='GeneralSettings' else 'Name',value(r,SCHEMA[g][1]) if g=='GeneralSettings' else self.label(g,r))}
  for f,label in FIELDS.get(g,{}).items():
   if f=='DIGITAL_ID':
    ds=records(child(r,'DigitalCalls'))
    if len(ds)==1 and value(ds[0],'DU_CALLTYPE') in ('GRPCALL','PRIVCALL'):
     out[f]=('Group # / Call ID' if value(ds[0],'DU_CALLTYPE')=='GRPCALL' else 'Private call ID',value(ds[0],'DU_CALLLSTID'))
    elif len(ds)>1:
     for j,d in enumerate(ds,1):
      typ=value(d,'DU_CALLTYPE')
      if typ in ('GRPCALL','PRIVCALL') and uid(d):out[f'DIGITAL_ID:{uid(d)}']=(f'{"Group #" if typ=="GRPCALL" else "Private call ID"} (call {j})',value(d,'DU_CALLLSTID'))
   elif f in ('RX_TONE','TX_TONE'):
    if value(r,'CP_PERSTYPE')=='ANLGCONV':
     side=f[:2]; typ=value(r,'CP_XSQCHTY' if side=='RX' else 'CP_TXSQCHTY')
     raw=value(r,'CP_RXTPLFREQ' if side=='RX' else 'CP_TXTTPLFREQ') if typ=='TPL' else ('D'+str(value(r,'CP_RXDPLCD' if side=='RX' else 'CP_TXTDPLCD')).zfill(3)+('I' if value(r,f'CP_{side}DPLINV')=='True' else 'N')) if typ=='DPL' else ''
     out[f]=(label,raw)
   elif value(r,f) is not None:
    if f==BANDWIDTH_FIELD and (value(r,'CP_PERSTYPE')!='ANLGCONV' or bandwidth_label(value(r,f)) not in self.bandwidth_choices()):continue
    if g=='ConventionalPersonality' and f in ('CP_COLORCODE','CP_SLTASSGMNT','CP_UKPPERS','CP_TGLISTIT','CP_MYCALLADCRTR','CP_PRVTCLSTPOP','CP_DEVMEDFORINDDATACALL','CP_MLTSTPSNLTIND') and value(r,'CP_PERSTYPE')!='DGTLCONV6PT25': continue
    out[f]=(label,value(r,f))
  if g=='PCRContacts':
   calls=records(child(r,'QuikCallIICalls'))
   for j,q in enumerate(calls,1):
    if not uid(q) or value(q,'QU_CALLFORMAT') not in ('TWO_TONE','LONG_TONE'):continue
    suffix=f' (QCII call {j})' if len(calls)>1 else ''
    for f,(label,code) in QC_TX.items():
     if value(q,f) is not None and value(q,code) is not None:out[f'QCII:{uid(q)}:{f}']=(label+suffix,value(q,f))
    for f,label in [('QU_CALLFORMAT','QCII call format'),('QU_STRIPPLDPL','Strip PL/DPL')]:
     if value(q,f) is not None:out[f'QCII:{uid(q)}:{f}']=(label+suffix,value(q,f))
  if g=='QuikCallIISystems':
   for f,(label,code) in QC_RX.items():
    if value(r,f) is not None and value(r,code) is not None:out[f]=(label,value(r,f))
  if g=='ConventionalPersonality' and value(r,'CP_PERSTYPE')=='DGTLCONV6PT25':
   # This release supports enhanced privacy references only. Preserve any AES
   # or unknown privacy variant without exposing an editable control.
   if value(r,'CP_AESPRVCYIT')=='NONE' and value(r,'CP_VERTEXPRIVACYENABLE') in ('False',None) and value(r,'CP_VOICEPRIVACYEN') in ('True','False') and value(r,'CP_ENHCPRVCYIT') is not None:
    out['CP_VOICEPRIVACYEN']=('Privacy enabled',value(r,'CP_VOICEPRIVACYEN'))
    out['PRIVACY_KEY']=('Privacy key (CPS alias)',value(r,'CP_ENHCPRVCYIT'))
   if value(r,'CP_RASDATAITEM') is not None:
    out['RAS_ENABLED']=('RAS enabled',str(value(r,'CP_RASDATAITEM')!='NONE'))
    out['RAS_KEY']=('RAS key (CPS alias)',value(r,'CP_RASDATAITEM'))
  if g=='CapacityPlusSiteList':
   for site in records(child(r,'CapacityPlusSiteListItems')):
    for f,label in [('LCPSTLST_SITEALIAS','Site name'),('LCPSTLST_LCPPERSITERSSITHRESHOLD','Site RSSI (dBm)'),('LCPSTLST_VCLSTIT','Voice list'),('LCPSTLST_DTLSTIT','Data list'),('LCPSTLST_RXGRPLSTIT','Receive group')]:
     if value(site,f) is not None:out[f'SITE:{uid(site)}:{f}']=(f'Site {value(site,"LCPSTLST_SITEID")} — {label}',value(site,f))
  return out
 def snapshot(self): return copy.deepcopy(self.doc.db)
 def restore(self,db):
  self.doc.db=db
  top=next(v for v in db if record(v))
  self.doc.groups={g.get('Name'):g for g in top if g.get('Name')}
 def perform(self,action,**kwargs):
  if action not in ('edit','bulk_edit','bulk_change_set','add','delete','members','zone_order','sort_contacts','move','reorder','delete_channels','delete_zone','move_channels'): raise ValueError('Unknown operation')
  before=self.snapshot()
  try:
   result=getattr(self,'_'+action)(**kwargs)
   self.doc.validate()
  except Exception:
   self.restore(before); raise
  self.undo_stack.append(before)
  if len(self.undo_stack)>12: self.undo_stack.pop(0)
  return result
 def undo(self):
  if self.undo_stack: self.restore(self.undo_stack.pop())
 def _rename(self,g,r,s):
  s=namecheck(s); owner=self.owner(uid(r)) if g=='ConventionalPersonality' else None
  for a in self.rows(g):
   if uid(a)!=uid(r) and self.label(g,a).casefold()==s.casefold() and (g!='ConventionalPersonality' or self.owner(uid(a)) is owner):
    raise ValueError('Duplicate name in this collection')
  set_value(r,SCHEMA[g][1],s)
 def _tone(self,r,side,s):
  import re
  sque='CP_XSQCHTY' if side=='RX' else 'CP_TXSQCHTY'
  if not s: set_value(r,sque,'CSQ'); return
  d=re.fullmatch(r'D([0-7]{3})([NI])',s.upper())
  if d:
   set_value(r,sque,'DPL');set_value(r,'CP_RXDPLCD' if side=='RX' else 'CP_TXTDPLCD',d[1]);set_value(r,f'CP_{side}DPLINV',str(d[2]=='I'));return
  n=dec(s)
  matches={value(p,f'CP_{sd}TPLCODE') for p in self.rows('ConventionalPersonality') for sd,field,typ in [('RX','CP_RXTPLFREQ','CP_XSQCHTY'),('TX','CP_TXTTPLFREQ','CP_TXSQCHTY')] if value(p,typ)=='TPL' and value(p,field) is not None and dec(value(p,field))==n}
  if len(matches)!=1: raise ValueError('Tone code not uniquely observed in this codeplug')
  set_value(r,sque,'TPL');set_value(r,'CP_RXTPLFREQ' if side=='RX' else 'CP_TXTTPLFREQ',format(n,'f'));set_value(r,f'CP_{side}TPLCODE',next(iter(matches)))
 def _security_edit(self,r,changes,fields):
  requested={k:str(v) for k,v in changes.items() if k in SECURITY_FIELDS}
  for k,v in requested.items():
   if k not in fields:raise ValueError('Security setting not supported for this channel')
   if k in BOOL_FIELDS and v not in ('True','False'):raise ValueError('Select checked or unchecked')
   if k in KEY_FIELDS and v!=fields[k][1] and v!='NONE' and v not in dict(self.key_choices(k)):raise ValueError('Select an existing CPS-configured key alias')
  if any(k in requested and requested[k]!=fields[k][1] for k in ('CP_VOICEPRIVACYEN','PRIVACY_KEY')):
   enabled=requested.get('CP_VOICEPRIVACYEN',fields['CP_VOICEPRIVACYEN'][1])
   ref=requested.get('PRIVACY_KEY',fields['PRIVACY_KEY'][1])
   if enabled=='True' and ref not in dict(self.key_choices('PRIVACY_KEY')):raise ValueError('Privacy requires a configured enhanced privacy key; configure it in main CPS')
   set_value(r,'CP_VOICEPRIVACYEN',enabled);set_value(r,'CP_ENHCPRVCYIT',ref)
  if any(k in requested and requested[k]!=fields[k][1] for k in ('RAS_ENABLED','RAS_KEY')):
   old=fields['RAS_KEY'][1];ref=requested.get('RAS_KEY',old)
   # Selecting a key alone assigns/enables it; selecting None alone clears it.
   # Single-record form submits only changed fields.
   changed_checkbox='RAS_ENABLED' in requested
   changed_ref='RAS_KEY' in requested and ref!=old
   # An explicit off toggle wins only if the selected key was not changed.
   if changed_checkbox and requested['RAS_ENABLED']=='False':
    if changed_ref and ref!='NONE':raise ValueError('RAS off conflicts with a new key selection')
    ref='NONE'
   elif changed_checkbox and requested['RAS_ENABLED']=='True':
    if ref=='NONE':raise ValueError('Select a RAS key configured in main CPS before enabling')
   if ref!='NONE' and ref not in dict(self.key_choices('RAS_KEY')):raise ValueError('Select a valid RAS key configured in main CPS')
   set_value(r,'CP_RASDATAITEM',ref)
 def _edit(self,g,i,changes):
  r=self.get(g,i); fields=self.fields(g,r)
  if g=='ConventionalPersonality':self._security_edit(r,changes,fields)
  for f,s in changes.items():
   if f not in fields: raise ValueError(f'Field not editable: {f}')
   if f in SECURITY_FIELDS:continue
   s=str(s)
   if s==fields[f][1]: continue
   if g=='GeneralSettings':
    if f not in self.general_original or self.general_original[f] is None:raise ValueError('Unsupported GeneralSettings layout')
    self._general_outer({f:s})  # verify the original outer mirror before editing
    if f=='RC_RADIOALIAS_CPS':set_value(r,f,namecheck(s))
    elif f=='RC_SUBSCRIBERID_CPS':set_value(r,f,integer(s,1,16776415))
    else:raise ValueError('Field not editable in General')
    continue
   if f==SCHEMA[g][1]: self._rename(g,r,s);continue
   if f in ('CP_RXFREQ','CP_TXFREQ'):
    n=dec(s)
    if not self.band or not self.band[0]<=n<=self.band[1]:raise ValueError('Frequency edits require an explicit matching radio band in MHz')
    s=format(n,'f')
   elif f==BANDWIDTH_FIELD:s=self.bandwidth_token(s)
   elif f in ENUM:
    if s not in ENUM[f]:raise ValueError('Invalid option')
   elif f=='CP_TXINHXPLEN':
    if s not in ADMIT.get(value(r,'CP_PERSTYPE'),{}):raise ValueError('Admit criterion is not available for this channel mode')
   elif f=='CP_MYCALLADCRTR':
    if s not in ('ALWAYS','FOLLOW_ADMIT_CRITERIA'):raise ValueError('Invalid in-call criterion')
   elif f in BOOL_FIELDS:
    if s not in ('True','False'):raise ValueError('Select checked or unchecked')
   elif f=='CP_COLORCODE':s=integer(s,0,15)
   elif f=='CP_TOT':s=integer(s,0,600)
   elif f in ('SSP_RSSITHRFORROAM','TP_ACCEPTABLETHRESHOLD','LCPSTLST_GDSRRITHSHD'):s=integer(s,-120,-40)
   elif f.startswith('QCII:'):
    _,qid,key=f.split(':');q=next(a for a in records(child(r,'QuikCallIICalls')) if uid(a)==qid)
    if key in QC_TX:self._qc_tone(q,key,s,QC_TX)
    elif key=='QU_CALLFORMAT':
     if s not in ('TWO_TONE','LONG_TONE'):raise ValueError('Use TWO_TONE or LONG_TONE')
     set_value(q,key,s)
    elif key=='QU_STRIPPLDPL':
     if s not in ('True','False'):raise ValueError('Select True or False')
     set_value(q,key,s)
    else:raise ValueError('Unsupported Quick Call II field')
    continue
   elif f in QC_RX:
    self._qc_tone(r,f,s,QC_RX);continue
   elif f.startswith('SITE:'):
    _,site_id,key=f.split(':')
    site=next(a for a in records(child(r,'CapacityPlusSiteListItems')) if uid(a)==site_id)
    if key=='LCPSTLST_SITEALIAS':s=namecheck(s)
    elif key=='LCPSTLST_LCPPERSITERSSITHRESHOLD':s=integer(s,-120,-40)
    elif key in ('LCPSTLST_VCLSTIT','LCPSTLST_DTLSTIT','LCPSTLST_RXGRPLSTIT'):
     target={'LCPSTLST_VCLSTIT':'CapacityPlusVoiceList','LCPSTLST_DTLSTIT':'CapacityPlusDataList','LCPSTLST_RXGRPLSTIT':'CapacityPlusRXGroupList'}[key]
     if s!='NONE':self.get(target,s)
    else:raise ValueError('Unsupported site field')
    set_value(site,key,s);continue
   elif f=='DIGITAL_ID' or f.startswith('DIGITAL_ID:'):
    calls=records(child(r,'DigitalCalls'))
    d=calls[0] if f=='DIGITAL_ID' else next(a for a in calls if uid(a)==f.split(':',1)[1])
    s=integer(s,1,16776415);typ=value(d,'DU_CALLTYPE')
    if any(a is not d and value(a,'DU_CALLTYPE')==typ and value(a,'DU_CALLLSTID')==s for c in self.rows(g) for a in records(child(c,'DigitalCalls'))):raise ValueError('Duplicate call type/ID')
    set_value(d,'DU_CALLLSTID',s);continue
   elif f in ('RX_TONE','TX_TONE'):self._tone(r,f[:2],s);continue
   elif f=='CP_UKPPERS':
    if s!='NONE' and len(records(child(self.get('PCRContacts',s),'DigitalCalls')))!=1:raise ValueError('Requires a single-call digital contact')
   elif f=='CP_TGLISTIT':
    if s!='NONE':self.get('DigitalRXGroupList',s)
   elif f=='CP_SCNROAMLISTIT':
    if s!='NONE':
     if s in {uid(q) for q in self.rows('RoamList')}:
      if value(r,'CP_PERSTYPE')!='DGTLCONV6PT25':raise ValueError('Roaming requires a digital personality')
     else:self.get('ScanItems',s)
   else:raise ValueError('Unsupported field')
   set_value(r,f,s)
   if f=='CP_RXONLY':set_value(r,'CP_RXONLYEN',s)
  return i
 def bulk_fields(self,ids):
  """Shared, already-validated channel fields, with current values for preview."""
  if not ids or len(set(ids))!=len(ids):raise ValueError('Check one or more distinct channels')
  maps=[self.fields('ConventionalPersonality',self.get('ConventionalPersonality',i)) for i in ids]
  return {f:(label,tuple(m[f][1] for m in maps)) for f,(label,_) in maps[0].items() if f!=SCHEMA['ConventionalPersonality'][1] and all(f in m for m in maps)}
 def bulk_change_fields(self,ids):
  """Union of validated fields, each with the exact compatible target IDs."""
  if not isinstance(ids,(list,tuple)) or not ids or len(set(ids))!=len(ids):
   raise ValueError('Check one or more distinct channels')
  byfield={}
  for i in ids:
   for f,(label,v) in self.fields('ConventionalPersonality',self.get('ConventionalPersonality',i)).items():
    if f==SCHEMA['ConventionalPersonality'][1]:continue
    if f not in byfield:byfield[f]=(label,[],[])
    byfield[f][1].append(v);byfield[f][2].append(i)
  # Stable field order irrespective of channel selection order.
  order=[*FIELDS['ConventionalPersonality'],'CP_VOICEPRIVACYEN','PRIVACY_KEY','RAS_ENABLED','RAS_KEY']
  return {f:(byfield[f][0],tuple(byfield[f][1]),tuple(byfield[f][2])) for f in order if f in byfield}
 def _bulk_change_set(self,ids,changes,targets):
  """Apply explicitly scoped field changes atomically, including mixed modes."""
  if not isinstance(changes,dict) or not changes or not isinstance(targets,dict) or set(changes)!=set(targets):
   raise ValueError('Choose values and explicit target lists for every field')
  available=self.bulk_change_fields(ids)
  per_record={i:{} for i in ids}
  for f,v in changes.items():
   if f not in available:raise ValueError('Field not editable on selected channels: '+f)
   actual=targets[f];expected=available[f][2]
   if not isinstance(actual,(list,tuple)) or len(actual)!=len(expected) or set(actual)!=set(expected):
    raise ValueError('Field target list changed; rebuild the change set: '+available[f][0])
   for i in expected:per_record[i][f]=v
  # Group settings by record so dependent privacy/RAS settings validate together.
  for i,opts in per_record.items():
   if opts:self._edit('ConventionalPersonality',i,opts)
  return sum(bool(opts) for opts in per_record.values())
 def _preview_bulk_operation(self,ids,action,**kwargs):
  """Validate detached copy; leave live data and undo untouched."""
  original=self.doc.db
  before={i:self.fields('ConventionalPersonality',self.get('ConventionalPersonality',i)) for i in ids}
  staged=self.snapshot()
  try:
   self.restore(staged)
   getattr(self,'_'+action)(ids=ids,**kwargs)
   self.doc.validate()
   result=[]
   for i in ids:
    r=self.get('ConventionalPersonality',i)
    after=self.fields('ConventionalPersonality',r)
    for f,(label,old) in before[i].items():
     if f in after and old!=after[f][1]:result.append((i,self.label('ConventionalPersonality',r),f,label,old,after[f][1]))
   return result
  finally:self.restore(original)
 def preview_bulk(self,ids,changes):
  return self._preview_bulk_operation(ids,'bulk_edit',changes=changes)
 def preview_bulk_change_set(self,ids,changes,targets):
  return self._preview_bulk_operation(ids,'bulk_change_set',changes=changes,targets=targets)
 def _bulk_edit(self,ids,changes):
  if not isinstance(changes,dict) or not changes:raise ValueError('Choose at least one field to change')
  if not isinstance(ids,(list,tuple)):raise ValueError('Expected a list of channel IDs')
  common=self.bulk_fields(ids)
  if any(f not in common for f in changes):raise ValueError('Change contains a field not editable on every checked channel')
  # One outer transaction and validation, or rollback every selected channel.
  for i in ids:self._edit('ConventionalPersonality',i,changes)
  return len(ids)
 def _add(self,g,template,name,zone=None,call_id=None):
  if g not in ('ConventionalPersonality','Zone','ScanItems','RoamList','PCRContacts','DigitalRXGroupList'):raise ValueError('Creation of this system type is not verified')
  src=self.get(g,template); r=clone_record(src)
  if g=='Zone':
   if value(src,'ZP_ZONETYPE')!='NORMAL':raise ValueError('Use a normal zone template')
   for m in records(child(r,'ZoneItems')):child(r,'ZoneItems').remove(m)
  elif g in MEMBERS:
   c=child(r,MEMBERS[g][0])
   if c is None:raise ValueError('No member collection in template')
   for m in records(c):c.remove(m)
   if g=='ScanItems':
    for f,v in {'SP_PR1MEM':'SELECTED','SP_PR2MEM':'NONE','SP_DSGTXMEM':'SELECTED','SP_DSGTXMEM_Zone':'NONE'}.items():set_value(r,f,v)
  elif g=='PCRContacts':
   ds=records(child(r,'DigitalCalls'))
   if len(ds)!=1 or value(ds[0],'DU_CALLTYPE') not in ('GRPCALL','PRIVCALL') or any(records(c) for c in r if c.get('Name')!='DigitalCalls'):raise ValueError('Use a simple digital contact template')
   if call_id is None:raise ValueError('New contact requires a unique DMR ID')
   call_id=integer(call_id,1,16776415)
   if any(value(a,'DU_CALLTYPE')==value(ds[0],'DU_CALLTYPE') and value(a,'DU_CALLLSTID')==call_id for c in self.rows(g) for a in records(child(c,'DigitalCalls'))):raise ValueError('Duplicate call type/ID')
  elif g=='ConventionalPersonality':
   z=self.get('Zone',zone)
   if value(z,'ZP_ZONETYPE')!='NORMAL':raise ValueError('Use a normal zone')
   old=next((m for _,m,p in self.zone_members() if uid(p)==template),None)
   if old is None:raise ValueError('Template has no zone member')
   dest=child(z,'ZoneItems')
   if len(records(dest))>=160:raise ValueError('Zone limit reached')
   m=clone_record(old);set_value(m,'ZP_PERSIT',uid(r));dest.append(m);reindex(dest)
  if g in MEMBERS:
   import uuid
   for e in r.iter():
    v=e.get('Value')
    try: uuid.UUID(v or '')
    except (ValueError,AttributeError):continue
    raise ValueError('List template contains additional UUID references; choose a simpler list')
  group=self.group(g);group.append(r);reindex(group)
  self._rename(g,r,name)
  if g=='PCRContacts':self._edit(g,uid(r),{'DIGITAL_ID':call_id})
  return uid(r)
 def _references(self,ids,excluded):
  return [e.get('Name') for e in self.doc.db.iter() if e.get('Value') in ids and not any(a in excluded for a in [e,*e.iterancestors()])]
 def _delete(self,g,i):
  if g not in ('ConventionalPersonality','Zone','ScanItems','RoamList','PCRContacts','DigitalRXGroupList'):raise ValueError('Deletion of this system type is not verified')
  r=self.get(g,i); excluded={r}
  if g=='Zone' and (records(child(r,'ZoneItems')) or value(r,'ZP_ZONETYPE')!='NORMAL'):raise ValueError('Only empty normal zones may be deleted')
  if g=='ConventionalPersonality':
   m=next(m for z,m,p in self.zone_members() if uid(p)==i);excluded.add(m)
  ids={uid(e) for a in excluded for e in a.iter() if record(e) and uid(e)}
  refs=self._references(ids,excluded)
  if refs:raise ValueError('Record is still referenced: '+', '.join(sorted(set(str(x) for x in refs))))
  for a in excluded:
   p=a.getparent();p.remove(a);reindex(p)
 def _checked_rows(self,ids):
  if not isinstance(ids,(list,tuple)) or not ids or len(set(ids))!=len(ids):raise ValueError('Check one or more distinct channels')
  table={uid(p):(z,m,p) for z,m,p in self.zone_members()}
  if any(i not in table for i in ids):raise ValueError('Unknown channel or missing zone membership')
  return [table[i] for i in ids]
 def _delete_channels(self,ids):
  return self._cascade_channels(self._checked_rows(ids))
 def _delete_zone(self,i):
  z=self.get('Zone',i)
  if value(z,'ZP_ZONETYPE')!='NORMAL':raise ValueError('Only normal zones may be deleted')
  ids=self.zone_channel_ids(i)
  return self._cascade_channels(self._checked_rows(ids) if ids else [],zone=z)
 def _cascade_channels(self,selected,zone=None):
  if any(value(z,'ZP_ZONETYPE')!='NORMAL' for z,m,p in selected):raise ValueError('Special channel-pool zone members cannot be deleted')
  personality_ids={uid(p) for z,m,p in selected};member_ids={uid(m) for z,m,p in selected};zone_ids={uid(zone)} if zone is not None else set()
  excluded={p for z,m,p in selected}|({zone} if zone is not None else {m for z,m,p in selected})
  removed={'channels':len(selected),'zones':int(zone is not None),'scan_members':0,'roam_members':0,'priority_resets':0}
  scan_members=set()
  for g,stat in [('ScanItems','scan_members'),('RoamList','roam_members')]:
   if g not in self.doc.groups:continue
   coll,key,zkey,cap=MEMBERS[g]
   for a in self.rows(g):
    dest=child(a,coll)
    dead=[m for m in records(dest) if value(m,key) in member_ids|personality_ids or value(m,zkey) in zone_ids]
    dead_ids={uid(m) for m in dead}
    if g=='ScanItems':
     scan_members.update(dead_ids)
     for f,default in [('SP_PR1MEM','SELECTED'),('SP_PR2MEM','NONE'),('SP_DSGTXMEM','SELECTED'),('SP_DSGTXMEM_Trunking3600','SELECTED')]:
      if value(a,f) in dead_ids|member_ids|personality_ids:
       set_value(a,f,default);removed['priority_resets']+=1
       if f=='SP_DSGTXMEM' and child(a,'SP_DSGTXMEM_Zone') is not None:set_value(a,'SP_DSGTXMEM_Zone','NONE')
     if value(a,'SP_DSGTXMEM_Zone') in zone_ids:
      set_value(a,'SP_DSGTXMEM_Zone','NONE');set_value(a,'SP_DSGTXMEM','SELECTED')
    else:
     # Current verified roam format uses NONE/SELECTED with ID=0.
     # Do not guess positional priority semantics in other schema variants.
     for prefix,default in [('SSP_PR1MEM','NONE'),('SSP_PR2MEM','NONE'),('SSP_DSGTXMEM','SELECTED')]:
      v=value(a,prefix+'ID');t=value(a,prefix+'TYPE')
      if v in dead_ids|member_ids|personality_ids:
       set_value(a,prefix+'TYPE',default);set_value(a,prefix+'ID','0');removed['priority_resets']+=1
      elif dead and (v not in (None,'0','NONE','SELECTED') or t not in (None,'NONE','SELECTED')):
       raise ValueError('Unverified roaming priority reference; adjust it in CPS before deleting')
    excluded.update(dead);removed[stat]+=len(dead)
  ids={uid(e) for a in excluded for e in a.iter() if record(e) and uid(e)}
  refs=self._references(ids,excluded)
  if refs:raise ValueError('Other settings still reference selected records; change them in CPS before deleting: '+', '.join(sorted(set(str(x) for x in refs))))
  parents=set()
  for a in excluded:
   parent=a.getparent()
   if parent is not None:parent.remove(a);parents.add(parent)
  for parent in parents:reindex(parent)
  return removed
 def _move_channels(self,ids,zone):
  selected=self._checked_rows(ids);dest_zone=self.get('Zone',zone)
  if value(dest_zone,'ZP_ZONETYPE')!='NORMAL' or any(value(z,'ZP_ZONETYPE')!='NORMAL' for z,m,p in selected):raise ValueError('Use normal source and destination zones')
  moving=[(z,m,p) for z,m,p in selected if z is not dest_zone]
  dest=child(dest_zone,'ZoneItems')
  if len(records(dest))+len(moving)>160:raise ValueError('Destination zone limit reached')
  names=[self.label('ConventionalPersonality',p).casefold() for z,m,p in self.zone_members() if z is dest_zone]
  names += [self.label('ConventionalPersonality',p).casefold() for z,m,p in moving]
  if len(set(names))!=len(names):raise ValueError('Duplicate channel names in destination; rename before moving')
  byid={ref:(uid(z),uid(m),uid(p)) for z,m,p in moving for ref in (uid(m),uid(p))}
  pairs={'SP_CNVPERCOMP':'SP_CNVPERCOMP_Zone','SSP_CNVPERCOMP':'SSP_CNVPERCOMP_Zone','OTC_HMREVTITEM':'OTC_HMREVTITEM_Zone','RC_DSGPWRUPCHANITEM':'RC_DSGPWRUPCHANITEM_Zone','SP_DSGTXMEM':'SP_DSGTXMEM_Zone'}
  # Known scan-item references are retained; qualifiers follow members.
  for a in self.rows('ScanItems') if 'ScanItems' in self.doc.groups else []:
   for m in records(child(a,'ScanListItems')):
    ref=value(m,'SP_CNVPERCOMP')
    if ref in byid:byid[uid(m)]=byid[ref]
  count=0
  for f in self.doc.db.iter():
   ref=f.get('Value')
   if ref not in byid:continue
   oldzone,mid,pid=byid[ref];key=f.get('Name')
   if key in ('ZP_PERSIT','SP_PR1MEM','SP_PR2MEM','SSP_PR1MEMID','SSP_PR2MEMID','SSP_DSGTXMEMID'):continue
   if key not in pairs:raise ValueError('Unverified channel reference prevents moving: '+str(key))
   q=child(f.getparent(),pairs[key])
   if q is None:raise ValueError('Missing zone qualifier: '+str(key))
   if q.get('Value')==oldzone:q.set('Value',zone);count+=1
   elif key=='SP_DSGTXMEM' and q.get('Value')=='NONE':continue
   else:raise ValueError('Unexpected zone qualifier: '+str(key))
  parents=set()
  for z,m,p in moving:
   old=m.getparent();old.remove(m);parents.add(old);dest.append(m)
  for a in parents|{dest}:reindex(a)
  return {'channels':len(moving),'qualifiers':count}
 def _members(self,g,i,ids):
  if g not in MEMBERS:raise ValueError('Group does not support member edits')
  r=self.get(g,i);coll,key,zkey,cap=MEMBERS[g];dest=child(r,coll)
  if dest is None:raise ValueError('No member collection')
  if len(ids)>self.member_limit(g,r) or len(set(ids))!=len(ids):raise ValueError(f'Too many or duplicate members (maximum {cap} slots including Selected when present)')
  old={value(m,key):m for m in records(dest)}
  allowed=dict(self.member_choices(g))
  if any(x not in allowed and x not in old for x in ids):raise ValueError('New roam members require digital channels with IP Site Connect enabled' if g=='RoamList' else 'Unsupported member')
  removed=[m for x,m in old.items() if x not in ids]
  if removed and self._references({uid(m) for m in removed},set(removed)):raise ValueError('A removed member is still referenced')
  if g=='ScanItems' and any(value(r,f) in set(old)-set(ids) for f in ('SP_PR1MEM','SP_PR2MEM','SP_DSGTXMEM')):raise ValueError('Remove/change priority or designated TX in CPS first')
  template=next((m for a in self.rows(g) for m in records(child(a,coll))),None)
  for m in records(dest):dest.remove(m)
  for mid in ids:
   m=old.get(mid)
   if m is None:
    if template is None:raise ValueError('No member template')
    m=clone_record(template);set_value(m,key,mid)
    if zkey:
     z=next(z for z,m0,p in self.zone_members() if uid(m0)==mid);set_value(m,zkey,uid(z))
   dest.append(m)
  reindex(dest)
 def _sort_contacts(self):
  # Persistent contact order only; UUIDs and nested records remain unchanged.
  group=self.group('PCRContacts')
  reindex(group,sort_key=lambda r:self.label('PCRContacts',r).casefold())
  return len(records(group))
 def _zone_order(self,i,ids):
  z=self.get('Zone',i)
  if value(z,'ZP_ZONETYPE')!='NORMAL':raise ValueError('Only normal zones support membership editing')
  dest=child(z,'ZoneItems');old={value(m,'ZP_PERSIT'):m for m in records(dest)}
  if not isinstance(ids,(list,tuple)) or len(ids)!=len(old) or set(ids)!=set(old):raise ValueError('Zone order must include each current member exactly once')
  for m in records(dest):dest.remove(m)
  for mid in ids:dest.append(old[mid])
  reindex(dest)
  return i
 def _move(self,i,zone):
  z,m,p=next((a for a in self.zone_members() if uid(a[2])==i), (None,None,None))
  if z is None:raise ValueError('Unknown channel')
  new=self.get('Zone',zone)
  if new is z:return
  if value(new,'ZP_ZONETYPE')!='NORMAL':raise ValueError('Use a normal zone')
  dest=child(new,'ZoneItems')
  if len(records(dest))>=160:raise ValueError('Zone limit reached')
  if any(self.label('ConventionalPersonality',p2).casefold()==self.label('ConventionalPersonality',p).casefold() for z2,m2,p2 in self.zone_members() if z2 is new):raise ValueError('Duplicate name in destination')
  if self._references({uid(m),uid(p)},{m,p}):raise ValueError('Channel is referenced by other records; remove these references before moving')
  old=m.getparent();old.remove(m);dest.append(m);reindex(old);reindex(dest)
 def _reorder(self,g,i,direction):
  if direction not in (-1,1):raise ValueError('Invalid direction')
  if g not in ('ConventionalPersonality','Zone','ScanItems','RoamList','PCRContacts','DigitalRXGroupList'):raise ValueError('Reordering this system type is not verified')
  r=self.get(g,i)
  if g=='ConventionalPersonality':r=next(m for z,m,p in self.zone_members() if uid(p)==i)
  p=r.getparent(); rs=records(p); j=rs.index(r); k=j+direction
  if not 0<=k<len(rs):return
  target=rs[k];p.remove(r);p.insert(p.index(target)+(1 if direction==1 else 0),r);reindex(p)
 def _general_outer(self,changes=None):
  # Authorize only two expected WorkingCodeplug text mirrors. No tree rewrite,
  # no serial/model change, and never silently repair an existing mismatch.
  import re
  from xml.sax.saxutils import escape
  from lxml import etree as ET
  outer=self.doc.outer_xml
  if not self.general_original:return outer
  if changes is None:
   rec=records(self.doc.groups['GeneralSettings'])[0]
   changes={f:value(rec,f) for f in self.general_original if value(rec,f)!=self.general_original[f]}
  for f,new in changes.items():
   tag={'RC_RADIOALIAS_CPS':'RadioAlias','RC_SUBSCRIBERID_CPS':'RadioId'}[f]
   nodes=self.doc.outer_root.xpath('//*[local-name()=$tag]',tag=tag)
   if len(nodes)!=1 or ET.QName(nodes[0].getparent()).localname!='WorkingCodeplug' or nodes[0].text!=self.general_original[f]:raise ValueError('General setting outer mirror missing or inconsistent: '+tag)
   t=tag.encode('ascii');pattern=re.compile(b'(<'+t+b'>)([^<]*)(</'+t+b'>)')
   if len(pattern.findall(outer))!=1:raise ValueError('Unsupported outer mirror XML layout: '+tag)
   n=namecheck(new) if f=='RC_RADIOALIAS_CPS' else integer(new,1,16776415)
   outer=pattern.sub(lambda m:m[1]+escape(n).encode('utf-8')+m[3],outer,count=1)
  return outer
 def save(self,path):
  dest=Path(path)
  if dest.resolve()==self.doc.source.resolve() or dest.exists():raise ValueError('Choose a new output file; no overwrite')
  self.doc.validate()
  expected_outer=self._general_outer()
  fd,tmp=tempfile.mkstemp(dir=dest.parent,suffix='.xctb')
  try:
   with os.fdopen(fd,'wb') as f:
    original_outer=self.doc.outer_xml
    try:
     self.doc.outer_xml=expected_outer
     f.write(self.doc.source_bytes if stable_fingerprint(self.doc.db)==self.original else self.doc.rebuild())
    finally:self.doc.outer_xml=original_outer
   after=XCTB(Path(tmp));after.validate()
   if stable_fingerprint(after.db)!=stable_fingerprint(self.doc.db):raise ValueError('DB round-trip mismatch')
   if DBNODE_PATTERN.sub(rb'\1HIDDEN\3',after.outer_xml)!=DBNODE_PATTERN.sub(rb'\1HIDDEN\3',expected_outer):raise ValueError('Unexpected outer metadata change')
   # Exclusive creation, even if destination appeared during verification.
   with dest.open('xb') as out:
    try:out.write(Path(tmp).read_bytes())
    except Exception:dest.unlink(missing_ok=True);raise
  finally:Path(tmp).unlink(missing_ok=True)
  self.saved_fingerprint=stable_fingerprint(self.doc.db)
  return dest
