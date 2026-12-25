"""Transactional CSV import for the offline Workbench. Never writes radio hardware."""
from __future__ import annotations
import csv
from pathlib import Path
from dataclasses import dataclass
from editor import BANDWIDTH_FIELD, SCHEMA, ADMIT, BOOL_FIELDS, KEY_FIELDS, ENUM, records, child, value, uid, stable_fingerprint, integer
from grid import Grid, COMMON, CHANNELS, MASKED, number

TEMPLATE_NOTE='KEEP ROW 1 HEADERS - start data on row 2 - leave this column blank'
TEMPLATE_FILENAME='CSV_Import_Template.csv'
META={'Action','Template','Record UUID','Matched fields','Category',TEMPLATE_NOTE}
ALIASES={'channel name':'Name','contact name':'Name','zone name':'Zone','rx frequency':'RX frequency (MHz)','tx frequency':'TX frequency (MHz)','rx freq':'RX frequency (MHz)','tx freq':'TX frequency (MHz)','rx frequency mhz':'RX frequency (MHz)','tx frequency mhz':'TX frequency (MHz)','timeslot':'Time slot','group number':'Group #','talkgroup':'Group #','talkgroup id':'Group #','contact id':'Call ID','scan list':'Scan / roam assignment','scan/roam list':'Scan / roam assignment','privacy key':'Privacy key (CPS alias)','ras key':'RAS key (CPS alias)','private call confirmed':'Private call confirmed (verify CPS)','data call confirmed':'Data call confirmed (verify CPS)','uuid':'Record UUID'}
REFS={'CP_UKPPERS':('PCRContacts',),'CP_TGLISTIT':('DigitalRXGroupList',),'CP_SCNROAMLISTIT':('ScanItems','RoamList'),'LCPSTLST_VCLSTIT':('CapacityPlusVoiceList',),'LCPSTLST_DTLSTIT':('CapacityPlusDataList',),'LCPSTLST_RXGRPLSTIT':('CapacityPlusRXGroupList',)}
MODES={'FM':'ANLGCONV','ANALOG':'ANLGCONV','ANLGCONV':'ANLGCONV','DMR':'DGTLCONV6PT25','DIGITAL':'DGTLCONV6PT25','DGTLCONV6PT25':'DGTLCONV6PT25'}
TYPES={'GROUP':'GRPCALL','GRPCALL':'GRPCALL','PRIVATE':'PRIVCALL','PRIVCALL':'PRIVCALL'}
MAX_BYTES=32*1024*1024
MAX_ROWS=10000
def read_csv(path):
 p=Path(path)
 if p.stat().st_size>MAX_BYTES:raise ValueError('CSV is too large (32 MiB limit)')
 with p.open(encoding='utf-8-sig',newline='') as f:
  rd=csv.reader(f,strict=True)
  try:headers=next(rd)
  except StopIteration:raise ValueError('CSV is empty')
  known={k.casefold():k for k in (*COMMON,*META)}
  headers=[ALIASES.get(h.strip().casefold(),known.get(h.strip().casefold(),h.strip())) for h in headers]
  if not headers or any(not h for h in headers) or len({h.casefold() for h in headers})!=len(headers):raise ValueError('Blank or duplicate CSV column names')
  if not {'Action','Record UUID'}.intersection(headers):raise ValueError('Missing CSV headers: keep row 1 with Action or Record UUID; data begins on row 2')
  rows=[]
  for line in rd:
   if not line or all(not c.strip() for c in line):continue
   if len(line)!=len(headers):raise ValueError(f'CSV line {rd.line_num}: column count does not match header')
   row=dict(zip(headers,line))
   if row.get(TEMPLATE_NOTE,'').strip():raise ValueError(f'CSV line {rd.line_num}: leave the template instruction column blank')
   rows.append((rd.line_num,row))
   if len(rows)>MAX_ROWS:raise ValueError('CSV exceeds 10,000 rows')
 if not rows:raise ValueError('CSV has no data rows')
 return rows

def _export_safe(s):
 s=str(s)
 return "'"+s if s.lstrip().startswith(('=','+','@')) or (s.lstrip().startswith('-') and number(s) is None) or s.startswith(('\r','\n','\t')) else s
def _same(old,new):
 if old is None:old=''
 return str(old)==new or _export_safe(old)==new

