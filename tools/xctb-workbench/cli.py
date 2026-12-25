import argparse,json
from pathlib import Path
from editor import Editor,SCHEMA,MEMBERS,records,child,value
p=argparse.ArgumentParser(description='Offline XCTB Workbench')
p.add_argument('source',type=Path);p.add_argument('--band',nargs=2)
s=p.add_subparsers(dest='command',required=True)
s.add_parser('inventory')
q=s.add_parser('search');q.add_argument('query');q.add_argument('--group',default='*');q.add_argument('--field');q.add_argument('--sort',default='Name');q.add_argument('--descending',action='store_true')
a=s.add_parser('apply');a.add_argument('plan',type=Path);a.add_argument('output',type=Path)
c=s.add_parser('csv-import');c.add_argument('csv',type=Path);c.add_argument('output',type=Path,nargs='?');c.add_argument('--preview',action='store_true');c.add_argument('--category')
args=p.parse_args()
try:
 ed=Editor(args.source,args.band)
except (OSError,ValueError) as exc:
 p.error(str(exc))
if args.command=='inventory':
 data={g:[{'id':i,'name':n,'fields':ed.fields(g,ed.get(g,i)),**({'members':[value(m,MEMBERS[g][1]) for m in records(child(ed.get(g,i),MEMBERS[g][0]))]} if g in MEMBERS else {})} for i,n in ed.choices(g)] for g in SCHEMA if g in ed.doc.groups}
 data['_member_choices']={g:ed.member_choices(g) for g in MEMBERS if g in ed.doc.groups}
 print(json.dumps(data,indent=2))
elif args.command=='search':
 from grid import Grid
 grid=Grid(ed)
 if args.group!='*' and args.group not in ed.doc.groups: p.error('Unknown group')
 cols=grid.columns(args.group)
 if args.field and args.field not in cols:p.error('Unknown field')
 if args.sort not in cols:p.error('Unknown sort field')
 hits=grid.sort(grid.search(args.group,args.query,args.field),args.sort,args.descending)
 print(json.dumps([{'group':r.group,'id':r.id,'matched_fields':m,'row':r.cells} for r,m in hits],indent=2))
elif args.command=='csv-import':
 from csv_import import preview_csv
 if not args.preview and args.output is None:p.error('Specify new output path or --preview')
 preview=preview_csv(ed,args.csv,args.category)
 print(f'{preview.rows} rows; {len(preview.changes)} changes; {preview.ignored_raw} raw cells ignored')
 for line in preview.changes:print(line)
 if not args.preview:preview.commit(ed);ed.save(args.output);print('Verified output:',args.output)
else:
 for op in json.loads(args.plan.read_text(encoding='utf-8')):
  op=dict(op);ed.perform(op.pop('action'),**op)
 ed.save(args.output)
 print('Verified output:',args.output)
