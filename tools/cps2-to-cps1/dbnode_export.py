#!/usr/bin/env python3
"""Export ordinary channel and zone inventory from decoded DBNode XML, locally."""
import argparse,csv,json,os,tempfile,shutil
from pathlib import Path
import xml.etree.ElementTree as ET
from dbnode_plan import groups,vals,enabled,T

CHANNEL_FIELDS={'alias':'CP_CNVPERSALIAS','mode':'CP_PERSTYPE','rx_mhz':'CP_RXFREQ','tx_mhz':'CP_TXFREQ','rx_only':'CP_RXONLYEN'}

def extract(root):
    g=groups(root); channels=[]; by_uuid={}; zones=[]
    for i,r in enumerate(g.get('ConventionalPersonality',[]),1):
        v=vals(r); row={'channel_row':i,**{k:v.get(f) for k,f in CHANNEL_FIELDS.items()}}
        row['requires_protection_review']=any(enabled(v.get(k)) for k in ('CP_VOICEPRIVACYEN','CP_RASDATAITEM','CP_VERTEXPRIVACYENABLE','CP_FIXEDPRIVACYKEYDECRYPTIONENABLE'))
        channels.append(row); uid=r.get('UUID')
        if uid:
            if uid in by_uuid: raise ValueError('Duplicate channel UUID; refusing ambiguous export')
            by_uuid[uid]=row
    for i,z in enumerate(g.get('Zone',[]),1):
        name=vals(z).get('ZP_ZONEALIAS'); items=next((x for x in z if x.get('Name')=='ZoneItems'),[])
        for j,m in enumerate((x for x in items if x.get(T)=='Record'),1):
            target=vals(m).get('ZP_PERSIT'); ch=by_uuid.get(target)
            zones.append({'zone_row':i,'zone':name,'position':j,'channel_row':ch['channel_row'] if ch else None,
                          'channel':ch['alias'] if ch else None,'status':'resolved' if ch else 'unresolved'})
    return {'channels':channels,'zone_members':zones,'unresolved_zone_members':sum(r['status']=='unresolved' for r in zones)}

def cell(value):
    # CSV is intended for spreadsheets; preserve the raw alias in JSON.
    return "'"+value if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@')) else value

def export(data,out):
    if out.exists(): raise FileExistsError('Choose a new output directory')
    out.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.inventory-',dir=out.parent))
    try:
        (stage/'inventory.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        for key,fields in [('channels',['channel_row',*CHANNEL_FIELDS,'requires_protection_review']),('zone_members',['zone_row','zone','position','channel_row','channel','status'])]:
            with (stage/f'{key}.csv').open('w',newline='',encoding='utf-8-sig') as f:
                w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:cell(v) for k,v in row.items()} for row in data[key])
        if out.exists(): raise FileExistsError('Output directory already exists')
        stage.rename(out)
    finally:
        if stage.exists(): shutil.rmtree(stage)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('--outdir',type=Path,required=True);a=p.parse_args()
    try:
        data=extract(ET.parse(a.source).getroot());export(data,a.outdir.resolve());print(f"Exported {len(data['channels'])} channels and {len(data['zone_members'])} zone assignments; {data['unresolved_zone_members']} unresolved. Outputs are private.")
    except (OSError,ValueError,ET.ParseError) as e:p.exit(1,f'ERROR: {e}\n')
if __name__=='__main__':main()
