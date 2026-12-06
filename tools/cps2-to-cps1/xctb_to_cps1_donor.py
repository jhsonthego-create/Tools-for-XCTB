#!/usr/bin/env python3
"""CPS2 to CPS1 donor XML migration, v1.2 (GEMSTONE schema family).

Reproduces the offline migration accepted in CPS16 in prior testing, including
all three verified Error #1106 enum translations. Input is the populated,
decoded populated donor and CPS2 source. The original XPR5550 pair is the regression baseline.
Accepts a DBNode XML directly or an XCTB via your existing motorola_decoder.py.
Outputs XML for the user's existing local encoder, not a signed CTB.
Preserves the donor security partition; does not import source credentials.
Not a lossless migration. Review all settings before writing to any radio.
"""
import argparse
import collections as C
import copy
import csv
import hashlib
import importlib.util
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as E

T='{http://www.w3.org/2001/XMLSchema-instance}type'


def main():
 p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
 p.add_argument('source',type=pathlib.Path,help='CPS2 XCTB, CTB2, MatrixRadio XML or DBNode XML')
 p.add_argument('donor',type=pathlib.Path,help='Decoded populated CPS1 donor XML')
 p.add_argument('--outdir',type=pathlib.Path,default=pathlib.Path('migration_output'))
 p.add_argument('--decoder',type=pathlib.Path,default=None,help='Path to your existing motorola_decoder.py for XCTB input')
 p.add_argument('--allow-untested',action='store_true',help='Legacy compatibility switch; untested source versions now warn automatically')
 args=p.parse_args()
 out=args.outdir.resolve()
 outputs=[out/n for n in ('CODEPLUG.ctb.xml','migration_review.csv','channel_inventory.csv','migration_summary.json')]
 inputs={args.source.resolve(),args.donor.resolve()}
 if args.decoder: inputs.add(args.decoder.resolve())
 if any(x.resolve() in inputs or x.exists() for x in outputs):
  p.error('Output already exists or would overwrite an input. Choose a fresh --outdir.')
 root=E.parse(args.donor).getroot()
 if root.tag!='LTD_CODEPLUG' or not root.get('VERSION') or not root.findtext('.//RS_MODELNUM'):
  p.error('Expected LTD_CODEPLUG donor XML with a native version and model.')
 donor_model=root.findtext('.//RS_MODELNUM'); donor_version=root.get('VERSION')
 if (donor_model,donor_version)!=('M28JQN9KA1AN','14.00.13'):
  print('WARNING: untested donor model/schema:',donor_model,donor_version,file=sys.stderr)
 app=root.find('APP_PARTITION')
 original_security=copy.deepcopy(root.find('SECURITY_PARTITION'))
 if app is None or original_security is None: p.error('Donor lacks required partitions.')
 print('[1/4] Reading source and donor',flush=True)
 source_model=None; source_firmware=None; source_data_model=None
 suffix=args.source.suffix.lower()
 if suffix in ('.xctb','.ctb2') or (suffix=='.xml' and E.parse(args.source).getroot().tag=='MatrixRadio'):
  decoder=args.decoder or pathlib.Path(__file__).with_name('motorola_decoder.py')
  if not decoder.is_file(): p.error('Missing motorola_decoder.py')
  spec=importlib.util.spec_from_file_location('local_motorola_decoder',decoder)
  mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
  source_raw=args.source.read_bytes()
  if suffix=='.xctb': xml,radio,details=mod.decode_xctb(source_raw)
  elif suffix=='.ctb2': xml,radio,details=mod.decode_ctb2(source_raw)
  else: xml=source_raw;radio=mod.verify_matrixradio(xml);details={'FORMAT':'MatrixRadio XML'}
  source_model=mod.child_text(radio,'ModelNumber')
  working=mod.first_child(radio,'WorkingCodeplug')
  source_firmware=mod.child_text(working,'FirmwareVersion')
  source_data_model=details.get('DATA_MODEL')
  _,dbxml,_=mod.extract_dbnode(radio,xml,str(args.source),hashlib.sha256(source_raw).hexdigest(),details['FORMAT'],details)
  db=E.fromstring(dbxml)
 else:
  db=E.parse(args.source).getroot()
 if db.tag!='DBNode': p.error('Expected DBNode or MatrixRadio XML.')
 if db.get('OriginalVersion')!='R24.21.04':
  print('WARNING: untested source schema',db.get('OriginalVersion'),file=sys.stderr)
 if source_model and source_model!='M28JQN9WA1AN':
  print('WARNING: untested source model',source_model,file=sys.stderr)
 src=next(x for x in db if x.tag.endswith('DBNode'))
 print('[2/4] Migrating records and references',flush=True)
 rec=lambda n:[x for x in next((c for c in src if c.get('Name')==n),[]) if x.get(T)=='Record']
 vals=lambda r:{x.get('Name'):x.get('Value') for x in r if x.get('Name') and x.get('Value') is not None}
 refs=lambda r:{x.get('Name'):x for x in r if x.get(T)=='DBRefField'}
 sub=lambda r,n:[x for x in next((c for c in r if c.get('Name')==n),[]) if x.get(T)=='Record']
 oldgroups={g.tag:copy.deepcopy(g) for g in app}; issues=[];counts=C.Counter(); unsupported=C.Counter(); mapped=C.Counter()
 required=('CNV_PER_CMP_TYPE_GRP','ZN_PER_ASGN_DLH_TYPE_GRP','DIGITAL_UCL_DLH_TYPE_GRP','QCII_UCL_DLH_TYPE_GRP','ANALOG_UCL_DLH_TYPE_GRP','CAPACITY_PLUS_UCL_DLH_TYPE_GRP','SCAN_PER_DLH_TYPE_GRP','ST_SRCH_DLH_TYPE_GRP','RX_TG_LIST_DLH_TYPE_GRP')
 absent=[k for k in required if k not in oldgroups or len(oldgroups[k])==0]
 if absent: p.error('Donor lacks populated native groups: '+', '.join(absent))
 if not rec('ConventionalPersonality'): p.error('Source has no supported conventional personalities.')
 if not rec('Zone'): p.error('Source has no zone records.')
 ch0=rec('ConventionalPersonality'); native=oldgroups['CNV_PER_CMP_TYPE_GRP']
 # The public build has no cross-radio authorization translation. Refuse the
 # entire migration, rather than silently omitting or weakening protected channels.
 def enabled(value):
  return str(value or '').strip().casefold() not in ('','0','false','none')
 protected=[]
 for record in ch0:
  v=vals(record)
  if any(enabled(v.get(k)) for k in ('CP_VOICEPRIVACYEN','CP_RASDATAITEM','CP_VERTEXPRIVACYENABLE','CP_FIXEDPRIVACYKEYDECRYPTIONENABLE')):
   protected.append(record)
 if protected:
  p.error(f'{len(protected)} source channel records require destination authorization/privacy mapping. No output written; use the local inventory and supported CPS configuration workflow.')

 modes={vals(r).get('CP_PERSTYPE') for r in ch0}
 native_modes={r.findtext('CP_PERSTYPE') for r in native}
 if modes-native_modes: p.error('Donor lacks native channel prototypes for '+', '.join(sorted(str(m) for m in modes-native_modes))+'. Save a populated donor with these modes in CPS first.')
 # Never assume the destination supports frequencies or record counts from a different model.
 from decimal import Decimal, InvalidOperation
 try:
  lo=Decimal(root.findtext('.//RS_BANDMINFREQ')); hi=Decimal(root.findtext('.//RS_BANDMAXFREQ'))
  if lo<=0 or hi<lo: raise ValueError('Invalid donor band')
  for r in ch0:
   v=vals(r)
   for k in ('CP_RXFREQ','CP_TXFREQ'):
    f=Decimal(v[k]);
    if not f.is_finite() or not lo<=f<=hi: p.error('Source frequency outside donor band: '+v.get('CP_CNVPERSALIAS','?')+' '+k+' '+str(f)+' MHz; donor '+str(lo)+'-'+str(hi)+' MHz')
 except (InvalidOperation,TypeError,KeyError) as e: p.error('Cannot verify donor band/source frequencies: '+str(e))
 cap=root.findtext('.//FD_MAXCONVPERQTY')
 if cap and cap.isdigit() and len(ch0)>int(cap): p.error('Source exceeds donor conventional personality capacity.')
 zcap=root.findtext('.//FD_MAXZNCHQTY')
 if zcap and zcap.isdigit():
  for z in rec('Zone'):
   if len(sub(z,'ZoneItems'))>int(zcap): p.error('Zone exceeds donor channel capacity: '+vals(z).get('ZP_ZONEALIAS','?'))

 def note(kind,location,field,reason):issues.append((kind,location,field,reason))
 def getg(n):return app.find(n)
 def reset(g):g[:]=[]
 def renum(r,lid,mid=None):
  for x in r.iter():
   if 'ListID' in x.attrib:x.set('ListID',str(lid))
   if mid is not None and 'ListLetID' in x.attrib:x.set('ListLetID',str(mid))
 def setv(r,k,v):
  e=r.find(k)
  if e is not None:e.text=str(v)
 def ref(r,k,typ,idx):
  e=r.find(k)
  if e is not None:
   if 'TypeID' in e.attrib:e.set('TypeID',typ)
   e.text=str(idx)
  setv(r,k+'TYPE',typ);setv(r,k+'ID',idx)
 def scalar(r,s,loc,skip=(),only=None):
  for f in s:
   k=f.get('Name');v=f.get('Value');
   if f.get(T)!='DBField' or k is None or v is None or k in skip:continue
   # Security material, hardware and feature enablement are not migrated.
   if re.search(r'RAS|PRVC|PRIVACY|PASSWORD|PSWD|CRYPT|KEYID|KEYSET|KEYVAL|AES|AUTH',k,re.I):continue
   if only is not None and k not in only:continue
   e=r.find(k)
   if e is None:unsupported[k]+=1;continue
   if 'TypeID' in e.attrib:continue
   if v in ('True','False'):v='1' if v=='True' else '0'
   if k in ('CP_TXFREQ','CP_RXFREQ'):
    try:v=f'{float(v):.6f}'
    except ValueError:note('invalid',loc,k,'frequency not numeric');continue
   e.text=v;mapped[k]+=1
 # Use exact donor record where possible, otherwise same-mode record. New IDs avoid all old IDs.
 cn='CNV_PER_CMP_TYPE_GRP'; old=oldgroups[cn]; ch=rec('ConventionalPersonality');
 def norm(v):return re.sub(r'[^a-z0-9]','',v.casefold())
 def sig(d):
  try:return (norm(d.get('CP_CNVPERSALIAS','')),d.get('CP_PERSTYPE'),round(float(d.get('CP_RXFREQ','0')),6),round(float(d.get('CP_TXFREQ','0')),6))
  except:return ('invalid',)
 oldby=C.defaultdict(list); oldvals=lambda r:{x.tag:x.text or '' for x in r}
 for r in old:oldby[sig(oldvals(r))].append(r)
 used=set(); uid={}; dst={}; src_to_old={}; old_to_new={}; nextid=max(int(r.get('ListID')) for r in old)+1
 # choose clean native template with no enabled privacy/RAS for unmatched channels
 protos={}
 for r in old:
  m=r.findtext('CP_PERSTYPE'); ras=r.find('CP_RASDATAITEM')
  if r.findtext('CP_VOICEPRIVACYEN')=='0' and (ras is None or ras.get('TypeID')=='NONE'):protos.setdefault(m,r)
 newg=getg(cn);reset(newg)
 for s in ch:
  v=vals(s);m=v['CP_PERSTYPE']; loc=v['CP_CNVPERSALIAS']; candidates=oldby[sig(v)]; match=next((r for r in candidates if r.get('ListID') not in used),None)
  if match is None:
   if m not in protos: p.error('No compatible native channel prototype for mode '+str(m))
   r=copy.deepcopy(protos[m]); lid=str(nextid);nextid+=1;counts['new_channels']+=1
   # Do not inherit an unrelated channel's key or authorization assignment.
   for k in ('CP_RASDATAITEM','CP_ENHCPRVCYIT','CP_AESPRVCYIT'):ref(r,k,'NONE',0)
   setv(r,'CP_VOICEPRIVACYEN','0');note('review',loc,'security','New channel uses native non-private donor prototype; authorization settings not imported.')
  else:
   r=copy.deepcopy(match);lid=match.get('ListID');used.add(lid);old_to_new[lid]=lid;counts['matched_channels']+=1
  renum(r,lid);scalar(r,s,loc,skip={'CP_PERSTYPE'});uid[s.get('UUID')]=lid;dst[s.get('UUID')]=r;newg.append(r)
  # Preserve native security field values, but clear stale relationships to replaced programming lists before rebuilding.
  for k in ('CP_UKPPERS','CP_TGLISTIT','CP_SCANPERSLISTIT','CP_SCNROAMLISTIT'):ref(r,k,'NONE',0)
  # Other cross-references are not imported from a different hardware generation.
  for k,x in refs(s).items():
   if k not in ('CP_UKPPERS','CP_TGLISTIT','CP_SCNROAMLISTIT') and x.get('ReferSetName') and not re.search(r'PRVC|RAS|AES|KEY|AUTH',k):note('unmapped_reference',loc,k,'Retained destination-native setting; source reference not translated.')
 # linked-list helper: clone native list header/member structure; all pointer and identity attributes rebuilt

 def mklist(gname,base,lid,entries):
  g=getg(gname); exemplar=base; r=copy.deepcopy(exemplar);r[:]=[copy.deepcopy(exemplar[0])];renum(r,lid);h=r[0]; member=next((x for x in exemplar[1:] if 'ListLetID' in x.attrib),None)
  if member is None:member=next((x for y in oldgroups[gname] for x in y[1:] if 'ListLetID' in x.attrib),None)
  if member is None and entries: p.error('Donor lacks native member prototype in '+gname)
  typ=member.tag if member is not None else 'NULL'; n=len(entries)
  setv(h,h.tag+'_FTLLISHTYPE',typ if n else 'NULL');setv(h,h.tag+'_FTLLISHID',0)
  for i,entry in enumerate(entries):
   m=copy.deepcopy(member);renum(m,lid,i);setv(m,typ+'_NTLLISHTYPE',typ if i+1<n else 'NULL');setv(m,typ+'_NTLLISHID',i+1 if i+1<n else 0);entry(m);r.append(m)
  g.append(r);return r
 # digital contact lists; source nested calls are flattened to CPS1 native entries
 contactmaps={};contactrows=[]
 for sn,gn,aliasfield in [('DigitalCalls','DIGITAL_UCL_DLH_TYPE_GRP','DU_CALLALIAS'),('QuikCallIICalls','QCII_UCL_DLH_TYPE_GRP','QU_CALLENTRYALIAS'),('MDCCalls','ANALOG_UCL_DLH_TYPE_GRP','AU_CALLALIAS'),('CapacityPlusCalls','CAPACITY_PLUS_UCL_DLH_TYPE_GRP','CAPPLUSUCL_CALLALIAS')]:
  g=getg(gn);base=oldgroups[gn][0]; items=[];reset(g)
  for c in rec('PCRContacts'):
   alias=vals(c).get('ContactName','')
   for call in sub(c,sn):
    i=len(items); contactmaps[(sn,c.get('UUID'))]=str(i);contactmaps[(sn,call.get('UUID'))]=str(i)
    def apply(m,call=call,alias=alias,sn=sn):
     scalar(m,call,alias);setv(m,aliasfield,alias)
     if sn=='DigitalCalls':
      typ=vals(call).get('DU_CALLTYPE');setv(m,'DU_CALLTYPEPART1',{'GRPCALL':'1','PRIVCALL':'0','ALLCALL':'0'}.get(typ,m.findtext('DU_CALLTYPEPART1')));setv(m,'DU_CALLTYPEPART2','1' if typ=='ALLCALL' else '0')
      ref(m,'DU_RVRTPERS','SELECTED',0)
     if sn=='MDCCalls':
      try:setv(m,'AU_CALLLSTID',f'{int(vals(call)["AU_CALLLSTID"]):04X}')
      except:pass
    items.append(apply);contactrows.append((sn,alias,i))
  mklist(gn,base,0,items);counts[sn]=len(items)
 # unsupported special contact types retained in original donor, explicitly report
 for sn in ('FiveToneCalls','PhoneCalls'):
  counts[sn+'_not_migrated']=sum(len(sub(c,sn)) for c in rec('PCRContacts'))
  note('not_migrated',sn,'contacts','Source special contact records not migrated; donor native records retained.')
 # zones: preserve native special channel pool header, use all source members in source order.
 zoneuuid={};memberuuid={};gn='ZN_PER_ASGN_DLH_TYPE_GRP';g=getg(gn);reset(g);bases=oldgroups[gn];
 for i,s in enumerate(rec('Zone')):
  v=vals(s);alias=v['ZP_ZONEALIAS']; ispool=alias=='Channel Pool'; base=next((x for x in bases if x[0].findtext('ZP_ZONEALIAS')==alias),bases[0] if ispool or len(bases)==1 else bases[1]); entries=[]
  for m in sub(s,'ZoneItems'):
   target=vals(m).get('ZP_PERSIT'); lid=uid.get(target)
   if lid is None:note('missing',alias,'ZP_PERSIT','Source UUID unresolved');continue
   memberuuid[m.get('UUID')]=lid
   entries.append(lambda r,lid=lid:ref(r,'ZP_PERSIT','CNV_PER_CMP_TYPE',lid))
  z=mklist(gn,base,i,entries);setv(z[0],'ZP_ZONEALIAS',alias);setv(z[0],'ZP_ZI',i+1);zoneuuid[s.get('UUID')]=str(i);counts['zone_members']+=len(entries)
 counts['zones']=len(g)
 # scan and roam lists; UUID of source zone member resolves to the destination channel ID
 listmap={}
 for sn,gn,ss,prefix,field,subname in [('ScanItems','SCAN_PER_DLH_TYPE_GRP','SP_SCANLISTALIAS','SP','SP_CNVPERCOMP','ScanListItems'),('RoamList','ST_SRCH_DLH_TYPE_GRP','SSP_SCANLISTALIAS','SSP','SSP_CNVPERCOMP','RoamListItems')]:
  g=getg(gn);reset(g);bases=oldgroups[gn];
  for i,s in enumerate(rec(sn)):
   alias=vals(s)[ss];base=next((x for x in bases if x[0].findtext(ss)==alias),bases[0]); entries=[]; mids={}
   for m in sub(s,subname):
    lid=memberuuid.get(vals(m).get(field));
    if lid is None:note('missing',alias,field,'Source zone-member UUID unresolved');continue
    mids[m.get('UUID')]=len(entries);entries.append(lambda r,lid=lid:ref(r,field,'CNV_PER_CMP_TYPE',lid))
   r=mklist(gn,base,i,entries);h=r[0];scalar(h,s,alias);setv(h,ss,alias)
   if sn=='ScanItems':
    for k in ('SP_PR1MEM','SP_PR2MEM','SP_DSGTXMEM'):
     x=refs(s).get(k);v=x.get('Value') if x is not None else 'NONE';
     if v in mids:ref(h,k,'SCAN_PER_DLL_TYPE',mids[v])
     elif v=='SELECTED':ref(h,k,'SELECTED',65535 if k!='SP_DSGTXMEM' else 0)
     else:ref(h,k,'NONE',0)
   listmap[s.get('UUID')]=(r[0].tag,i);counts[sn+'_members']+=len(entries)
  counts[sn]=len(g)
 # receive groups
 rxmap={};gn='RX_TG_LIST_DLH_TYPE_GRP';g=getg(gn);reset(g);bases=oldgroups[gn]
 for i,s in enumerate(rec('DigitalRXGroupList')):
  alias=vals(s).get('RXTG_RXTGLISTALIAS','');entries=[]
  for m in sub(s,'DigitalRXGroupListItems'):
   d=contactmaps.get(('DigitalCalls',vals(m).get('RXTG_DGUCLCOMP')))
   if d is None:note('missing',alias,'RXTG_DGUCLCOMP','Contact reference unresolved');continue
   entries.append(lambda r,d=d:ref(r,'RXTG_DGUCLCOMP','DIGITAL_UCL_DLL_TYPE',d))
  r=mklist(gn,bases[0],i,entries);scalar(r[0],s,alias);setv(r[0],'RXTG_RXTGLISTALIAS',alias);rxmap[s.get('UUID')]=i;counts['rx_group_members']+=len(entries)
 counts['rx_groups']=len(g)
 # reattach channel references to migrated lists/contacts
 for s in ch:
  r=dst[s.get('UUID')]; v=vals(s); rr=refs(s);alias=v['CP_CNVPERSALIAS']
  for field,table,typ in [('CP_UKPPERS',contactmaps,'DIGITAL_UCL_DLL_TYPE'),('CP_TGLISTIT',rxmap,'RX_TG_LIST_DLH_TYPE')]:
   x=rr.get(field); val=x.get('Value') if x is not None else 'NONE';d=table.get(('DigitalCalls',val)) if field=='CP_UKPPERS' else table.get(val)
   if d is not None:ref(r,field,typ,d);counts[field]+=1
   elif val not in ('NONE','SELECTED','',None):note('unresolved',alias,field,'Source contact/group not mapped')
  x=rr.get('CP_SCNROAMLISTIT');val=x.get('Value') if x is not None else 'NONE';d=listmap.get(val)
  if d:
   ref(r,'CP_SCNROAMLISTIT',*d);ref(r,'CP_SCANPERSLISTIT',*d);counts['channel_scan_roam_refs']+=1
  elif val not in ('NONE','SELECTED','',None):note('unresolved',alias,'CP_SCNROAMLISTIT','Source list not mapped')
 # fix stale donor global refs to removed channels or contacts (no security/hardware changes)
 newids=set(uid.values());
 for group in app:
  if group.tag in {cn,'ZN_PER_ASGN_DLH_TYPE_GRP','SCAN_PER_DLH_TYPE_GRP','ST_SRCH_DLH_TYPE_GRP','RX_TG_LIST_DLH_TYPE_GRP','DIGITAL_UCL_DLH_TYPE_GRP','QCII_UCL_DLH_TYPE_GRP','ANALOG_UCL_DLH_TYPE_GRP','CAPACITY_PLUS_UCL_DLH_TYPE_GRP'}:continue
  for r in group.iter():
   for e in list(r):
    typ=e.get('TypeID');v=e.text
    if typ=='CNV_PER_CMP_TYPE' and v not in newids:
     ref(r,e.tag,'SELECTED',0);note('donor_reference',group.tag,e.tag,'Removed donor-only channel reference replaced by SELECTED.')
    elif typ in ['DIGITAL_UCL_DLL_TYPE','RX_TG_LIST_DLH_TYPE','SCAN_PER_DLH_TYPE','ST_SRCH_DLH_TYPE','QCII_UCL_DLL_TYPE','ANALOG_UCL_DLL_TYPE','CAPACITY_PLUS_UCL_DLL_TYPE']:
     # Re-link donor setting by matching alias to source, not by old numeric ID.
     mapping={'DIGITAL_UCL_DLL_TYPE':('DIGITAL_UCL_DLH_TYPE_GRP','DU_CALLALIAS'),'QCII_UCL_DLL_TYPE':('QCII_UCL_DLH_TYPE_GRP','QU_CALLENTRYALIAS'),'ANALOG_UCL_DLL_TYPE':('ANALOG_UCL_DLH_TYPE_GRP','AU_CALLALIAS'),'CAPACITY_PLUS_UCL_DLL_TYPE':('CAPACITY_PLUS_UCL_DLH_TYPE_GRP','CAPPLUSUCL_CALLALIAS'),'RX_TG_LIST_DLH_TYPE':('RX_TG_LIST_DLH_TYPE_GRP','RXTG_RXTGLISTALIAS'),'SCAN_PER_DLH_TYPE':('SCAN_PER_DLH_TYPE_GRP','SP_SCANLISTALIAS'),'ST_SRCH_DLH_TYPE':('ST_SRCH_DLH_TYPE_GRP','SSP_SCANLISTALIAS')}
     gn,af=mapping[typ]; oldr=[(x, x.get('ListLetID') if 'DLL' in typ else x.get('ListID')) for y in oldgroups[gn] for x in (list(y)[1:] if 'DLL' in typ else [y[0]])];newr=[(x,x.get('ListLetID') if 'DLL' in typ else x.get('ListID')) for y in getg(gn) for x in (list(y)[1:] if 'DLL' in typ else [y[0]])];oldalias=next((x.findtext(af) for x,j in oldr if j==v),None);newid=next((j for x,j in newr if oldalias and x.findtext(af)==oldalias),None)
     if newid is not None:ref(r,e.tag,typ,newid)
     else:ref(r,e.tag,'NONE',0);note('donor_reference',group.tag,e.tag,'Donor-only list/contact reference cleared; no exact alias match.')
 # validate key requirements and write outputs; no signing or radio write.
 assert len(newg)==len(ch) and len(newids)==len(ch)
 assert len(getg('ZN_PER_ASGN_DLH_TYPE_GRP'))==len(rec('Zone'))
 assert E.tostring(root.find('SECURITY_PARTITION'))==E.tostring(original_security)
 assert root.findtext('.//RS_MODELNUM')==donor_model and root.get('VERSION')==donor_version
 for s in ch:
  r=dst[s.get('UUID')]; v=vals(s)
  for k in ('CP_CNVPERSALIAS','CP_PERSTYPE','CP_RXFREQ','CP_TXFREQ'):
   assert (float(r.findtext(k))==float(v[k]) if 'FREQ' in k else r.findtext(k)==v[k]),(k,v.get('CP_CNVPERSALIAS'))
 for gn in ['ZN_PER_ASGN_DLH_TYPE_GRP','SCAN_PER_DLH_TYPE_GRP','ST_SRCH_DLH_TYPE_GRP']:
  for r in getg(gn):
   for m in list(r)[1:]:
    assert all(e.text in newids for e in m if e.get('TypeID')=='CNV_PER_CMP_TYPE')
 counts['channels']=len(newg);counts['source_contact_records']=len(rec('PCRContacts'));counts['source_only_scalar_fields_observed']=len(unsupported)
 # CPS 16 Error #1106: translate only the three experimentally verified values.
 fixes = {'CP_TXCOMPUDPIPHEADEN': ('NONE', '0'),
          'CP_LOCATIONDATADELIVERYMODE': ('FOLLOW_CALL_DATA_SETTING', 'FOLLOW_DEVMEDFORINDDATACALL'),
          'CP_CBCHANNEL': ('NONCBCHANNEL', '0')}
 for r in newg:
  for k,(before,after) in fixes.items():
   e=r.find(k)
   if e is not None and e.text==before:
    e.text=after
    counts['enum_corrections']+=1
 E.indent(root,space='  ')
 raw=E.tostring(root,encoding='utf-8',short_empty_elements=True)
 E.fromstring(raw)
 # Do not create or overwrite files until the main validations pass.
 out.mkdir(parents=True, exist_ok=True)
 fname='CODEPLUG.ctb.xml'
 (out/fname).write_bytes(raw)
 with (out/'migration_review.csv').open('w',newline='',encoding='utf-8') as f:
  w=csv.writer(f);w.writerow(['category','record','field','detail']);w.writerows(issues);w.writerows(('source_field_no_native_name','channels and lists',k,f'{n} occurrences') for k,n in sorted(unsupported.items()))
 with (out/'channel_inventory.csv').open('w',newline='',encoding='utf-8') as f:
  w=csv.writer(f);w.writerow(['source_record','destination_id','alias','mode','rx_mhz','tx_mhz','source_rx_only']);
  for s in ch:
   v=vals(s);w.writerow([s.get('Name'),uid[s.get('UUID')],v['CP_CNVPERSALIAS'],v['CP_PERSTYPE'],v['CP_RXFREQ'],v['CP_TXFREQ'],v.get('CP_RXONLYEN')])
 print('[3/4] Validated XML and generated review reports',flush=True)
 summary={'source':str(args.source),'donor':str(args.donor),'source_version':db.get('OriginalVersion'),'source_model':source_model,'source_firmware':source_firmware,'source_data_model':source_data_model,'regression_pair':(source_model=='M28JQN9WA1AN' and donor_model=='M28JQN9KA1AN' and donor_version=='14.00.13' and db.get('OriginalVersion')=='R24.21.04'),'destination_version':root.get('VERSION'),'destination_model':root.findtext('.//RS_MODELNUM'),'counts':dict(counts),'xml_sha256':hashlib.sha256(raw).hexdigest(),'status':'OFFLINE REVIEW ONLY; not a lossless migration; CPS acceptance must be verified locally.'}
 (out/'migration_summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(summary,indent=2))
 print('[4/4] Output:',out/fname,flush=True)
 print('Review the XML or continue with the archive workflow. Do not write to a radio until settings have been independently validated.')

if __name__=='__main__':
 try:
  main()
 except (OSError,ValueError,KeyError,IndexError,StopIteration,AssertionError,AttributeError,E.ParseError) as e:
  sys.exit('Migration failed: '+str(e))
