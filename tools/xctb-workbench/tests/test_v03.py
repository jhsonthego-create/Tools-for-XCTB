"""v0.3 regressions: actual source archive, no RF or vendor CPS execution."""
import os,tempfile,unittest
from pathlib import Path
from editor import *
from grid import Grid,CHANNELS
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE to supported source')
class V03Tests(unittest.TestCase):
 def setUp(self):self.ed=Editor(SOURCE,('136','174'))
 def digital(self):return next(r for r in self.ed.rows(CHANNELS) if value(r,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(r,'CP_AESPRVCYIT')=='NONE')
 def test_admit_and_candidate_flags_roundtrip(self):
  e=self.ed;r=self.digital();i=uid(r)
  e.perform('edit',g=CHANNELS,i=i,changes={'CP_TXINHXPLEN':'MTCHCLRCD','CP_MYCALLADCRTR':'FOLLOW_ADMIT_CRITERIA','CP_PRVTCLSTPOP':'True','CP_DEVMEDFORINDDATACALL':'True'})
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'out.xctb';e.save(p);v=Editor(p);r=v.get(CHANNELS,i)
   for f,x in {'CP_TXINHXPLEN':'MTCHCLRCD','CP_MYCALLADCRTR':'FOLLOW_ADMIT_CRITERIA','CP_PRVTCLSTPOP':'True','CP_DEVMEDFORINDDATACALL':'True'}.items():self.assertEqual(value(r,f),x)
 def test_mode_rejection_and_mixed_bulk(self):
  e=self.ed;a=next(r for r in e.rows(CHANNELS) if value(r,'CP_PERSTYPE')=='ANLGCONV');b=self.digital();ids=[uid(a),uid(b)]
  state=stable_fingerprint(e.doc.db)
  self.assertNotIn('CP_PRVTCLSTPOP',e.bulk_fields(ids));self.assertEqual(set(e.admit_choices(ids)),{'ALWAYS','ONCHNNLFREE'})
  for f,x in [('CP_TXINHXPLEN','MTCHCLRCD'),('CP_PRVTCLSTPOP','True')]:
   with self.assertRaises(ValueError):e.perform('bulk_edit',ids=ids,changes={f:x})
   self.assertEqual(state,stable_fingerprint(e.doc.db))
  e.perform('bulk_edit',ids=ids,changes={'CP_TXINHXPLEN':'ONCHNNLFREE'})
  self.assertTrue(all(value(e.get(CHANNELS,i),'CP_TXINHXPLEN')=='ONCHNNLFREE' for i in ids))
 def test_existing_key_assignment_guard_and_roundtrip(self):
  e=self.ed;r=self.digital();i=uid(r)
  p=e.key_choices('PRIVACY_KEY')[0][0];k=e.key_choices('RAS_KEY')[0][0]
  before=stable_fingerprint(e.doc.groups['Security'])
  e.perform('edit',g=CHANNELS,i=i,changes={'CP_VOICEPRIVACYEN':'True','PRIVACY_KEY':p,'RAS_ENABLED':'True','RAS_KEY':k})
  r=e.get(CHANNELS,i)
  self.assertEqual(value(r,'CP_ENHCPRVCYIT'),p);self.assertEqual(value(r,'CP_RASDATAITEM'),k)
  self.assertEqual(stable_fingerprint(e.doc.groups['Security']),before)
  g=Grid(e);row=g.bykey[(CHANNELS,i)]
  self.assertEqual(row.cells['RAS enabled'],'True');self.assertEqual(row.cells['Privacy key (CPS alias)'],dict(e.key_choices('PRIVACY_KEY'))[p])
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'out.xctb';e.save(out);v=Editor(out)
   self.assertEqual(stable_fingerprint(v.doc.groups['Security']),before)
   self.assertEqual(value(v.get(CHANNELS,i),'CP_RASDATAITEM'),k)
  e.perform('edit',g=CHANNELS,i=i,changes={'RAS_ENABLED':'False','CP_VOICEPRIVACYEN':'False'})
  r=e.get(CHANNELS,i);self.assertEqual(value(r,'CP_RASDATAITEM'),'NONE');self.assertEqual(value(r,'CP_ENHCPRVCYIT'),p)
  e.undo();self.assertEqual(value(e.get(CHANNELS,i),'CP_RASDATAITEM'),k)
 def test_invalid_refs_and_atomic_rollback(self):
  e=self.ed;r=next(r for r in e.rows(CHANNELS) if value(r,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(r,'CP_RASDATAITEM')=='NONE');i=uid(r)
  state=stable_fingerprint(e.doc.db)
  for changes in ({'RAS_ENABLED':'True'},{'RAS_KEY':'not-a-ref'},{'CP_VOICEPRIVACYEN':'True','PRIVACY_KEY':'NONE'},{'PRIVACY_KEY':'not-a-ref'},{'CP_RASDATAITEM':'NONE'},{'CP_ENHCPRVCYIT':'NONE'}):
   with self.assertRaises(ValueError):e.perform('edit',g=CHANNELS,i=i,changes=changes)
   self.assertEqual(stable_fingerprint(e.doc.db),state)
 def test_zone_order_preserve_members_and_references(self):
  e=self.ed;z=next(z for z in e.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL' and len(e.zone_channel_ids(uid(z)))>=2);i=uid(z)
  old=e.zone_channel_ids(i);before=stable_fingerprint(e.doc.db)
  members={value(m,'ZP_PERSIT'):uid(m) for m in records(child(z,'ZoneItems'))}
  with self.assertRaises(ValueError):e.perform('zone_order',i=i,ids=old[:-1])
  self.assertEqual(before,stable_fingerprint(e.doc.db))
  e.perform('zone_order',i=i,ids=list(reversed(old)))
  self.assertEqual(e.zone_channel_ids(i),list(reversed(old)))
  self.assertEqual(members,{value(m,'ZP_PERSIT'):uid(m) for m in records(child(e.get('Zone',i),'ZoneItems'))})
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'zone.xctb';e.save(out);v=Editor(out);self.assertEqual(v.zone_channel_ids(i),list(reversed(old)))
  e.undo();self.assertEqual(stable_fingerprint(e.doc.db),before)
 def test_zone_copy_move_remove(self):
  e=self.ed;z=next(z for z in e.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL');a=e.perform('add',g='Zone',template=uid(z),name='Z03 Test A');b=e.perform('add',g='Zone',template=uid(z),name='Z03 Test B')
  i=e.perform('add',g=CHANNELS,template=uid(self.digital()),name='Z03 Test C',zone=a)
  self.assertIn(i,e.zone_channel_ids(a));e.perform('move',i=i,zone=b);self.assertNotIn(i,e.zone_channel_ids(a));self.assertIn(i,e.zone_channel_ids(b))
  e.perform('delete',g=CHANNELS,i=i);self.assertNotIn(i,e.zone_channel_ids(b))
 def test_general_alias_id_mirrors_and_undo(self):
  import re
  e=self.ed;r=e.rows('GeneralSettings')[0];i=uid(r);before=stable_fingerprint(e.doc.db);talker=value(r,'SURC_ALIASNAME_CPS')
  e.perform('edit',g='GeneralSettings',i=i,changes={'RC_RADIOALIAS_CPS':'Bench & Alias','RC_SUBSCRIBERID_CPS':'1234567'})
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'general.xctb';e.save(out);v=Editor(out);g=v.rows('GeneralSettings')[0]
   self.assertEqual(value(g,'RC_RADIOALIAS_CPS'),'Bench & Alias');self.assertEqual(value(g,'RC_SUBSCRIBERID_CPS'),'1234567')
   self.assertEqual(v.doc.outer_root.findtext('.//{*}RadioAlias'),'Bench & Alias');self.assertEqual(v.doc.outer_root.findtext('.//{*}RadioId'),'1234567')
   self.assertEqual(value(g,'SURC_ALIASNAME_CPS'),talker);self.assertEqual((v.doc.model,v.doc.serial),(e.doc.model,e.doc.serial))
   def mask(b):
    return re.sub(rb'(<(?:DBNodeCmpBytes|RadioId|RadioAlias)>)[^<]*(</(?:DBNodeCmpBytes|RadioId|RadioAlias)>)',rb'\1MASK\2',b)
   self.assertEqual(mask(v.doc.outer_xml),mask(e.doc.outer_xml))
  e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
  for changes in ({'RC_SUBSCRIBERID_CPS':'0'},{'RC_SUBSCRIBERID_CPS':'16777216'},{'RC_RADIOALIAS_CPS':'a'*17}):
   with self.assertRaises(ValueError):e.perform('edit',g='GeneralSettings',i=i,changes=changes)
   self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_contact_name_and_group_id_refresh(self):
  e=self.ed;c=next(c for c in e.rows('PCRContacts') if any(value(d,'DU_CALLTYPE')=='GRPCALL' for d in records(child(c,'DigitalCalls'))));i=uid(c)
  original=stable_fingerprint(e.doc.db)
  ids={value(d,'DU_CALLLSTID') for c in e.rows('PCRContacts') for d in records(child(c,'DigitalCalls'))};new=next(str(x) for x in range(1234000,1234999) if str(x) not in ids)
  e.perform('edit',g='PCRContacts',i=i,changes={'ContactName':'Bench Contact03','DIGITAL_ID':new})
  row=Grid(e).bykey[('PCRContacts',i)]
  self.assertEqual(row.cells['Name'],'Bench Contact03');self.assertEqual(row.cells['Call ID'],new);self.assertEqual(row.cells['Group #'],new)
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'contact.xctb';e.save(out);v=Editor(out);self.assertEqual(value(v.get('PCRContacts',i),'ContactName'),'Bench Contact03');self.assertEqual(value(records(child(v.get('PCRContacts',i),'DigitalCalls'))[0],'DU_CALLLSTID'),new)
  e.undo();self.assertEqual(stable_fingerprint(e.doc.db),original)
 def test_multi_call_contact_candidate(self):
  e=self.ed;c=next(c for c in e.rows('PCRContacts') if len(records(child(c,'DigitalCalls')))==1);i=uid(c);coll=child(c,'DigitalCalls')
  d=clone_record(records(coll)[0]);set_value(d,'DU_CALLLSTID','1234987');coll.append(d);reindex(coll)
  f='DIGITAL_ID:'+uid(d);self.assertIn(f,e.fields('PCRContacts',c))
  e.perform('edit',g='PCRContacts',i=i,changes={f:'1234988'})
  self.assertEqual(value(records(child(e.get('PCRContacts',i),'DigitalCalls'))[-1],'DU_CALLLSTID'),'1234988')
 def test_persistent_contact_sort(self):
  e=self.ed;before=stable_fingerprint(e.doc.db)
  other={k:stable_fingerprint(v) for k,v in e.doc.groups.items() if k!='PCRContacts'}
  def contents(r):return tuple(stable_fingerprint(n) for n in r)
  contacts={uid(r):contents(r) for r in e.rows('PCRContacts')}
  expected=[uid(r) for r in sorted(e.rows('PCRContacts'),key=lambda r:e.label('PCRContacts',r).casefold())]
  e.perform('sort_contacts')
  self.assertEqual([uid(r) for r in e.rows('PCRContacts')],expected)
  self.assertEqual(contacts,{uid(r):contents(r) for r in e.rows('PCRContacts')})
  self.assertEqual(other,{k:stable_fingerprint(v) for k,v in e.doc.groups.items() if k!='PCRContacts'})
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'sorted.xctb';e.save(out);v=Editor(out)
   self.assertEqual([uid(r) for r in v.rows('PCRContacts')],expected)
   self.assertEqual(contacts,{uid(r):contents(r) for r in v.rows('PCRContacts')})
  e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
class ControllerTest(unittest.TestCase):
 def test_zone_members_dispatch(self):
  from app import App
  class C:
   members=App.members
   g='Zone';i='zone-id'
   def zone_members_dialog(self,i):self.called=i
  c=C();c.members();self.assertEqual(c.called,'zone-id')
 def test_contact_doubleclick_dispatch(self):
  from app import App
  class Tree:
   def identify_column(self,*args):return '#1'
   def identify_row(self,*args):return 'r0'
  class C:
   double_row=App.double_row
   tree=Tree();g='PCRContacts'
   def select(self):pass
   def contact_dialog(self):self.called='edit'
   def full_row(self):self.called='view'
  class Event:x=100;y=100
  c=C();c.double_row(Event());self.assertEqual(c.called,'edit')
if __name__=='__main__':unittest.main()
