"""Save/close regression for the real model and desktop controller."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from app import App
from editor import Editor, uid, value
from grid import CHANNELS

SOURCE=os.environ.get('XCTB_TEST_SOURCE')

class ControllerTests(unittest.TestCase):
 def controller(self,dirty=False,draft=False):
  c=Mock()
  c.ed=Mock(dirty=dirty)
  c.pending_form.return_value=draft
  c.confirm_leave.side_effect=lambda:App.confirm_leave(c)
  c.save.return_value=True
  return c
 def test_clean_close_no_prompt(self):
  c=self.controller()
  with patch('app.messagebox.askyesnocancel') as prompt:
   App.close(c);prompt.assert_not_called();c.destroy.assert_called_once()
 def test_cancel_keeps_open(self):
  c=self.controller(True)
  with patch('app.messagebox.askyesnocancel',return_value=None):
   App.close(c);c.destroy.assert_not_called();c.save.assert_not_called()
 def test_discard_closes_without_save(self):
  c=self.controller(True)
  with patch('app.messagebox.askyesnocancel',return_value=False):
   App.close(c);c.destroy.assert_called_once();c.save.assert_not_called()
 def test_yes_closes_only_if_save_succeeds(self):
  for success in (False,True):
   c=self.controller(True);c.save.return_value=success
   with patch('app.messagebox.askyesnocancel',return_value=True):
    App.close(c);c.save.assert_called_once()
    self.assertEqual(c.destroy.call_count,int(success))
 def test_draft_only_prompts(self):
  c=self.controller(False,True)
  with patch('app.messagebox.askyesnocancel',return_value=None) as prompt:
   App.close(c);prompt.assert_called_once();c.destroy.assert_not_called()
 def test_save_dialog_cancel_leaves_draft(self):
  c=self.controller(True,True)
  with patch('app.filedialog.asksaveasfilename',return_value=''):
   self.assertFalse(App.save(c))
  c.apply.assert_not_called();c.ed.save.assert_not_called()
 def test_invalid_draft_blocks_save(self):
  c=self.controller(False,True);c.apply.return_value=False
  with patch('app.filedialog.asksaveasfilename',return_value='new.xctb'):
   self.assertFalse(App.save(c))
  c.ed.save.assert_not_called()
 def test_save_failure_does_not_report_success(self):
  c=self.controller(True);c.apply.return_value=True;c.ed.save.side_effect=OSError('disk failure')
  with patch('app.filedialog.asksaveasfilename',return_value='new.xctb'),patch('app.messagebox.showinfo') as info:
   self.assertFalse(App.save(c));info.assert_not_called()
  c.error.assert_called_once();c.update_dirty_title.assert_not_called()
 def test_save_applies_draft_first(self):
  c=self.controller(False,True);c.apply.return_value=True
  with patch('app.filedialog.asksaveasfilename',return_value='new.xctb'),patch('app.messagebox.showinfo'):
   self.assertTrue(App.save(c))
  c.apply.assert_called_once();c.ed.save.assert_called_once_with('new.xctb');c.update_dirty_title.assert_called_once()
 def test_open_cancel_preserves_old_editor(self):
  c=self.controller(True);previous=c.ed
  with patch('app.filedialog.askopenfilename',return_value='other.xctb'),patch('app.messagebox.askyesnocancel',return_value=None),patch('app.Editor') as loader:
   App.open(c);loader.assert_not_called();self.assertIs(c.ed,previous)
 def test_open_failure_preserves_old_editor(self):
  c=self.controller(True);previous=c.ed
  with patch('app.filedialog.askopenfilename',return_value='bad.xctb'),patch('app.messagebox.askyesnocancel',return_value=False),patch('app.Editor',side_effect=ValueError('bad archive')):
   App.open(c);self.assertIs(c.ed,previous);c.error.assert_called_once()
 def test_pending_mapping_and_validation(self):
  c=Mock();c.ed=Mock();c.i='channel';c.g=CHANNELS
  a,b=Mock(),Mock();a.get.return_value='same';b.get.return_value='Yes'
  c.inputs={'a':(a,None),'b':(b,{'Yes':'True','No':'False'})};c.form_initial={'a':'same','b':'No'}
  c.pending_form.side_effect=lambda:App.pending_form(c)
  self.assertTrue(App.pending_form(c));self.assertTrue(App.apply(c))
  c.ed.perform.assert_called_once_with('edit',g=CHANNELS,i='channel',changes={'b':'True'})
  b.get.return_value='No';self.assertFalse(App.pending_form(c))

@unittest.skipUnless(SOURCE,'Set XCTB_TEST_SOURCE')
class ModelTests(unittest.TestCase):
 def test_real_save_checkpoint_undo_and_failure(self):
  e=Editor(SOURCE);self.assertFalse(e.dirty)
  p=e.rows(CHANNELS)[0];i=uid(p);original=value(p,'CP_TOT')
  changed='179' if original!='179' else '178'
  e.perform('edit',g=CHANNELS,i=i,changes={'CP_TOT':changed})
  self.assertTrue(e.dirty)
  with tempfile.TemporaryDirectory() as d:
   dest=Path(d)/'new.xctb';e.save(dest)
   self.assertFalse(e.dirty)
   self.assertEqual(value(Editor(dest).get(CHANNELS,i),'CP_TOT'),changed)
   self.assertTrue(e.undo_stack) # saving must not erase undo
   e.undo();self.assertTrue(e.dirty)
   with self.assertRaises(ValueError):e.save(dest)
   self.assertTrue(e.dirty)
   e.save(Path(d)/'undo.xctb');self.assertFalse(e.dirty)
 def test_noop_and_rollback_not_dirty(self):
  e=Editor(SOURCE);p=e.rows(CHANNELS)[0];i=uid(p)
  e.perform('edit',g=CHANNELS,i=i,changes={'CP_TOT':value(p,'CP_TOT')})
  self.assertFalse(e.dirty)
  with self.assertRaises(ValueError):e.perform('edit',g=CHANNELS,i=i,changes={'CP_TOT':'999999'})
  self.assertFalse(e.dirty)
