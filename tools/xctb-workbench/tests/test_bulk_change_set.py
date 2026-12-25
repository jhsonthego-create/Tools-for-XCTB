"""Mixed-mode bulk change set, using synthetic channel and alias records only."""
import unittest
from unittest.mock import Mock, patch
from lxml import etree as ET
from editor import BANDWIDTH_FIELD
from xctb_core import child,value,stable_fingerprint,set_value
from grid import CHANNELS
from app import App
from test_bulk_bandwidth import fixture,record,group

DIGITAL={
 'CP_COLORCODE':'7','CP_TGLISTIT':'rx-group','CP_UKPPERS':'contact',
 'CP_MLTSTPSNLTIND':'True','CP_SLTASSGMNT':'SLOT2',
 'CP_MYCALLADCRTR':'FOLLOW_ADMIT_CRITERIA','CP_TXINHXPLEN':'MTCHCLRCD',
 'CP_PRVTCLSTPOP':'True','CP_DEVMEDFORINDDATACALL':'True',
 'CP_VOICEPRIVACYEN':'True','PRIVACY_KEY':'privacy-alias',
 'RAS_ENABLED':'True','RAS_KEY':'ras-alias',
}
DMR_EXTRA={'CP_UKPPERS':'NONE','CP_TGLISTIT':'NONE',
 'CP_MYCALLADCRTR':'ALWAYS','CP_PRVTCLSTPOP':'False','CP_DEVMEDFORINDDATACALL':'False',
 'CP_AESPRVCYIT':'NONE','CP_VERTEXPRIVACYENABLE':'False',
 'CP_VOICEPRIVACYEN':'False','CP_ENHCPRVCYIT':'NONE','CP_RASDATAITEM':'NONE'}

def full_fixture():
 ed=fixture();top=ed.doc.db[0]
 c=ed.get(CHANNELS,'c')
 for k,v in DMR_EXTRA.items():ET.SubElement(c,'Node',Name=k,Value=v)
 contacts=ed.doc.groups['PCRContacts']
 valid=record(contacts,'contact',{'ContactName':'Synthetic digital contact'})
 record(group(valid,'DigitalCalls'),'digital-call',{'DU_CALLTYPE':'GRPCALL','DU_CALLLSTID':'1234567'})
 record(contacts,'analog-contact',{'ContactName':'Synthetic analog contact'})
 rx=group(top,'DigitalRXGroupList');ed.doc.groups['DigitalRXGroupList']=rx
 record(rx,'rx-group',{'RXTG_RXTGLISTALIAS':'Synthetic RX group'})
 security=group(top,'Security');ed.doc.groups['Security']=security
 s=record(security,'security')
 record(group(s,'EnhancedPrivacyKeys'),'privacy-alias',{'ENHPRI_PKEYALIAS':'Synthetic privacy alias'})
 record(group(s,'RASKeys'),'ras-alias',{'RASDATA_RASALIAS':'Synthetic RAS alias'})
 ed.doc.validate();return ed

