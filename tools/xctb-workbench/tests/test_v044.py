import os,tempfile,unittest,csv
from pathlib import Path
from editor import Editor,uid,value,records,child,MEMBERS,stable_fingerprint
from grid import Grid,CHANNELS,editable_field
from csv_import import write_template_current,preview_csv
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE')
class SiteConnectTests(unittest.TestCase):
 def setUp(self):self.e=Editor(SOURCE)
 def test_roam_candidate_filter_and_column(self):
  e=self.e;actual=dict(e.member_choices('RoamList'))
  expected={uid(m) for z,m,p in e.zone_members() if value(p,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(p,'CP_MLTSTPSNLTIND')=='True'}
  self.assertEqual(set(actual),expected)
  grid=Grid(e);self.assertIn('IP Site Connect',grid.columns(CHANNELS))
  self.assertEqual({r.id for r,_ in grid.search(CHANNELS,'True','IP Site Connect')},{uid(p) for z,m,p in e.zone_members() if uid(m) in expected})
 def test_csv_ipsc_edit_and_roundtrip(self):
  e=self.e;z,m,p=next((z,m,p) for z,m,p in e.zone_members() if value(p,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(p,'CP_MLTSTPSNLTIND')=='False')
  i=uid(p);mid=uid(m);self.assertEqual(editable_field(e,CHANNELS,i,'IP Site Connect'),'CP_MLTSTPSNLTIND')
  with tempfile.TemporaryDirectory() as d:
   f=write_template_current(d)
   with f.open(encoding='utf-8-sig',newline='') as r:headers=next(csv.reader(r))
   self.assertIn('IP Site Connect',headers)
   with f.open('a',encoding='utf-8',newline='') as out:csv.DictWriter(out,fieldnames=headers).writerow({'Action':'update','Category':'Channels','Record UUID':i,'IP Site Connect':'Yes'})
   preview_csv(e,f).commit(e);self.assertIn(mid,dict(e.member_choices('RoamList')))
   path=Path(d)/'edited.xctb';e.save(path);self.assertEqual(value(Editor(path).get(CHANNELS,i),'CP_MLTSTPSNLTIND'),'True')
 def test_selected_counts_and_16_slot_limit(self):
  e=self.e
  for g in ('ScanItems','RoamList'):
   original=e.rows(g)[0];self.assertTrue(e.selected_slot(g,original))
   i=e.perform('add',g=g,template=uid(original),name=('Bench scan' if g=='ScanItems' else 'Bench roam'))
   r=e.get(g,i);self.assertEqual(e.member_limit(g,r),15)
   candidates=[a for a,_ in e.member_choices(g)]
   e.perform('members',g=g,i=i,ids=candidates[:15])
   coll,key,_,_=MEMBERS[g];self.assertEqual([value(m,key) for m in records(child(r,coll))],candidates[:15])
   before=stable_fingerprint(e.doc.db)
   with self.assertRaisesRegex(ValueError,'maximum 16'):e.perform('members',g=g,i=i,ids=candidates[:16])
   self.assertEqual(stable_fingerprint(e.doc.db),before)
 def test_roam_ineligible_rejected_atomically(self):
  e=self.e;r=e.rows('RoamList')[0];coll,key,_,_=MEMBERS['RoamList'];ids=[value(m,key) for m in records(child(r,coll))];i=uid(r)
  mid=next(uid(m) for z,m,p in e.zone_members() if value(p,'CP_PERSTYPE')=='DGTLCONV6PT25' and value(p,'CP_MLTSTPSNLTIND')=='False' and uid(m) not in ids)
  before=stable_fingerprint(e.doc.db)
  with self.assertRaisesRegex(ValueError,'IP Site Connect'):e.perform('members',g='RoamList',i=i,ids=ids+[mid])
  self.assertEqual(stable_fingerprint(e.doc.db),before)