def _group(ed,s,default):
 if not s.strip():
  if default in SCHEMA:return default
  raise ValueError('Category is required')
 matches=[g for g,(label,_) in SCHEMA.items() if s.casefold() in (g.casefold(),label.casefold()) and g in ed.doc.groups]
 if len(matches)!=1:raise ValueError('Unknown category: '+s)
 return matches[0]

def _lookup(ed,groups,token,extra=()):
 token=token.strip()
 if token.casefold() in ('none','<clear>'):return 'NONE'
 matches=[]
 for g in groups:
  if g not in ed.doc.groups:continue
  for i,n in ed.choices(g):
   if token==i or token.casefold()==n.casefold():matches.append(i)
 matches+= [i for i,n in extra if token==i or token.casefold()==n.casefold()]
 if len(set(matches))!=1:raise ValueError(f'Reference is missing or ambiguous: {token!r}')
 return matches[0]

def _type(ed,r):
 ds=records(child(r,'DigitalCalls'))
 return value(ds[0],'DU_CALLTYPE') if len(ds)==1 else None

def _id_field(row):
 ids=[row[k].strip() for k in ('Call ID','Group #') if row.get(k,'').strip()]
 if not ids:return None
 vals={integer(i,1,16776415) for i in ids}
 if len(vals)!=1:raise ValueError('Call ID and Group # disagree')
 return next(iter(vals))

def _contact_by_number(ed,n,group_only):
 n=integer(n,1,16776415);matches=[]
 for c in ed.rows('PCRContacts'):
  ds=records(child(c,'DigitalCalls'))
  if len(ds)==1 and value(ds[0],'DU_CALLLSTID')==n and (not group_only or value(ds[0],'DU_CALLTYPE')=='GRPCALL'):matches.append(uid(c))
 if len(matches)!=1:raise ValueError('Call ID matches zero or multiple single-call contacts; supply TX contact name or UUID')
 return matches[0]

def _normalize(ed,g,i,f,s):
 s=s.strip()
 if s==MASKED:raise ValueError('Masked values cannot be imported')
 if f in BOOL_FIELDS or f=='CP_RXONLY':
  b={'true':'True','yes':'True','1':'True','on':'True','false':'False','no':'False','0':'False','off':'False'}
  if s.casefold() not in b:raise ValueError('Expected True/False (or Yes/No)')
  return b[s.casefold()]
 if f in ('RX_TONE','TX_TONE'):return '' if s.casefold() in ('none','csq','<clear>') else s
 if f==BANDWIDTH_FIELD:return ed.bandwidth_token(s)
 if f=='CP_TXPWR':return {'H':'HIGHPWR','HIGH':'HIGHPWR','L':'LOWPWR','LOW':'LOWPWR'}.get(s.upper(),s.upper())
 if f=='CP_SLTASSGMNT':return {'1':'SLOT1','2':'SLOT2','SLOT 1':'SLOT1','SLOT 2':'SLOT2'}.get(s.upper(),s.upper())
 if f=='CP_TXINHXPLEN':
  opts=ed.admit_choices([i])
  return next((k for k,v in opts.items() if s.casefold() in (k.casefold(),v.casefold())),s)
 if f=='CP_MYCALLADCRTR':return {'always':'ALWAYS','follow admit criteria':'FOLLOW_ADMIT_CRITERIA'}.get(s.casefold(),s)
 if f in KEY_FIELDS:return _lookup(ed,(),s,ed.key_choices(f))
 target=REFS.get(f.split(':')[-1])
 if target:return _lookup(ed,target,s)
 if f.startswith('DIGITAL_ID') or f=='RC_SUBSCRIBERID_CPS':return integer(s,1,16776415)
 return s

@dataclass
class Preview:
 before:object
 staged:object
 changes:list
 rows:int
 ignored_raw:int
 def commit(self,ed):
  if stable_fingerprint(ed.doc.db)!=self.before:raise ValueError('Codeplug changed since preview; import again')
  if not self.changes:return 0
  prior=ed.doc.db
  ed.restore(self.staged)
  try:ed.doc.validate()
  except Exception:ed.restore(prior);raise
  ed.undo_stack.append(prior)
  if len(ed.undo_stack)>12:ed.undo_stack.pop(0)
  return len(self.changes)

