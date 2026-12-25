"""Run against an operator-supplied existing XCTB; nothing is transmitted."""
import os, tempfile, unittest
from pathlib import Path
from editor import *
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE to a genuine supported XCTB')
class Test(unittest.TestCase):
 def setUp(self):
  self.ed=Editor(SOURCE,('136','174'));self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
 def out(self):return Path(self.tmp.name)/'out.xctb'
 def assert_unchanged(self,old):self.assertEqual(old,stable_fingerprint(self.ed.doc.db))
 def test_noop(self):
  self.ed.save(self.out());self.assertEqual(Path(SOURCE).read_bytes(),self.out().read_bytes())
 def test_edit_and_roundtrip(self):
  ed=self.ed; p=ed.rows('ConventionalPersonality')[0];i=uid(p)
  before={k:stable_fingerprint(v) for k,v in ed.doc.groups.items()}
  ed.perform('edit',g='ConventionalPersonality',i=i,changes={'CP_CNVPERSALIAS':'Bench test 1','CP_RXFREQ':'146.52','CP_RXONLY':'True'})
  ed.save(self.out());after=XCTB(self.out())
  self.assertEqual(value(next(r for r in records(after.groups['ConventionalPersonality']) if uid(r)==i),'CP_CNVPERSALIAS'),'Bench test 1')
  for k,v in before.items():
   if k!='ConventionalPersonality':self.assertEqual(v,stable_fingerprint(after.groups[k]),k)
 def test_add_zone_channel_and_scan(self):
  ed=self.ed;z=next(z for z in ed.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL')
  zi=ed.perform('add',g='Zone',template=uid(z),name='Bench test zone')
  p=next(p for p in ed.rows('ConventionalPersonality') if value(p,'CP_PERSTYPE')=='ANLGCONV')
  pi=ed.perform('add',g='ConventionalPersonality',template=uid(p),name='Bench channel',zone=zi)
  si=next((uid(s) for s in ed.rows('ScanItems') if value(s,'SP_PR2MEM')=='NONE'),None)
  sl=ed.perform('add',g='ScanItems',template=si,name='Bench scan')
  mi=next(uid(m) for z,m,p in ed.zone_members() if uid(p)==pi)
  ed.perform('members',g='ScanItems',i=sl,ids=[mi])
  ed.perform('edit',g='ConventionalPersonality',i=pi,changes={'CP_SCNROAMLISTIT':sl})
  ed.save(self.out());after=XCTB(self.out());after.validate()
  self.assertEqual(len(records(after.groups['Zone'])),21)
 def test_roam_and_rx_groups(self):
  ed=self.ed
  for g in ('RoamList','DigitalRXGroupList'):
   r=ed.rows(g)[0]; l=ed.perform('add',g=g,template=uid(r),name='Bench list')
   ids=[i for i,n in ed.member_choices(g)][:2]
   ed.perform('members',g=g,i=l,ids=ids)
  ed.save(self.out())
 def test_contact(self):
  ed=self.ed
  c=next(c for c in ed.rows('PCRContacts') if len(records(child(c,'DigitalCalls')))==1 and not any(records(x) for x in c if x.get('Name')!='DigitalCalls'))
  old=value(records(child(c,'DigitalCalls'))[0],'DU_CALLLSTID')
  before=stable_fingerprint(ed.doc.db)
  with self.assertRaises(ValueError):ed.perform('add',g='PCRContacts',template=uid(c),name='Bench contact',call_id=old)
  self.assert_unchanged(before)
  i=ed.perform('add',g='PCRContacts',template=uid(c),name='Bench contact',call_id='1234567')
  ed.perform('edit',g='PCRContacts',i=i,changes={'DIGITAL_ID':'1234568'})
  ed.save(self.out())
 def test_reject_and_rollback(self):
  ed=self.ed;p=ed.rows('ConventionalPersonality')[0];before=stable_fingerprint(ed.doc.db)
  for changes in ({'CP_CNVPERSALIAS':'Rollback','CP_RXFREQ':'400'},{'CP_RASDATAITEM':'NONE'},{'CP_TOT':'nan'},{'CP_SCNROAMLISTIT':'not an id'}):
   with self.assertRaises(ValueError):ed.perform('edit',g='ConventionalPersonality',i=uid(p),changes=changes)
   self.assert_unchanged(before)
  with self.assertRaises(ValueError):ed.save(SOURCE)
  self.out().write_bytes(b'existing')
  with self.assertRaises(ValueError):ed.save(self.out())
  self.assertEqual(self.out().read_bytes(),b'existing')
 def test_undo_and_delete_reference(self):
  ed=self.ed;z=next(z for z in ed.rows('Zone') if records(child(z,'ZoneItems')));before=stable_fingerprint(ed.doc.db)
  with self.assertRaises(ValueError):ed.perform('delete',g='Zone',i=uid(z))
  self.assert_unchanged(before)
  ed.perform('edit',g='Zone',i=uid(z),changes={'ZP_ZONEALIAS':'Bench rename'})
  ed.undo();self.assert_unchanged(before)
 def test_move_reorder_delete(self):
  ed=self.ed;z=next(z for z in ed.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL')
  a=ed.perform('add',g='Zone',template=uid(z),name='Bench zone A')
  b=ed.perform('add',g='Zone',template=uid(z),name='Bench zone B')
  p=ed.rows('ConventionalPersonality')[0]
  i=ed.perform('add',g='ConventionalPersonality',template=uid(p),name='Bench move',zone=a)
  j=ed.perform('add',g='ConventionalPersonality',template=uid(p),name='Bench order',zone=a)
  ed.perform('reorder',g='ConventionalPersonality',i=j,direction=-1)
  self.assertEqual(value(records(child(ed.get('Zone',a),'ZoneItems'))[0],'ZP_PERSIT'),j)
  ed.perform('move',i=i,zone=b)
  self.assertEqual(uid(ed.owner(i)),b)
  ed.perform('delete',g='ConventionalPersonality',i=i)
  ed.perform('delete',g='Zone',i=b)
  ed.save(self.out())
 def test_bad_archive(self):
  b=Path(SOURCE).read_bytes();self.out().write_bytes(b[:-1])
  with self.assertRaises(ValueError):Editor(self.out())
 def test_system_alias(self):
  ed=self.ed;g='CapacityPlusSiteList';r=ed.rows(g)[0]
  site=records(child(r,'CapacityPlusSiteListItems'))[0]
  ed.perform('edit',g=g,i=uid(r),changes={SCHEMA[g][1]:'Bench site list',f'SITE:{uid(site)}:LCPSTLST_SITEALIAS':'Bench site'})
  ed.save(self.out())
if __name__=='__main__':unittest.main()
