"""Tests for spreadsheet search, column sorting and transactional bulk edits."""
import os, tempfile, unittest
from pathlib import Path
from editor import Editor, value, uid, stable_fingerprint
from grid import Grid, Row, CHANNELS, ALL, MASKED, raw_cells, write_csv
from lxml import etree
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
class ProjectionTests(unittest.TestCase):
 def test_numeric_sort_and_empty_last(self):
  hits=[(Row('g',str(i),{'Group #':v},{}),()) for i,v in enumerate(['10','2','','100','1'])]
  self.assertEqual([h[0].cells['Group #'] for h in Grid.sort(hits,'Group #')],['1','2','10','100',''])
  self.assertEqual([h[0].cells['Group #'] for h in Grid.sort(hits,'Group #',True)],['100','10','2','1',''])
 def test_raw_nested_masked(self):
  n=etree.fromstring(b'<r><x Name="Child"><x Name="ID" Value="12"/><x Name="AUTHENTICATIONPASSPHRASE" Value="dummysecret"/></x><x Name="Item" Value="a"/><x Name="Item" Value="b"/></r>')
  self.assertEqual(raw_cells(n),{'Raw / Child/ID':'12','Raw / Child/AUTHENTICATIONPASSPHRASE':MASKED,'Raw / Item[1]':'a','Raw / Item[2]':'b'})
 def test_csv_complete_row_no_overwrite(self):
  import csv
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'table.csv';r=Row(CHANNELS,'id',{'Name':'=1+1','Group #':'-104','Raw / Test':'text'},{});write_csv(p,[r],{r.key:('Name',)})
   with p.open(encoding='utf-8-sig') as f:rows=list(csv.reader(f))
   self.assertIn("'=1+1",rows[1]);self.assertIn('-104',rows[1]);self.assertIn('text',rows[1])
   with self.assertRaises(FileExistsError):write_csv(p,[r],{})
 def test_name_sort_numeric_names_are_text(self):
  hits=[(Row('g',str(i),{'Name':v},{}),()) for i,v in enumerate(['10','2','100','Alpha'])]
  self.assertEqual([r.cells['Name'] for r,m in Grid.sort(hits,'Name')],['10','100','2','Alpha'])
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE to an existing supported XCTB')
class GridRealTests(unittest.TestCase):
 def setUp(self):
  self.ed=Editor(SOURCE,('136','174'))
 def test_full_row_search_raw_and_hidden(self):
  grid=Grid(self.ed);row=next(r for r in grid.rows if r.group==CHANNELS)
  raw='Raw / CP_TOT'
  self.assertIn(raw,row.cells);self.assertNotIn(raw,grid.default_columns(CHANNELS))
  hits=grid.search(CHANNELS,row.cells[raw],raw)
  hit=next(h for h in hits if h[0].id==row.id)
  self.assertEqual(hit[0].cells,row.cells);self.assertIn(raw,hit[1])
  self.assertTrue(any(h[0].id==row.id for h in grid.search(ALL,row.cells['Name'])))
  self.assertEqual(grid.search(ALL,'xxx-nonexistent-483773-a'),[])
  self.assertFalse(grid.search(ALL,MASKED))
 def test_group_and_name_sort(self):
  grid=Grid(self.ed);hits=grid.search('PCRContacts')
  a=Grid.sort(hits,'Group #')
  nums=[r.numeric['Group #'] for r,m in a if 'Group #' in r.numeric]
  self.assertGreater(len(nums),1);self.assertEqual(nums,sorted(nums))
  b=Grid.sort(hits,'Name')
  self.assertEqual([r.cells['Name'].casefold() for r,m in b],sorted(r.cells['Name'].casefold() for r,m in hits))
  for group in ('PhoneSystems','MDCSystems'):
   self.assertIn('Group #',grid.columns(group))
 def test_contact_reference_names(self):
  grid=Grid(self.ed)
  row=next(r for r in grid.rows if r.group==CHANNELS and r.cells.get('TX contact') not in ('None','',None) and r.cells.get('Group #'))
  self.assertTrue(any(h[0].id==row.id for h in grid.search(CHANNELS,row.cells['TX contact'],'TX contact')))
  self.assertTrue(any(h[0].id==row.id for h in grid.search(CHANNELS,row.cells['Group #'],'Group #')))
 def test_bulk_only_checked_and_one_undo(self):
  ed=self.ed;rs=ed.rows(CHANNELS);ids=[uid(r) for r in rs[:3]]
  before=stable_fingerprint(ed.doc.db)
  others={uid(r):stable_fingerprint(r) for r in rs[3:]}
  ed.perform('bulk_edit',ids=ids,changes={'CP_TOT':'177','CP_RXONLY':'True'})
  self.assertEqual(len(ed.undo_stack),1)
  for i in ids:
   self.assertEqual(value(ed.get(CHANNELS,i),'CP_TOT'),'177')
   self.assertEqual(value(ed.get(CHANNELS,i),'CP_RXONLY'),'True')
  self.assertEqual(others,{uid(r):stable_fingerprint(r) for r in ed.rows(CHANNELS) if uid(r) not in ids})
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'bulk.xctb';ed.save(out);verify=Editor(out)
   self.assertEqual(stable_fingerprint(verify.doc.db),stable_fingerprint(ed.doc.db))
  ed.undo();self.assertEqual(before,stable_fingerprint(ed.doc.db))
 def test_mixed_mode_and_rollback(self):
  ed=self.ed;a=next(r for r in ed.rows(CHANNELS) if value(r,'CP_PERSTYPE')=='ANLGCONV');d=next(r for r in ed.rows(CHANNELS) if value(r,'CP_PERSTYPE')=='DGTLCONV6PT25')
  ids=[uid(a),uid(d)]
  common=ed.bulk_fields(ids);self.assertNotIn('CP_COLORCODE',common);self.assertNotIn('RX_TONE',common);self.assertIn('CP_TOT',common)
  before=stable_fingerprint(ed.doc.db)
  for bad_ids,changes in [(ids,{'CP_COLORCODE':'2'}),(ids,{'CP_TOT':'172','CP_RXFREQ':'999'}),([],{'CP_TOT':'100'}),([ids[0],ids[0]],{'CP_TOT':'177'}),(ids,{}),(ids,{'CP_RASDATAITEM':'NONE'})]:
   with self.assertRaises(ValueError):ed.perform('bulk_edit',ids=bad_ids,changes=changes)
   self.assertEqual(before,stable_fingerprint(ed.doc.db))
  self.assertFalse(ed.undo_stack)
 def test_bulk_name_rejected_before_mutation(self):
  ed=self.ed
  # Bulk rename is now deliberately prohibited; verify no mutation.
  z=next(z for z in ed.rows('Zone') if len([p for z2,m,p in ed.zone_members() if z2 is z])>=2)
  ps=[p for z2,m,p in ed.zone_members() if z2 is z][:2]
  before=stable_fingerprint(ed.doc.db)
  with self.assertRaises(ValueError):ed.perform('bulk_edit',ids=[uid(p) for p in ps],changes={'CP_CNVPERSALIAS':'BULK UNIQUE Z9'})
  self.assertEqual(before,stable_fingerprint(ed.doc.db));self.assertFalse(ed.undo_stack)