def preview_csv(ed,path,default_group=None):
 """Run the existing editor validation against an isolated DB; commit is one undo."""
 rows=read_csv(path);grid=Grid(ed);original=ed.doc.db;before=stable_fingerprint(original)
 staged=ed.snapshot();changes=[];prepared=[];seen=set();ignored_raw=0
 # Resolve existing identities against the original, before applying any changes.
 for ln,row in rows:
  try:
   identity=row.get('Record UUID','').strip();action=row.get('Action','').strip().casefold()
   if not action:action='update' if identity else ''
   if action not in ('update','add'):raise ValueError('Use Action=add or update when Record UUID is blank')
   g=_group(ed,row.get('Category',''),default_group)
   if action=='add' and identity:raise ValueError('Add rows must have an empty Record UUID')
   if action=='update':
    if not identity:
     name=row.get('Name','').strip()
     if not name:raise ValueError('Update without UUID needs Name')
     if g==CHANNELS:
      zone=row.get('Zone','').strip()
      if not zone:raise ValueError('Channel update without UUID needs Zone')
      identity=_lookup(ed,(g,),zone+' / '+name)
     else:identity=_lookup(ed,(g,),name)
    old=grid.bykey.get((g,identity))
    if old is None:raise ValueError('Record UUID does not belong to this category/codeplug')
    if (g,identity) in seen:raise ValueError('Duplicate update row for the same record')
    seen.add((g,identity))
   else:
    old=None
    if g not in ('Zone','PCRContacts',CHANNELS):raise ValueError('New CSV records supported for zones, contacts and conventional channels only')
   ignored_raw+=sum(k.startswith('Raw / ') and bool(v) for k,v in row.items())
   meaningful={k:v for k,v in row.items() if k not in META and not k.startswith('Raw / ') and v.strip() and (old is None or not _same(old.cells.get(k,''),v))}
   prepared.append((ln,g,action,identity,row,meaningful))
  except ValueError as e:raise ValueError(f'CSV line {ln}: {e}') from None
 # Contact and zone definitions before channel assignments (same file can refer to new records).
 priority={'Zone':0,'PCRContacts':1,CHANNELS:3}
 prepared.sort(key=lambda x:priority.get(x[1],2))
 ed.restore(staged)
 try:
  for ln,g,action,i,row,pending in prepared:
   try:
    if action=='add':
     name=row.get('Name','').strip()
     if not name:raise ValueError('New record requires Name')
     template=row.get('Template','').strip()
     args={'g':g,'name':name}
     if g==CHANNELS:
      if not template:raise ValueError('New channel requires an explicit Template (zone / name or UUID)')
      t=_lookup(ed,(g,),template);src=ed.get(g,t)
      mode=MODES.get(row.get('Mode','').strip().upper())
      if mode!=value(src,'CP_PERSTYPE'):raise ValueError('Mode must match template (FM/DMR)')
      if not row.get('RX frequency (MHz)','').strip() or not row.get('TX frequency (MHz)','').strip():raise ValueError('New channels require explicit RX and TX frequencies')
      # Even when the supplied frequencies happen to equal the template.
      if not ed.band:raise ValueError('Set the radio band before importing new channels')
      from editor import dec
      if any(not ed.band[0]<=dec(row[k])<=ed.band[1] for k in ('RX frequency (MHz)','TX frequency (MHz)')):raise ValueError('Frequency outside radio band')
      args.update(template=t,zone=_lookup(ed,('Zone',),row.get('Zone','')))
     elif g=='PCRContacts':
      typ=TYPES.get(row.get('Call type','').strip().upper() or ('GROUP' if row.get('Group #','').strip() else ''))
      if typ is None:raise ValueError('New contact requires Call type Group or Private')
      if typ=='PRIVCALL' and row.get('Group #','').strip():raise ValueError('Private contact does not have a Group #')
      options=[c for c in ed.rows(g) if _type(ed,c)==typ and not any(records(a) for a in c if a.get('Name')!='DigitalCalls')]
      t=_lookup(ed,(g,),template) if template else uid(options[0]) if options else None
      if t is None or _type(ed,ed.get(g,t))!=typ:raise ValueError('No matching contact template; create a matching type in CPS')
      args.update(template=t,call_id=_id_field(row))
     else:
      t=_lookup(ed,(g,),template) if template else next((uid(z) for z in ed.rows(g) if value(z,'ZP_ZONETYPE')=='NORMAL'),None)
      if t is None:raise ValueError('No normal zone template')
      args.update(template=t)
     i=ed._add(**args);changes.append(f'Line {ln}: add {SCHEMA[g][0]} / {name}')
     pending={k:v for k,v in pending.items() if k not in ('Name','Zone','Mode','Call type') and not (g=='PCRContacts' and k in ('Call ID','Group #'))}
    r=ed.get(g,i);fields=ed.fields(g,r)
    mapping={label:f for f,(label,v) in fields.items()}
    mapping['Name']=SCHEMA[g][1]
    if g=='PCRContacts' and 'DIGITAL_ID' in fields:mapping['Call ID']='DIGITAL_ID';mapping.update({'Group #':'DIGITAL_ID'} if _type(ed,r)=='GRPCALL' else {})
    edit={}
    for k,s in pending.items():
     if k=='Zone' and g==CHANNELS:
      z=_lookup(ed,('Zone',),s)
      current=ed.owner(i)
      if current is None or uid(current)!=z:ed._move_channels([i],z);changes.append(f'Line {ln}: move {ed.label(g,r)} to zone')
      continue
     if k=='Mode' and g==CHANNELS:
      if MODES.get(s.strip().upper())!=value(r,'CP_PERSTYPE'):raise ValueError('Channel mode conversion is not supported; use a different template')
      continue
     if k=='Bandwidth (kHz)' and g==CHANNELS and value(r,'CP_PERSTYPE')=='DGTLCONV6PT25':
      if s.strip()!='12.5':raise ValueError('DMR bandwidth is fixed at 12.5 kHz')
      continue
     if k=='Call type' and g in ('PCRContacts',CHANNELS):
      target=r if g=='PCRContacts' else ed.get('PCRContacts',value(r,'CP_UKPPERS'))
      if TYPES.get(s.strip().upper())!=_type(ed,target):raise ValueError('Changing an existing call type is not supported')
      continue
     if g==CHANNELS and k in ('Call ID','Group #'):
      f='CP_UKPPERS';normalized=_contact_by_number(ed,s,k=='Group #')
     else:
      f=mapping.get(k)
      if f is None:raise ValueError('Column is not editable for this record: '+k)
      normalized=_normalize(ed,g,i,f,s)
     if f in edit and edit[f]!=normalized:raise ValueError('Conflicting columns for '+f)
     edit[f]=normalized
    edit={f:v for f,v in edit.items() if v!=fields[f][1]}
    if edit:
     ed._edit(g,i,edit)
     changes.append(f'Line {ln}: update {SCHEMA[g][0]} / {ed.label(g,ed.get(g,i))} — '+', '.join(fields[f][0] for f in edit))
   except (ValueError,KeyError,StopIteration) as e:raise ValueError(f'CSV line {ln}: {e}') from None
  ed.doc.validate()
  return Preview(before,ed.doc.db,changes,len(rows),ignored_raw)
 finally:ed.restore(original)

