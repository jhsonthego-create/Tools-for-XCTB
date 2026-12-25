"""Synthetic XML editor/transaction tests. No vendor archives, keys or radio I/O."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from lxml import etree as ET
from editor import Editor, BANDWIDTH_FIELD, bandwidth_label
from grid import Grid, editable_field, CHANNELS
from csv_import import preview_csv, write_template
from xctb_core import XCTB, XSI_TYPE, child, value, stable_fingerprint

def record(parent, identity, fields=None, name=None):
    e=ET.SubElement(parent,'Node',UUID=identity)
    e.set(XSI_TYPE,'Record')
    if name:e.set('Name',name)
    for k,v in (fields or {}).items():ET.SubElement(e,'Node',Name=k,Value=v)
    return e
def group(parent,name):
    return ET.SubElement(parent,'Node',Name=name)
def fixture():
    db=ET.Element('DB',nsmap={'xsi':'http://www.w3.org/2001/XMLSchema-instance'})
    top=record(db,'top')
    gs={g:group(top,g) for g in (CHANNELS,'Zone','PCRContacts','ScanItems','RoamList')}
    z=record(gs['Zone'],'zone',{'ZP_ZONEALIAS':'Zone'})
    zm=group(z,'ZoneItems')
    for i,mode,bw in [('a','ANLGCONV','BW12P5KHZ'),('b','ANLGCONV','BW25KHZ'),('c','DGTLCONV6PT25','0')]:
        fields={'CP_CNVPERSALIAS':i,'CP_PERSTYPE':mode,BANDWIDTH_FIELD:bw,'CP_RXFREQ':'155.0','CP_TXFREQ':'155.0','CP_RXONLY':'False','CP_RXONLYEN':'False','CP_TXPWR':'LOWPWR','CP_TOT':'60','CP_SCNROAMLISTIT':'NONE','CP_XSQCHTY':'CSQ','CP_TXSQCHTY':'CSQ','CP_TXINHXPLEN':'ALWAYS','CP_COLORCODE':'1','CP_SLTASSGMNT':'SLOT1','CP_MLTSTPSNLTIND':'False'}
        record(gs[CHANNELS],i,fields)
        record(zm,'member-'+i,{'ZP_PERSIT':i})
    doc=object.__new__(XCTB);doc.db=db;doc.groups=gs
    ed=object.__new__(Editor);ed.doc=doc;ed.band=(Decimal(136),Decimal(174));ed.undo_stack=[];ed.qc_tones={};ed._bandwidth_tokens=ed._observed_bandwidth_choices();ed.original=ed.saved_fingerprint=stable_fingerprint(db);ed.general_original={}
    doc.validate()
    return ed
class BulkBandwidth(unittest.TestCase):
    def setUp(self):self.ed=fixture()
    def get(self,i,f):return value(self.ed.get(CHANNELS,i),f)
    def test_grid_order_and_mode(self):
        grid=Grid(self.ed);cols=grid.default_columns(CHANNELS)
        self.assertEqual(cols[cols.index('Mode')+1],'Bandwidth (kHz)')
        self.assertEqual([grid.bykey[(CHANNELS,i)].cells['Bandwidth (kHz)'] for i in 'abc'],['12.5','25','12.5'])
        self.assertEqual(editable_field(self.ed,CHANNELS,'a','Bandwidth (kHz)'),BANDWIDTH_FIELD)
        self.assertIsNone(editable_field(self.ed,CHANNELS,'c','Bandwidth (kHz)'))
    def test_bulk_no_name_mode_specific(self):
        common=self.ed.bulk_fields(['a','c'])
        self.assertNotIn('CP_CNVPERSALIAS',common)
        self.assertNotIn(BANDWIDTH_FIELD,common)
        self.assertNotIn('CP_COLORCODE',common)
        self.assertIn('CP_TXPWR',common)
        self.assertIn(BANDWIDTH_FIELD,self.ed.bulk_fields(['a','b']))
        with self.assertRaises(ValueError):self.ed.perform('bulk_edit',ids=['a','b'],changes={'CP_CNVPERSALIAS':'new'})
    def test_preview_atomic_and_undo(self):
        before=stable_fingerprint(self.ed.doc.db)
        changes={BANDWIDTH_FIELD:'25','CP_TXPWR':'HIGHPWR'}
        rows=self.ed.preview_bulk(['a','b'],changes)
        self.assertEqual(len(rows),3)
        self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
        self.assertFalse(self.ed.undo_stack)
        self.ed.perform('bulk_edit',ids=['a','b'],changes=changes)
        self.assertEqual(self.get('a',BANDWIDTH_FIELD),'BW25KHZ')
        self.assertEqual(self.get('c',BANDWIDTH_FIELD),'0')
        self.assertEqual(len(self.ed.undo_stack),1)
        # Observed original token remains available even if no current row uses it.
        self.ed.perform('bulk_edit',ids=['a','b'],changes={BANDWIDTH_FIELD:'12.5'})
        self.assertEqual(self.get('b',BANDWIDTH_FIELD),'BW12P5KHZ')
        self.ed.undo();self.ed.undo()
        self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
    def test_invalid_late_change_rolls_back(self):
        before=stable_fingerprint(self.ed.doc.db)
        changes={'CP_TXPWR':'HIGHPWR','CP_TOT':'601'}
        for action in (lambda:self.ed.preview_bulk(['a','b'],changes),lambda:self.ed.perform('bulk_edit',ids=['a','b'],changes=changes)):
            with self.assertRaises(ValueError):action()
            self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
            self.assertFalse(self.ed.undo_stack)
    def test_rollback_after_first_row_processed(self):
        before=stable_fingerprint(self.ed.doc.db)
        original=self.ed._edit
        def fail_second(g,i,changes):
            if i=='b':
                self.assertEqual(self.get('a','CP_TXPWR'),'HIGHPWR')
                raise ValueError('synthetic second-row failure')
            return original(g,i,changes)
        with patch.object(self.ed,'_edit',side_effect=fail_second):
            with self.assertRaisesRegex(ValueError,'second-row failure'):
                self.ed.perform('bulk_edit',ids=['a','b'],changes={'CP_TXPWR':'HIGHPWR'})
        self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
        self.assertFalse(self.ed.undo_stack)
    def test_unknown_enum_and_missing_choice(self):
        self.assertIsNone(bandwidth_label('1'))
        self.assertIsNone(bandwidth_label('WIDE'))
        self.ed._bandwidth_tokens={'12.5':'BW12P5KHZ'}
        with self.assertRaises(ValueError):self.ed.perform('edit',g=CHANNELS,i='a',changes={BANDWIDTH_FIELD:'25'})
    def test_csv_preview_and_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'changes.csv'
            with p.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['Record UUID','Bandwidth (kHz)']);w.writerow(['a','25'])
            preview=preview_csv(self.ed,p,CHANNELS)
            self.assertEqual(self.get('a',BANDWIDTH_FIELD),'BW12P5KHZ')
            preview.commit(self.ed)
            self.assertEqual(self.get('a',BANDWIDTH_FIELD),'BW25KHZ')
            template=Path(tmp)/'template.csv';write_template(template)
            with template.open(encoding='utf-8-sig') as f:self.assertIn('Bandwidth (kHz)',next(csv.reader(f)))
    def test_raw_not_editable(self):
        self.assertIsNone(editable_field(self.ed,CHANNELS,'a','Raw / CP_CHNLBWDTH'))
        with self.assertRaises(ValueError):self.ed.perform('bulk_edit',ids=['a','b'],changes={'CP_PERSTYPE':'DGTLCONV6PT25'})
if __name__=='__main__':unittest.main()
