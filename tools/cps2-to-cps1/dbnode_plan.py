#!/usr/bin/env python3
"""Read-only CPS2 DBNode inventory, destination capacity and alias planning."""
import argparse, collections, json, re
from pathlib import Path
import xml.etree.ElementTree as ET
T='{http://www.w3.org/2001/XMLSchema-instance}type'

def groups(root):
    if root.tag.rsplit('}',1)[-1]!='DBNode': raise ValueError('Expected decoded DBNode XML')
    top=next((x for x in root if x.get(T)=='Record'),None)
    if top is None: raise ValueError('Missing DBNode root record')
    return {x.get('Name'): [r for r in x if r.get(T)=='Record'] for x in top if x.get('Name')}

def vals(record): return {x.get('Name'):x.get('Value') for x in record if x.get('Name')}
def enabled(v): return str(v or '').strip().casefold() not in ('','0','false','none')
def alias_map(names,limit):
    if limit<2: raise ValueError('Alias limit must be at least 2')
    taken=set(); result=[]
    for name in names:
        name=name or 'UNNAMED'; base=name[:limit]; candidate=base; i=1
        while candidate.casefold() in taken:
            suffix=str(i)
            if len(suffix)>=limit: raise ValueError('Alias namespace exhausted')
            candidate=name[:limit-len(suffix)]+suffix; i+=1
        taken.add(candidate.casefold()); result.append((name,candidate))
    return result

def plan(root,sl300=False,include_names=False):
    g=groups(root); channels=g.get('ConventionalPersonality',[]); zones=g.get('Zone',[])
    zrows=[]
    for z in zones:
        name=vals(z).get('ZP_ZONEALIAS') or ''
        sub=next((x for x in z if x.get('Name')=='ZoneItems'),[])
        zrows.append((name,sum(x.get(T)=='Record' for x in sub)))
    counts={k:len(v) for k,v in g.items()}
    protected=sum(any(enabled(vals(r).get(k)) for k in ('CP_VOICEPRIVACYEN','CP_RASDATAITEM','CP_VERTEXPRIVACYENABLE','CP_FIXEDPRIVACYKEYDECRYPTIONENABLE')) for r in channels)
    report={'record_counts':counts,'channel_modes':dict(collections.Counter(vals(r).get('CP_PERSTYPE') or 'unknown' for r in channels)),
            'zones':len(zrows),'zone_member_counts':[n for _,n in zrows], 'protected_channel_review_count':protected,'writes_codeplug':False}
    if sl300:
        user_zones=sum(name.casefold()!='channel pool' for name,_ in zrows)
        report['sl300']={'planning_channel_limit':99,'planning_user_zone_limit':2,'source_channels':len(channels),'source_user_zones':user_zones,
                         'fits_channel_limit':len(channels)<=99,'fits_user_zone_limit':user_zones<=2,
                         'channel_alias_limit':12,'digital_contact_alias_limit':4,'other_name_limit_assumption':12,
                         'minimum_channel_banks':(len(channels)+98)//99,'note':'Channel-only lower bound; zone grouping and dependencies may require more banks.'}
    if include_names:
        report['private_zone_names_and_counts']=zrows
        if sl300:
            report['private_alias_plan']={}
            for group,field,limit in [('ConventionalPersonality','CP_CNVPERSALIAS',12),('Zone','ZP_ZONEALIAS',12),('PCRContacts','ContactName',4),('ScanItems','SP_SCANLISTALIAS',12),('RoamList','SSP_SCANLISTALIAS',12),('DigitalRXGroupList','RXTG_RXTGLISTALIAS',12)]:
                report['private_alias_plan'][group]=alias_map([vals(r).get(field) for r in g.get(group,[])],limit)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source',type=Path); p.add_argument('--sl300',action='store_true');p.add_argument('--include-names',action='store_true',help='Private output; includes original aliases'); a=p.parse_args()
    try: print(json.dumps(plan(ET.parse(a.source).getroot(),a.sl300,a.include_names),indent=2))
    except (OSError,ValueError,ET.ParseError) as e: p.exit(1,f'ERROR: {e}\n')
if __name__=='__main__': main()