def write_template(path):
 # Empty rows are not imported. Illustrative header supports mixed add/update files.
 headers=[TEMPLATE_NOTE,'Action','Category','Record UUID','Template','Name','Radio alias','Radio ID','Zone','Mode','Bandwidth (kHz)','IP Site Connect','RX frequency (MHz)','TX frequency (MHz)','RX tone','TX tone','Power','Receive only','Color code','Time slot','Admit criteria','In-call criteria','Private call confirmed (verify CPS)','Data call confirmed (verify CPS)','TX contact','Call type','Call ID','Group #','QCII call format','Tone A (Hz)','Tone B (Hz)','Strip PL/DPL','Receive tone A (Hz)','Receive tone B (Hz)','Receive tone C (Hz)','Receive tone D (Hz)','Scan / roam assignment','RX group','Timeout (seconds)','Privacy enabled','Privacy key (CPS alias)','RAS enabled','RAS key (CPS alias)']
 with open(path,'x',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerow(headers)

def write_template_current(directory=None):
 """Create a fresh template directly in the working directory, never overwrite."""
 directory=Path.cwd() if directory is None else Path(directory)
 for n in range(1,10001):
  name=TEMPLATE_FILENAME if n==1 else f'{Path(TEMPLATE_FILENAME).stem}_{n}.csv'
  path=directory/name
  try:write_template(path)
  except FileExistsError:continue
  return path.resolve()
 raise ValueError('Too many existing CSV templates in this directory')