class BulkChangeSet(unittest.TestCase):
 def setUp(self):self.ed=full_fixture()
 def targets(self,ids,changes):
  fields=self.ed.bulk_change_fields(ids)
  return {f:fields[f][2] for f in changes}
 def test_requested_fields_all_available_on_dmr(self):
  fields=self.ed.bulk_change_fields(['c'])
  self.assertTrue(set(DIGITAL)<=set(fields))
  self.assertTrue(all(fields[f][2]==('c',) for f in DIGITAL))
  self.assertNotIn('CP_CNVPERSALIAS',fields)
  self.assertNotIn(BANDWIDTH_FIELD,fields)
 def test_mixed_modes_scope_and_single_undo(self):
  ids=['a','b','c'];changes={**DIGITAL,'CP_TXINHXPLEN':'ONCHNNLFREE','CP_TXPWR':'HIGHPWR',BANDWIDTH_FIELD:'25'}
  targets=self.targets(ids,changes);before=stable_fingerprint(self.ed.doc.db)
  self.assertEqual(targets['CP_COLORCODE'],('c',))
  self.assertEqual(targets[BANDWIDTH_FIELD],('a','b'))
  self.assertEqual(targets['CP_TXPWR'],tuple(ids))
  preview=self.ed.preview_bulk_change_set(ids,changes,targets)
  self.assertTrue(any(f=='RAS_ENABLED' and i=='c' for i,_,f,*_ in preview))
  self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
  self.assertFalse(self.ed.undo_stack)
  self.ed.perform('bulk_change_set',ids=ids,changes=changes,targets=targets)
  d=self.ed.get(CHANNELS,'c')
  for f,v in changes.items():
   if f in ('RAS_ENABLED','PRIVACY_KEY','RAS_KEY',BANDWIDTH_FIELD):continue
   self.assertEqual(value(d,f),v)
  self.assertEqual(value(d,'CP_ENHCPRVCYIT'),'privacy-alias')
  self.assertEqual(value(d,'CP_RASDATAITEM'),'ras-alias')
  for i in 'ab':
   r=self.ed.get(CHANNELS,i)
   self.assertEqual(value(r,BANDWIDTH_FIELD),'BW25KHZ')
   self.assertEqual(value(r,'CP_COLORCODE'),'1')
   self.assertIsNone(value(r,'CP_RASDATAITEM'))
  self.assertEqual(len(self.ed.undo_stack),1)
  self.ed.undo();self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
 def test_dmr_mode_specific_admit(self):
  changes=dict(DIGITAL);ids=['c']
  self.ed.perform('bulk_change_set',ids=ids,changes=changes,targets=self.targets(ids,changes))
  self.assertEqual(value(self.ed.get(CHANNELS,'c'),'CP_TXINHXPLEN'),'MTCHCLRCD')
 def test_unavailable_fields_not_guessed(self):
  c=self.ed.get(CHANNELS,'c');set_value(c,'CP_AESPRVCYIT','unknown-variant')
  fields=self.ed.bulk_change_fields(['a','c'])
  self.assertNotIn('PRIVACY_KEY',fields);self.assertNotIn('CP_VOICEPRIVACYEN',fields)
  self.assertIn('RAS_KEY',fields)
 def test_stale_or_invalid_targets_fail_before_mutation(self):
  ids=['a','c'];before=stable_fingerprint(self.ed.doc.db)
  for changes,targets in [({'CP_COLORCODE':'7'},{'CP_COLORCODE':['a','c']}),({'CP_COLORCODE':'7'},{'CP_COLORCODE':[]}),({'CP_CNVPERSALIAS':'name'},{'CP_CNVPERSALIAS':['a','c']}),({'CP_COLORCODE':'7'},{}),({'CP_COLORCODE':'7'},{'CP_COLORCODE':['c','c']})]:
   with self.assertRaises(ValueError):self.ed.perform('bulk_change_set',ids=ids,changes=changes,targets=targets)
   self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
  self.assertFalse(self.ed.undo_stack)
 def test_invalid_later_digital_value_rolls_back_analog(self):
  ids=['a','c'];changes={'CP_TXPWR':'HIGHPWR','CP_COLORCODE':'16'}
  before=stable_fingerprint(self.ed.doc.db);targets=self.targets(ids,changes)
  for apply in (lambda:self.ed.preview_bulk_change_set(ids,changes,targets),lambda:self.ed.perform('bulk_change_set',ids=ids,changes=changes,targets=targets)):
   with self.assertRaises(ValueError):apply()
   self.assertEqual(stable_fingerprint(self.ed.doc.db),before)
  self.assertFalse(self.ed.undo_stack)
 def test_security_reference_validation(self):
  for changes in ({'CP_VOICEPRIVACYEN':'True'},{'RAS_ENABLED':'True'},{'PRIVACY_KEY':'not-an-alias'},{'RAS_KEY':'not-an-alias'}):
   with self.assertRaises(ValueError):self.ed.perform('bulk_change_set',ids=['c'],changes=changes,targets=self.targets(['c'],changes))
  self.assertFalse(self.ed.undo_stack)
 def test_widget_values_use_validated_options_and_aliases(self):
  obj=Mock();obj.ed=self.ed
  class Var:
   def __init__(self,value=''):self.v=value
   def set(self,v):self.v=v
   def get(self):return self.v
  with patch('app.tk.StringVar',Var),patch('app.ttk.Combobox') as combo,patch('app.ttk.Spinbox') as spin:
   for f in ('CP_MLTSTPSNLTIND','CP_PRVTCLSTPOP','CP_DEVMEDFORINDDATACALL','CP_VOICEPRIVACYEN','RAS_ENABLED'):
    App.field_widget(obj,None,f,'False',['c'],bulk=True)
    self.assertEqual(combo.call_args.kwargs['values'],('True','False'))
   App.field_widget(obj,None,'CP_COLORCODE','1',['c'],bulk=True)
   self.assertEqual(spin.call_args.kwargs['to'],15)
   App.field_widget(obj,None,'CP_SLTASSGMNT','SLOT1',['c'],bulk=True)
   self.assertEqual(combo.call_args.kwargs['values'],('SLOT1','SLOT2'))
   for f,expected in [('CP_UKPPERS','contact'),('CP_TGLISTIT','rx-group'),('PRIVACY_KEY','privacy-alias'),('RAS_KEY','ras-alias'),('CP_TXINHXPLEN','MTCHCLRCD'),('CP_MYCALLADCRTR','FOLLOW_ADMIT_CRITERIA')]:
    _,_,mapping=App.field_widget(obj,None,f,'NONE',['c'],bulk=True)
    self.assertIn(expected,mapping.values())
    self.assertNotIn('analog-contact',mapping.values())
if __name__=='__main__':unittest.main()
