"""Template export and import-header safety."""
import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from app import App
from csv_import import TEMPLATE_FILENAME, TEMPLATE_NOTE, read_csv, write_template, write_template_current, preview_csv
from editor import Editor, uid, value
from grid import CHANNELS

SOURCE=os.environ.get('XCTB_TEST_SOURCE')

class TemplateTests(unittest.TestCase):
 def test_packaged_template_matches_generator(self):
  with tempfile.TemporaryDirectory() as d:
   target=write_template_current(d)
   self.assertEqual(target.read_bytes(),(Path(__file__).resolve().parents[1]/TEMPLATE_FILENAME).read_bytes())
   with target.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f))
   self.assertEqual(len(rows),1);self.assertEqual(rows[0][0],TEMPLATE_NOTE)
   self.assertIn('Record UUID',rows[0]);self.assertIn('RAS enabled',rows[0])
   with self.assertRaisesRegex(ValueError,'no data rows'):read_csv(target)
 def test_existing_template_untouched(self):
  with tempfile.TemporaryDirectory() as d:
   original=Path(d)/TEMPLATE_FILENAME;original.write_bytes(b'user edits')
   a=write_template_current(d);b=write_template_current(d)
   self.assertEqual(original.read_bytes(),b'user edits')
   self.assertEqual(a.name,'CSV_Import_Template_2.csv');self.assertEqual(b.name,'CSV_Import_Template_3.csv')
 def test_click_creates_in_cwd_no_save_dialog(self):
  c=Mock();before=Path.cwd()
  with tempfile.TemporaryDirectory() as d:
   try:
    os.chdir(d)
    with patch('app.filedialog.asksaveasfilename') as dialog,patch('app.messagebox.showinfo') as info:
     App.csv_template(c);dialog.assert_not_called();info.assert_called_once()
    self.assertTrue((Path(d)/TEMPLATE_FILENAME).is_file());c.error.assert_not_called()
   finally:os.chdir(before)
 def test_headerless_rejected_and_instruction_blank(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'bad.csv'
   p.write_text('add,Channels,A\nadd,Channels,B\n')
   with self.assertRaisesRegex(ValueError,'Missing CSV headers'):read_csv(p)
   p.write_text(f'{TEMPLATE_NOTE},Action,Category,Name\nwrong,add,Zones,Test\n')
   with self.assertRaisesRegex(ValueError,'instruction column blank'):read_csv(p)
   p.write_text(f'{TEMPLATE_NOTE},Action,Category,Name\n,add,Zones,Test\n')
   self.assertEqual(read_csv(p)[0][1]['Name'],'Test')
 @unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE')
 def test_full_generated_template_import_and_save(self):
  e=Editor(SOURCE);r=e.rows(CHANNELS)[0];i=uid(r)
  with tempfile.TemporaryDirectory() as d:
   p=write_template_current(d)
   with p.open(encoding='utf-8-sig',newline='') as f:headers=next(csv.reader(f))
   with p.open('a',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=headers);w.writerow({'Action':'update','Category':'Channels','Record UUID':i,'Timeout (seconds)':'177'})
   result=preview_csv(e,p);result.commit(e)
   out=Path(d)/'edited.xctb';e.save(out)
   self.assertEqual(value(Editor(out).get(CHANNELS,i),'CP_TOT'),'177')
