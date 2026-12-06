import json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
NS='{http://www.w3.org/2001/XMLSchema-instance}type'
def node(parent,typ,name=None,**kw):
    if name: kw['Name']=name
    return ET.SubElement(parent,'DBNode',{NS:typ,**kw})
def field(p,n,v): return node(p,'DBField',n,Value=v)
def fixture():
    r=ET.Element('DBNode',OriginalVersion='SYNTHETIC'); b=node(r,'Record',SetName='Synthetic radio')
    contacts=node(b,'RefSet','PCRContacts'); c=node(contacts,'Record',UUID='synthetic-contact');field(c,'ContactName','DEMO GROUP')
    d=node(node(c,'RefSet','DigitalCalls'),'Record');field(d,'DU_CALLLSTID','123');field(d,'DU_CALLTYPE','GRPCALL')
    q=node(contacts,'Record',UUID='synthetic-qcii');field(q,'ContactName','DEMO TONE');q=node(node(q,'RefSet','QuikCallIICalls'),'Record');field(q,'QU_CALLFORMAT','AB');field(q,'QU_TONEATXFRE','500');field(q,'QU_TONEBTXFRE','600')
    c=node(node(b,'RefSet','ConventionalPersonality'),'Record',UUID='synthetic-channel');field(c,'CP_CNVPERSALIAS','DEMO CHANNEL');field(c,'CP_PERSTYPE','DGTL');field(c,'CP_RXFREQ','146.52');field(c,'CP_TXFREQ','146.52');field(c,'CP_UKPPERS','synthetic-contact')
    z=node(node(b,'RefSet','Zone'),'Record',UUID='synthetic-zone');field(z,'ZP_ZONEALIAS','DEMO ZONE');field(node(node(z,'RefSet','ZoneItems'),'Record'),'ZP_PERSIT','synthetic-channel')
    return r
class ViewerTests(unittest.TestCase):
    def test_linked_viewers_and_optional_reference(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);src=t/'synthetic.xml';ET.ElementTree(fixture()).write(src,encoding='utf-8');ref=t/'reference.json';ref.write_text(json.dumps([dict(name='DEMO TONE',cap='123',a='500',b='600',duration='',aliases=['DEMO TONE'])]))
            for cmd,extra in [('view-radio',[]),('view-foundry',[]),('view-foundry',['--qcii-reference',str(ref)])]:
                with self.subTest(cmd=cmd,reference=bool(extra)):
                    dst=t/f'{cmd}-{len(extra)}.html';subprocess.run([sys.executable,str(ROOT/'xctb_tools.py'),cmd,str(src),'-o',str(dst),*extra],check=True,capture_output=True)
                    html=dst.read_text(encoding='utf-8');data=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',html,re.S).group(1));self.assertEqual(data['meta']['unresolvedReferences'],0)
                    self.assertEqual(data['zones'][0]['channels'][0]['contactName'],'DEMO GROUP');self.assertEqual(data['zones'][0]['channels'][0]['name'],'DEMO CHANNEL')
                    if cmd=='view-foundry':
                        self.assertEqual(len(data['qcii']),int(bool(extra)));self.assertEqual(len(data['additionalQcii']),int(not bool(extra)))
    def test_launcher_inventory(self):
        sys.path.insert(0,str(ROOT));import xctb_tools
        self.assertEqual(len(xctb_tools.TOOLS),31)
        for p in xctb_tools.TOOLS.values(): self.assertTrue((ROOT/p).is_file(),p)