class UIStateTests(unittest.TestCase):
 def test_checked_ids_survive_sort_search_and_category(self):
  # Test App controller logic with in-memory widget stands-ins, not a rendered Tk test.
  from app import App
  class Var:
   def __init__(self,v=None):self.v=v
   def get(self):return self.v
   def set(self,v):self.v=v
  class Widget(dict):
   def config(self,**kw):self.update(kw)
  class Tree(Widget):
   def __init__(self):super().__init__();self.rows={}
   def get_children(self):return list(self.rows)
   def delete(self,*ids):self.rows={}
   def heading(self,*a,**kw):pass
   def column(self,*a,**kw):pass
   def insert(self,*a,iid,**kw):self.rows[iid]=kw
   def item(self,i,**kw):self.rows[i].update(kw)
   def selection_set(self,i):pass
  class Controller:
   refresh=App.refresh;scope=App.scope;sort_by=App.sort_by;mark=App.mark
   update_count=App.update_count;toggle=App.toggle;check_visible=App.check_visible
   clear_checks=App.clear_checks;redraw_checks=App.redraw_checks
   def render(self):pass
  c=Controller();c.gridmodel=object.__new__(Grid)
  a=Row(CHANNELS,'a',{'Category':'Channels','Name':'Alpha','Group #':'10'},{});b=Row(CHANNELS,'b',{'Category':'Channels','Name':'Beta','Group #':'2'},{});d=Row('PCRContacts','c',{'Category':'Contacts','Name':'Contact'}, {})
  c.gridmodel.rows=[a,b,d];c.gridmodel.bykey={r.key:r for r in c.gridmodel.rows}
  c.categories={'Channels':CHANNELS,'Contacts':'PCRContacts','All records':ALL}
  c.category=Var('Channels');c.field=Var('All fields');c.filter=Var('');c.allcols=Var(False);c.sortvar=Var();c.count=Var()
  c.fieldpick=Widget();c.sortpick=Widget();c.sortbutton=Widget();c.bulkbutton=Widget();c.tree=Tree()
  c.g=c.i=None;c.checked=set();c.sortkey='Original order';c.reverse=False
  c.refresh();self.assertEqual(c.tree.rows[c.keyrows[a.key]]['tags'],('even',));self.assertEqual(c.tree.rows[c.keyrows[b.key]]['tags'],('odd',));c.toggle(c.keyrows[a.key]);self.assertEqual(c.checked,{'a'})
  c.sort_by('Group #',False);self.assertEqual(c.visible,[b,a]);self.assertEqual(c.tree.rows[c.keyrows[b.key]]['tags'],('even',));self.assertEqual(c.tree.rows[c.keyrows[a.key]]['tags'],('odd',));self.assertEqual(c.checked,{'a'})
  c.filter.set('Alpha');c.refresh();self.assertEqual(c.visible,[a]);self.assertEqual(c.tree.rows[c.keyrows[a.key]]['tags'],('even',));c.filter.set('Beta');c.refresh();self.assertEqual(c.visible,[b]);self.assertIn('1 hidden',c.count.get())
  c.check_visible();self.assertEqual(c.checked,{'a','b'})
  c.filter.set('');c.category.set('Contacts');c.refresh();self.assertEqual(c.checked,{'a','b'});self.assertEqual(c.visible,[d])
  c.clear_checks();self.assertEqual(c.checked,set())
if __name__=='__main__':unittest.main()
