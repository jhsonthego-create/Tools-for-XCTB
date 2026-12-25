import csv,os,tempfile,unittest
from pathlib import Path
from editor import *
from grid import Grid,write_csv,CHANNELS
from csv_import import preview_csv,write_template
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE to supported source')
class V04Tests(unittest.TestCase):
 def setUp(self):
  self.ed=Editor(SOURCE,('136','174'));self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/'input.csv'
 def csv(self,rows):
  keys=list(dict.fromkeys(k for r in rows for k in r))
  with self.p.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 def test_export_import_noop(self):
  e=self.ed;grid=Grid(e);write_csv(self.p,grid.rows,{});before=stable_fingerprint(e.doc.db)
  p=preview_csv(e,self.p);self.assertEqual(p.changes,[]);self.assertEqual(p.commit(e),0)
  self.assertEqual(before,stable_fingerprint(e.doc.db));self.assertFalse(e.undo_stack)
 def test_import_updates_and_undo(self):
  e=self.ed;g=Grid(e);r=next(r for r in g.rows if r.group==CHANNELS);c=next(r for r in g.rows if r.group=='PCRContacts' and r.cells.get('Group #'))
  self.csv([{'Category':'Channels','Record UUID':r.id,'Timeout (seconds)':'179','Receive only':'Yes'},{'Category':'Contacts','Record UUID':c.id,'Name':'CSV Bench04'}])
  before=stable_fingerprint(e.doc.db);p=preview_csv(e,self.p);self.assertEqual(before,stable_fingerprint(e.doc.db));self.assertEqual(len(p.changes),2)
  p.commit(e);self.assertEqual(value(e.get(CHANNELS,r.id),'CP_TOT'),'179');self.assertEqual(value(e.get('PCRContacts',c.id),'ContactName'),'CSV Bench04')
  self.assertEqual(len(e.undo_stack),1)
  out=Path(self.tmp.name)/'edit.xctb';e.save(out);v=Editor(out);self.assertEqual(value(v.get(CHANNELS,r.id),'CP_TOT'),'179')
  e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_add_zone_contact_channel_one_import(self):
  e=self.ed
  template=next(p for p in e.rows(CHANNELS) if value(p,'CP_PERSTYPE')=='DGTLCONV6PT25')
  self.csv([{'Action':'add','Category':'Channels','Template':uid(template),'Name':'CSV New Ch','Mode':'DMR','Zone':'CSV New Zone','RX frequency (MHz)':'145.500','TX frequency (MHz)':'145.500','TX contact':'CSV New TG','Color code':'1','Time slot':'2','Receive only':'True'},
            {'Action':'add','Category':'Contacts','Name':'CSV New TG','Call type':'Group','Group #':'1234567'},
            {'Action':'add','Category':'Zones','Name':'CSV New Zone'}])
  before=stable_fingerprint(e.doc.db);preview=preview_csv(e,self.p);self.assertEqual(before,stable_fingerprint(e.doc.db));preview.commit(e)
  g=Grid(e);r=next(r for r in g.rows if r.cells['Name']=='CSV New Ch')
  self.assertEqual(r.cells['Group #'],'1234567');self.assertEqual(r.cells['Zone'],'CSV New Zone');self.assertEqual(r.cells['Time slot'],'SLOT2')
  out=Path(self.tmp.name)/'add.xctb';e.save(out);Editor(out);e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_import_failure_and_stale_preview(self):
  e=self.ed;i=uid(e.rows(CHANNELS)[0]);j=uid(e.rows(CHANNELS)[1]);before=stable_fingerprint(e.doc.db)
  self.csv([{'Category':'Channels','Record UUID':i,'Timeout (seconds)':'180'},{'Category':'Channels','Record UUID':j,'RX frequency (MHz)':'999'}])
  with self.assertRaises(ValueError):preview_csv(e,self.p)
  self.assertEqual(before,stable_fingerprint(e.doc.db))
  self.csv([{'Category':'Channels','Record UUID':i,'Timeout (seconds)':'180'}]);preview=preview_csv(e,self.p)
  e.perform('edit',g=CHANNELS,i=j,changes={'CP_TOT':'181'})
  with self.assertRaises(ValueError):preview.commit(e)
 def test_csv_reject_duplicates_and_bad_uuid(self):
  e=self.ed;i=uid(e.rows(CHANNELS)[0])
  for rows in [[{'Category':'Channels','Record UUID':i,'Name':'A'},{'Category':'Channels','Record UUID':i,'Name':'B'}],[{'Category':'Channels','Record UUID':'invalid','Name':'A'}],[{'Category':'Channels','Name':'no-uuid'}]]:
   self.csv(rows)
   with self.assertRaises(ValueError):preview_csv(e,self.p)
 def test_bulk_delete_scan_priority_and_roam(self):
  e=self.ed; before=stable_fingerprint(e.doc.db)
  membermap={uid(m):uid(p) for z,m,p in e.zone_members() if value(z,'ZP_ZONETYPE')=='NORMAL'}
  reserved={a.get('Value') for a in e.doc.db.iter() if a.get('Name') in ('RC_DSGPWRUPCHANITEM','OTC_HMREVTITEM')}
  scan,priority=next((s,m) for s in e.rows('ScanItems') for m in records(child(s,'ScanListItems')) if uid(m)==value(s,'SP_PR2MEM') and value(m,'SP_CNVPERCOMP') in membermap and value(m,'SP_CNVPERCOMP') not in reserved)
  roam=e.rows('RoamList')[0];existing=[value(m,'SSP_CNVPERCOMP') for m in records(child(roam,'RoamListItems'))]
  mid=next(uid(m) for z,m,p in e.zone_members() if uid(m) in membermap and uid(m) not in reserved and uid(m)!=value(priority,'SP_CNVPERCOMP') and value(p,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(p,'CP_MLTSTPSNLTIND')=='True')
  if mid not in existing:e.perform('members',g='RoamList',i=uid(roam),ids=existing[:15]+[mid])
  before=stable_fingerprint(e.doc.db)
  ids=[membermap[value(priority,'SP_CNVPERCOMP')],membermap[mid]]
  report=e.perform('delete_channels',ids=ids)
  self.assertGreater(report['scan_members'],0);self.assertGreater(report['roam_members'],0);self.assertGreaterEqual(report['priority_resets'],1)
  self.assertEqual(value(e.get('ScanItems',uid(scan)),'SP_PR2MEM'),'NONE')
  e.doc.validate();out=Path(self.tmp.name)/'deleted.xctb';e.save(out);Editor(out)
  e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_delete_entire_zone_and_undo(self):
  e=self.ed;z=next(z for z in e.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL');i=uid(z);ids=e.zone_channel_ids(i);before=stable_fingerprint(e.doc.db)
  report=e.perform('delete_zone',i=i)
  self.assertEqual(report['channels'],len(ids));self.assertEqual(report['zones'],1);self.assertGreater(report['scan_members'],0)
  self.assertFalse(set(ids)&{uid(r) for r in e.rows(CHANNELS)});e.doc.validate();e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_bulk_move_preserves_refs_and_undo(self):
  e=self.ed;z=next(z for z in e.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL');i=uid(z);dest=e.perform('add',g='Zone',template=i,name='CSV Move Dest');ids=e.zone_channel_ids(i)[:2];before=stable_fingerprint(e.doc.db)
  mids={uid(m) for z,m,p in e.zone_members() if uid(p) in ids}
  report=e.perform('move_channels',ids=ids,zone=dest)
  self.assertEqual(report['channels'],2);self.assertGreater(report['qualifiers'],0)
  self.assertEqual({uid(m) for z,m,p in e.zone_members() if uid(p) in ids},mids);self.assertEqual(e.zone_channel_ids(dest),ids)
  e.doc.validate();out=Path(self.tmp.name)/'moved.xctb';e.save(out);Editor(out)
  e.undo();self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_other_reference_blocks_delete(self):
  e=self.ed;mid=next(a.get('Value') for a in e.doc.db.iter() if a.get('Name')=='RC_DSGPWRUPCHANITEM');i=next(uid(p) for z,m,p in e.zone_members() if uid(m)==mid);before=stable_fingerprint(e.doc.db)
  with self.assertRaisesRegex(ValueError,'Other settings'):e.perform('delete_channels',ids=[i])
  self.assertEqual(before,stable_fingerprint(e.doc.db))
 def test_bulk_move_duplicate_rejected_atomically(self):
  e=self.ed;z=next(z for z in e.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL');i=uid(z)
  dest=e.perform('add',g='Zone',template=i,name='Move Duplicate')
  ids=e.zone_channel_ids(i)[:2];first=e.get(CHANNELS,ids[0]);e.perform('add',g=CHANNELS,template=ids[0],name=e.label(CHANNELS,first),zone=dest)
  before=stable_fingerprint(e.doc.db);count=len(e.undo_stack)
  with self.assertRaisesRegex(ValueError,'Duplicate channel names'):e.perform('move_channels',ids=ids,zone=dest)
  self.assertEqual(before,stable_fingerprint(e.doc.db));self.assertEqual(count,len(e.undo_stack))
 def test_password_view_with_matching_mirrors_never_exported(self):
  e=self.ed;r=e.rows('GeneralSettings')[0];actual=e.codeplug_password()
  self.assertTrue(actual==value(r,'RC_CPPASSWORD'),'Internal password mirror mismatch')
  self.assertTrue(actual==e.doc.outer_root.findtext('.//{*}CodeplugPassword'),'Outer password mirror mismatch')
  g=Grid(e);row=g.bykey[('GeneralSettings',uid(r))]
  self.assertFalse(any('PASSWORD' in k.upper() for k in row.cells))
  self.assertFalse(any('PASSWORD' in k.upper() for k in e.fields('GeneralSettings',r)))
  set_value(r,'RC_CPPASSWORD','mismatch-test')
  with self.assertRaisesRegex(ValueError,'disagree'):e.codeplug_password()
  from grid import raw_cells,MASKED
  from lxml import etree
  x=etree.Element('Item')
  for k in ('ENHPRI_PKEY','RASDATA_RASKEY','RC_CPPASSWORD'):
   etree.SubElement(x,'Field',Name=k,Value='dummy-not-a-real-key')
  self.assertTrue(all(v==MASKED for v in raw_cells(x).values()))
 def test_cell_mapping_and_edit_roundtrip(self):
  from grid import editable_field
  e=self.ed;p=e.rows(CHANNELS)[0];i=uid(p)
  self.assertEqual(editable_field(e,CHANNELS,i,'Timeout (seconds)'),'CP_TOT')
  self.assertEqual(editable_field(e,CHANNELS,i,'Zone'),'MOVE_ZONE')
  self.assertIsNone(editable_field(e,CHANNELS,i,'Raw / CP_TOT'))
  self.assertIsNone(editable_field(e,CHANNELS,i,'Mode'))
  c=next(c for c in e.rows('PCRContacts') if e.fields('PCRContacts',c).get('DIGITAL_ID',('',))[0]=='Group # / Call ID')
  self.assertEqual(editable_field(e,'PCRContacts',uid(c),'Group #'),'DIGITAL_ID')
  self.assertEqual(editable_field(e,'PCRContacts',uid(c),'Call ID'),'DIGITAL_ID')
  e.perform('edit',g=CHANNELS,i=i,changes={editable_field(e,CHANNELS,i,'Timeout (seconds)'):'178'})
  out=Path(self.tmp.name)/'cell.xctb';e.save(out);self.assertEqual(value(Editor(out).get(CHANNELS,i),'CP_TOT'),'178')

class GridCellControllerTests(unittest.TestCase):
 def test_double_click_dispatch(self):
  from app import App
  from unittest.mock import patch
  class Tree:
   def identify_column(self,*a):return '#2'
   def identify_row(self,*a):return 'r0'
   def selection_set(self,*a):pass
  class C:
   double_row=App.double_row
   tree=Tree();cell_columns=['Name','Timeout (seconds)'];rowkeys={'r0':(CHANNELS,'channel')}
   ed=object();g=CHANNELS
   def select(self):pass
   def cell_editor(self,*a):self.called=a
   def full_row(self):self.called='read'
  class E:x=1;y=1
  c=C()
  with patch('app.editable_field',return_value='CP_TOT'):
   self.assertEqual(c.double_row(E()),'break');self.assertEqual(c.called[:4],(CHANNELS,'channel','CP_TOT','Timeout (seconds)'))
  with patch('app.editable_field',return_value=None):c.double_row(E());self.assertEqual(c.called,'read')
if __name__=='__main__':unittest.main()
