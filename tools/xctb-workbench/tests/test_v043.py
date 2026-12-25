import os,unittest,tempfile,csv
from pathlib import Path
from editor import Editor,uid,value,records,child,stable_fingerprint
from grid import Grid,QC_CONTACTS,editable_field,write_csv
from csv_import import preview_csv
SOURCE=os.environ.get('XCTB_TEST_SOURCE')
@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE')
class QuickCallTests(unittest.TestCase):
 def setUp(self):
  self.e=Editor(SOURCE)
  self.r=next((r for r in self.e.rows('PCRContacts') if len(records(child(r,'QuikCallIICalls')))==1 and all(value(records(child(r,'QuikCallIICalls'))[0],field) is not None for field in ('QU_TONEATXFRE','QU_TONEBTXFRE'))),None)
  if self.r is None:self.skipTest('Source lacks a single Quick Call II tone pair')
  self.q=records(child(self.r,'QuikCallIICalls'))[0]
  self.tone=next((t for t in self.e.qc_choices() if t not in {value(self.q,'QU_TONEATXFRE'),value(self.q,'QU_TONEBTXFRE')}),None)
  if self.tone is None:self.skipTest('Source lacks another observed tone')
  self.code=self.e.qc_tones[next(n for n in self.e.qc_tones if format(n,'f')==self.tone)]
  self.i=uid(self.r)
 def test_scope_and_grid_edit_fields(self):
  g=Grid(self.e);row=g.bykey[('PCRContacts',self.i)]
  self.assertIn(row,[r for r,_ in g.search(QC_CONTACTS,self.e.label('PCRContacts',self.r))])
  self.assertEqual(row.cells['Tone A (Hz)'],value(self.q,'QU_TONEATXFRE'))
  self.assertEqual(row.cells['Tone B (Hz)'],value(self.q,'QU_TONEBTXFRE'))
  self.assertTrue(editable_field(self.e,'PCRContacts',self.i,'Tone A (Hz)').startswith('QCII:'))
  self.assertEqual(len(g.search(QC_CONTACTS)),sum(bool(records(child(r,'QuikCallIICalls'))) for r in self.e.rows('PCRContacts')))
 def test_tone_pair_roundtrip_and_undo(self):
  e=self.e;i=self.i;q=records(child(self.r,'QuikCallIICalls'))[0];qid=uid(q);before=stable_fingerprint(e.doc.db)
  f=editable_field(e,'PCRContacts',i,'Tone A (Hz)')
  e.perform('edit',g='PCRContacts',i=i,changes={f:self.tone})
  self.assertEqual(value(q,'QU_TONEATXFRE'),self.tone);self.assertEqual(value(q,'QU_CODEA'),self.code);self.assertEqual(uid(q),qid)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'edited.xctb';e.save(p);v=Editor(p)
   r=records(child(v.get('PCRContacts',i),'QuikCallIICalls'))[0]
   self.assertEqual((value(r,'QU_TONEATXFRE'),value(r,'QU_CODEA')),(self.tone,self.code));self.assertEqual(uid(r),qid)
  e.undo();self.assertEqual(stable_fingerprint(e.doc.db),before)
 def test_invalid_tone_pair_rolls_back(self):
  e=self.e;f=editable_field(e,'PCRContacts',self.i,'Tone A (Hz)');before=stable_fingerprint(e.doc.db)
  with self.assertRaisesRegex(ValueError,'not uniquely observed'):e.perform('edit',g='PCRContacts',i=self.i,changes={f:'12345.6'})
  self.assertEqual(stable_fingerprint(e.doc.db),before)
 def test_receive_system_pair_edit(self):
  e=self.e;r=e.rows('QuikCallIISystems')[0];i=uid(r)
  f=editable_field(e,'QuikCallIISystems',i,'Receive tone A (Hz)')
  e.perform('edit',g='QuikCallIISystems',i=i,changes={f:self.tone})
  self.assertEqual((value(r,'QCIISYS_TONEARF'),value(r,'QCIISYS_CODEA')),(self.tone,self.code))
 def test_csv_two_tone_export_and_update(self):
  e=self.e;i=self.i;g=Grid(e)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'qc.csv';write_csv(p,[r for r,_ in g.search(QC_CONTACTS)],{})
   self.assertEqual(preview_csv(e,p).changes,[])
   with p.open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['Action','Category','Record UUID','Tone B (Hz)']);w.writerow(['update','Contacts',i,self.tone])
   preview_csv(e,p).commit(e)
   q=records(child(e.get('PCRContacts',i),'QuikCallIICalls'))[0]
   self.assertEqual((value(q,'QU_TONEBTXFRE'),value(q,'QU_CODEB')),(self.tone,self.code))
