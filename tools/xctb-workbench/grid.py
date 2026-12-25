"""Read-only spreadsheet projection of codeplug records. Never mutates the archive."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from collections import Counter
import re
from editor import BANDWIDTH_FIELD, bandwidth_label, SCHEMA, ADMIT, KEY_FIELDS, value, records, child, uid
CHANNELS='ConventionalPersonality'
ALL='*'
QC_CONTACTS='quick_call_contacts'
COMMON=['Category','Name','Radio alias','Radio ID','Zone','Mode','Bandwidth (kHz)','IP Site Connect','RX frequency (MHz)','TX frequency (MHz)','RX tone','TX tone','Power','Receive only','Color code','Time slot','Timeout (seconds)','Admit criteria','In-call criteria','Private call confirmed (verify CPS)','Data call confirmed (verify CPS)','Privacy enabled','Privacy key (CPS alias)','RAS enabled','RAS key (CPS alias)','TX contact','Call ID','Group #','Call type','QCII call format','Tone A (Hz)','Tone B (Hz)','Strip PL/DPL','Receive tone A (Hz)','Receive tone B (Hz)','Receive tone C (Hz)','Receive tone D (Hz)','Scan / roam assignment','RX group','Site ID','RSSI threshold (dBm)','Acceptable RSSI (dBm)','Roaming RSSI (dBm)']
MASKED='[protected]'
# Credentials are not part of a programming spreadsheet. Retain the fields but
# omit their values from the projection (and thus from search and copy).
SECRET=re.compile(r'PASSWORD|PASSWD|PASSPHRASE|MASTERKEY|SECRET|ENHPRI_PKEY$|RASDATA_RASKEY$|RC_CPPASSWORD$|(?:AUTH|ENCRYPTION|ENCRYPT|PRIVACY|RAS|ACCESS|SECURITY)(?:_?KEY|_?CODE|_?PIN)|(?:_?KEY|_?PIN)(?:VALUE|DATA)$|DTMFCLELL_(?:ACC|DEACC)CODE',re.I)
@dataclass
class Row:
 group:str
 id:str
 cells:dict
 numeric:dict
 @property
 def key(self):return (self.group,self.id)

def raw_cells(node, prefix='Raw / '):
 """Flatten actual Value attributes; indexed paths keep repeated children distinct."""
 out={}
 def walk(n,path):
  children=[a for a in n if a.get('Name') is not None]
  counts=Counter(a.get('Name') for a in children);seen=Counter()
  for a in children:
   name=a.get('Name');seen[name]+=1
   key=path+name+(f'[{seen[name]}]' if counts[name]>1 else '')
   v=a.get('Value')
   if v is not None:out[key]=MASKED if SECRET.search(name) and not name.upper().endswith(('ENABLE','ENABLED')) else v
   walk(a,key+'/')
 walk(node,prefix)
 return out

def number(s,base=10):
 try:
  n=Decimal(int(str(s),16)) if base==16 else Decimal(str(s))
  return n if n.is_finite() else None
 except (ValueError,InvalidOperation,TypeError):return None

class Grid:
 def __init__(self,ed):
  self.ed=ed
  self.rows=[]
  groups=[g for g in SCHEMA if g in ed.doc.groups]
  lookup={uid(r):(g,ed.label(g,r)) for g in groups for r in ed.rows(g)}
  bygroup={g:{uid(r):r for r in ed.rows(g)} for g in groups}
  zone_rows=ed.zone_members() if 'Zone' in groups and CHANNELS in groups else []
  owners={uid(p):ed.label('Zone',z) for z,m,p in zone_rows}
  channel_order=[p for z,m,p in zone_rows]
  if CHANNELS in groups:channel_order.extend(p for p in ed.rows(CHANNELS) if uid(p) not in owners)
  self.labels=lookup
  key_labels={f:dict(ed.key_choices(f)) for f in KEY_FIELDS}
  def resolved(s):
   if s in lookup:return lookup[s][1]
   return 'None' if s=='NONE' else s or ''
  def contact(c):
   ds=records(child(c,'DigitalCalls')) if c is not None else []
   allids=[value(d,'DU_CALLLSTID') for d in ds if value(d,'DU_CALLLSTID') is not None]
   groups=[value(d,'DU_CALLLSTID') for d in ds if value(d,'DU_CALLTYPE')=='GRPCALL' and value(d,'DU_CALLLSTID') is not None]
   types=[{'GRPCALL':'Group','PRIVCALL':'Private'}.get(value(d,'DU_CALLTYPE'),value(d,'DU_CALLTYPE') or '') for d in ds]
   return allids,groups,types
  for g in groups:
   for r in (channel_order if g==CHANNELS else ed.rows(g)):
    i=uid(r);cells={'Category':SCHEMA[g][0],'Name':ed.label(g,r)};numeric={}
    def ids_into(c):
     a,b,t=contact(c)
     for k,items in [('Call ID',a),('Group #',b),('Call type',t)]:
      cells[k]='; '.join(items)
      if k!='Call type' and items and number(items[0]) is not None:numeric[k]=number(items[0])
    for f,(label,v) in ed.fields(g,r).items():
     if f==SCHEMA[g][1] and g!='GeneralSettings':continue
     label='Call ID' if f=='DIGITAL_ID' else label
     if f=='CP_TXINHXPLEN':cells[label]=ADMIT.get(value(r,'CP_PERSTYPE'),{}).get(v,v)
     elif f=='CP_MYCALLADCRTR':cells[label]={'ALWAYS':'Always','FOLLOW_ADMIT_CRITERIA':'Follow Admit Criteria'}.get(v,v)
     elif f in KEY_FIELDS:cells[label]='None' if v=='NONE' else key_labels[f].get(v,'(unresolved CPS key alias)')
     else:cells[label]=resolved(v)
    if g==CHANNELS:
     cells['Zone']=owners.get(i,'')
     typ=value(r,'CP_PERSTYPE')
     cells['Mode']={'ANLGCONV':'FM','DGTLCONV6PT25':'DMR'}.get(typ,typ or '')
     bw=value(r,BANDWIDTH_FIELD)
     cells['Bandwidth (kHz)']=('12.5' if typ=='DGTLCONV6PT25' else (bandwidth_label(bw) or ('Unknown' if bw is not None else '')) if typ=='ANLGCONV' else '')
     ids_into(bygroup.get('PCRContacts',{}).get(value(r,'CP_UKPPERS')))
    if g=='PCRContacts':
     ids_into(r)
     if records(child(r,'QuikCallIICalls')):
      if not cells['Call type']:cells['Call type']='Quick Call II'
    if g in ('MDCSystems','PhoneSystems'):
     val=value(r,'MDCSYS_GRPID' if g=='MDCSystems' else 'CS_SYSGRPNUM')
     if val is not None:
      cells['Group #']=val
      n=number(val,16 if g=='MDCSystems' else 10)
      if n is not None:numeric['Group #']=n
    if g=='CapacityPlusSiteList':
     sites=[value(s,'LCPSTLST_SITEID') for s in records(child(r,'CapacityPlusSiteListItems'))]
     sites=[s for s in sites if s is not None]
     if sites:cells['Site ID']='; '.join(sites);numeric['Site ID']=number(sites[0])
    if g!='GeneralSettings':cells.update(raw_cells(r))
    self.rows.append(Row(g,i,cells,numeric))
  self.bykey={r.key:r for r in self.rows}
 @staticmethod
 def in_scope(r,group):
  return group==ALL or r.group==group or (group==QC_CONTACTS and r.group=='PCRContacts' and any(k.startswith('QCII call format') for k in r.cells))
 def columns(self,group=ALL):
  available={k for r in self.rows if self.in_scope(r,group) for k in r.cells}
  return [k for k in COMMON if k in available]+sorted(available-set(COMMON),key=str.casefold)
 def default_columns(self,group=ALL):
  cols=self.columns(group)
  return [k for k in cols if not k.startswith('Raw / ')]
 def search(self,group=ALL,query='',field=None):
  q=query.strip().casefold()
  hits=[]
  for row in self.rows:
   if not self.in_scope(row,group):continue
   if not q:hits.append((row,()));continue
   matches=tuple(k for k,v in row.cells.items() if (field is None or k==field) and v!=MASKED and q in str(v).casefold())
   if matches:hits.append((row,matches))
  return hits
 @staticmethod
 def sort(hits,column,reverse=False):
  def key(item):
   r=item[0];v=r.cells.get(column,'')
   n=r.numeric.get(column)
   textual=column in ('Name','Category','Zone','Mode','TX contact','Call type','Power','Scan / roam assignment','RX group') or column.upper().endswith(('ALIAS','NAME'))
   if n is None and not textual:n=number(v)
   return (0,n) if n is not None else (1,str(v).casefold())
  filled=[h for h in hits if h[0].cells.get(column,'') not in ('',None)]
  empty=[h for h in hits if h[0].cells.get(column,'') in ('',None)]
  return sorted(filled,key=key,reverse=reverse)+empty

def editable_field(ed,group,identity,column):
 """Resolve a visible grid column to an existing validated edit field."""
 r=ed.get(group,identity);fields=ed.fields(group,r)
 if column=='Name':return SCHEMA[group][1]
 if column=='Zone' and group==CHANNELS:return 'MOVE_ZONE'
 if group=='PCRContacts' and 'DIGITAL_ID' in fields:
  if column=='Call ID':return 'DIGITAL_ID'
  if column=='Group #' and fields['DIGITAL_ID'][0]=='Group # / Call ID':return 'DIGITAL_ID'
 return next((f for f,(label,_) in fields.items() if label==column),None)


def write_csv(path,rows,hits,*,overwrite=False):
 """Exclusive by default; explicitly confirmed overwrite replaces only a complete CSV."""
 import csv, os, tempfile
 from pathlib import Path
 # CSV can be opened in spreadsheets, so avoid formula execution on imported text.
 def safe(v):
  v=str(v)
  if v.lstrip().startswith(('=','+','@')) or (v.lstrip().startswith('-') and number(v) is None) or v.startswith(('\r','\n','\t')):return "'"+v
  return v
 keys=set(k for row in rows for k in row.cells)
 cols=[k for k in COMMON if k in keys]+sorted(keys-set(COMMON),key=str.casefold)
 def emit(f):
  writer=csv.writer(f);writer.writerow(['Record UUID','Matched fields',*cols])
  for r in rows:writer.writerow([safe(r.id),safe('; '.join(hits.get(r.key,()))),*(safe(r.cells.get(c,'')) for c in cols)])
 if not overwrite:
  with open(path,'x',newline='',encoding='utf-8-sig') as f:emit(f)
  return
 dest=Path(path)
 fd,tmp=tempfile.mkstemp(dir=dest.parent,prefix='.'+dest.name+'.',suffix='.tmp')
 try:
  with os.fdopen(fd,'w',newline='',encoding='utf-8-sig') as f:emit(f)
  os.replace(tmp,dest)
 finally:Path(tmp).unlink(missing_ok=True)
