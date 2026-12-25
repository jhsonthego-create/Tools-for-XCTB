"""RC2 regression tests for user-confirmed bandwidth enum and CSV overwrite."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from editor import BANDWIDTH_FIELD, CPS_BANDWIDTH, bandwidth_label
from grid import Grid, CHANNELS, write_csv
from xctb_core import set_value, value
from test_bulk_bandwidth import fixture
from app import App

class ConfirmedBandwidth(unittest.TestCase):
    def setUp(self):
        self.ed=fixture()
    def set_bw(self,i,v):
        set_value(self.ed.get(CHANNELS,i),BANDWIDTH_FIELD,v)
    def get_bw(self,i):
        return value(self.ed.get(CHANNELS,i),BANDWIDTH_FIELD)
    def test_actual_values_grid(self):
        self.set_bw('a','STR_12PT5KHZ');self.set_bw('b','STR_25KHZ')
        self.ed._bandwidth_tokens=self.ed._observed_bandwidth_choices()
        self.assertEqual(self.ed.bandwidth_choices(),CPS_BANDWIDTH)
        self.assertEqual(bandwidth_label('STR_12PT5KHZ'),'12.5')
        self.assertEqual(bandwidth_label('STR_25KHZ'),'25')
        grid=Grid(self.ed)
        self.assertEqual(grid.bykey[(CHANNELS,'a')].cells['Bandwidth (kHz)'],'12.5')
        self.assertEqual(grid.bykey[(CHANNELS,'b')].cells['Bandwidth (kHz)'],'25')
    def test_single_bandwidth_archive_and_undo(self):
        for start,end in [('12.5','25'),('25','12.5')]:
            for i in 'ab':self.set_bw(i,CPS_BANDWIDTH[start])
            self.ed._bandwidth_tokens=self.ed._observed_bandwidth_choices()
            self.assertEqual(self.ed.bandwidth_choices(),CPS_BANDWIDTH)
            self.ed.perform('bulk_edit',ids=['a','b'],changes={BANDWIDTH_FIELD:end})
            self.assertEqual(self.get_bw('a'),CPS_BANDWIDTH[end])
            self.assertEqual(self.get_bw('b'),CPS_BANDWIDTH[end])
            self.ed.undo()
            self.assertEqual(self.get_bw('a'),CPS_BANDWIDTH[start])
    def test_unknown_enum_stays_unavailable(self):
        self.set_bw('a','UNVERIFIED');self.set_bw('b','UNVERIFIED')
        self.ed._bandwidth_tokens=self.ed._observed_bandwidth_choices()
        self.assertEqual(self.ed.bandwidth_choices(),{})
        self.assertNotIn(BANDWIDTH_FIELD,self.ed.bulk_fields(['a','b']))

class ExportOverwrite(unittest.TestCase):
    def setUp(self):
        self.rows=Grid(fixture()).rows
    def test_overwrite_and_unconfirmed_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'export.csv';p.write_text('old export')
            with self.assertRaises(FileExistsError):write_csv(p,self.rows,{})
            self.assertEqual(p.read_text(),'old export')
            write_csv(p,self.rows,{},overwrite=True)
            with p.open(encoding='utf-8-sig',newline='') as f:
                data=list(csv.DictReader(f))
            self.assertEqual(len(data),len(self.rows))
            self.assertEqual(data[0]['Record UUID'],self.rows[0].id)
            self.assertEqual(list(Path(tmp).iterdir()),[p])
    def test_failed_replacement_preserves_old_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'export.csv';p.write_bytes(b'old export')
            with patch('os.replace',side_effect=PermissionError('locked')):
                with self.assertRaises(PermissionError):write_csv(p,self.rows,{},overwrite=True)
            self.assertEqual(p.read_bytes(),b'old export')
            self.assertEqual(list(Path(tmp).iterdir()),[p])
    def test_gui_confirmed_save_and_cancel(self):
        obj=Mock();obj.visible=self.rows;obj.hits={}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'export.csv';p.write_text('old')
            with patch('app.filedialog.asksaveasfilename',return_value=str(p)) as dialog, patch('app.messagebox.showinfo') as info:
                App.export_rows(obj)
                self.assertTrue(dialog.call_args.kwargs['confirmoverwrite'])
                info.assert_called_once();obj.error.assert_not_called()
            after=p.read_bytes();self.assertNotEqual(after,b'old')
            with patch('app.filedialog.asksaveasfilename',return_value=''), patch('app.messagebox.showinfo') as info:
                App.export_rows(obj)
                info.assert_not_called()
            self.assertEqual(p.read_bytes(),after)
if __name__=='__main__':unittest.main()
