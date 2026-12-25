"""Desktop interface; run with python app.py."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from editor import BANDWIDTH_FIELD, bandwidth_label, Editor, SCHEMA, MEMBERS, ENUM, BOOL_FIELDS, KEY_FIELDS, FIELDS, value, records, child, uid
from grid import Grid, ALL, CHANNELS, QC_CONTACTS, editable_field

class App(tk.Tk):
 def __init__(self):
  super().__init__();self.title('XCTB Workbench 0.4.5 RC4');self.geometry('1440x850');self.minsize(900,650)
  self.ed=None;self.g=None;self.i=None;self.inputs={};self.form_initial={};self.gridmodel=None
  self.checked=set();self.rowkeys={};self.keyrows={};self.visible=[];self.hits={};self.sortkey='Original order';self.reverse=False;self.categories={};self._filter_job=None
  bar=ttk.Frame(self,padding=(12,8));bar.pack(fill='x')
  for label,fn in [('Open XCTB',self.open),('Save as…',self.save),('Undo',self.undo),('Radio band…',self.band),('Import CSV…',self.import_csv),('CSV template…',self.csv_template)]:
   ttk.Button(bar,text=label,command=fn).pack(side='left',padx=3)
  self.status=tk.StringVar(value='Open an existing CPS2 codeplug to begin.');ttk.Label(self,textvariable=self.status,padding=(12,0,12,5)).pack(fill='x')
  pane=ttk.Panedwindow(self,orient='vertical');pane.pack(fill='both',expand=True,padx=12,pady=(0,10))
  left=ttk.Frame(pane,padding=5);right=ttk.Frame(pane,padding=10);pane.add(left,weight=3);pane.add(right,weight=2)
  tools=ttk.Frame(left);tools.pack(fill='x')
  self.category=ttk.Combobox(tools,state='readonly',width=28);self.category.pack(side='left',padx=(0,8));self.category.bind('<<ComboboxSelected>>',self.change_category)
  ttk.Label(tools,text='Search').pack(side='left')
  self.filter=tk.StringVar();entry=ttk.Entry(tools,textvariable=self.filter,width=28);entry.pack(side='left',padx=5,fill='x',expand=True);self.filter.trace_add('write',self.schedule_filter)
  self.field=tk.StringVar(value='All fields');self.fieldpick=ttk.Combobox(tools,textvariable=self.field,state='readonly',width=23);self.fieldpick.pack(side='left',padx=4);self.fieldpick.bind('<<ComboboxSelected>>',self.refresh)
  ttk.Button(tools,text='Clear',command=lambda:self.filter.set('')).pack(side='left')
  tools2=ttk.Frame(left);tools2.pack(fill='x',pady=(6,4))
  ttk.Label(tools2,text='Sort by').pack(side='left')
  self.sortvar=tk.StringVar(value='Original order');self.sortpick=ttk.Combobox(tools2,textvariable=self.sortvar,state='readonly',width=24);self.sortpick.pack(side='left',padx=4);self.sortpick.bind('<<ComboboxSelected>>',lambda e:self.sort_by(self.sortvar.get(),False))
  self.sortbutton=ttk.Button(tools2,text='↑ Asc',command=lambda:self.sort_by(self.sortkey,not self.reverse));self.sortbutton.pack(side='left')
  self.allcols=tk.BooleanVar(value=False);ttk.Checkbutton(tools2,text='All columns',variable=self.allcols,command=self.refresh).pack(side='left',padx=10)
  ttk.Button(tools2,text='Full row…',command=self.full_row).pack(side='left')
  ttk.Button(tools2,text='Export matching rows…',command=self.export_rows).pack(side='left',padx=4)
  ttk.Button(tools2,text='Sort contacts A–Z',command=self.sort_contacts).pack(side='left',padx=4)
  checks=ttk.Frame(left);checks.pack(fill='x',pady=(0,4))
  ttk.Button(checks,text='Check visible channels',command=self.check_visible).pack(side='left',padx=(0,2))
  ttk.Button(checks,text='Clear checks',command=self.clear_checks).pack(side='left')
  self.bulkbutton=ttk.Button(checks,text='Bulk edit checked…',command=self.bulk,state='disabled');self.bulkbutton.pack(side='left',padx=4)
  self.movechecked=ttk.Button(checks,text='Move checked…',command=self.bulk_move,state='disabled');self.movechecked.pack(side='left',padx=2)
  self.deletechecked=ttk.Button(checks,text='Delete checked…',command=self.bulk_delete,state='disabled');self.deletechecked.pack(side='left',padx=2)
  self.count=tk.StringVar(value='0 rows | 0 checked');ttk.Label(checks,textvariable=self.count).pack(side='left',padx=8)
  listframe=ttk.Frame(left);listframe.pack(fill='both',expand=True)
  self.tree=ttk.Treeview(listframe,show='tree headings',selectmode='browse');self.tree.heading('#0',text='Check');self.tree.column('#0',width=55,minwidth=55,stretch=False,anchor='center')
  scroll=ttk.Scrollbar(listframe,orient='vertical',command=self.tree.yview);hscroll=ttk.Scrollbar(listframe,orient='horizontal',command=self.tree.xview);self.tree.configure(yscrollcommand=scroll.set,xscrollcommand=hscroll.set)
  listframe.rowconfigure(0,weight=1);listframe.columnconfigure(0,weight=1);self.tree.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns');hscroll.grid(row=1,column=0,sticky='ew')
  self.tree.tag_configure('even',background='#ffffff',foreground='#202020');self.tree.tag_configure('odd',background='#e9f0f7',foreground='#202020')
  self.tree.bind('<<TreeviewSelect>>',self.select);self.tree.bind('<Button-1>',self.click_check);self.tree.bind('<space>',self.keyboard_check);self.tree.bind('<Double-1>',self.double_row)
  controls=ttk.Frame(left);controls.pack(fill='x',pady=4)
  for label,fn in [('Edit contact…',self.contact_dialog),('Duplicate…',self.add),('Delete',self.delete),('↑ Move earlier',lambda:self.reorder(-1)),('↓ Move later',lambda:self.reorder(1)),('Move channel…',self.move)]:
   ttk.Button(controls,text=label,command=fn).pack(side='left',padx=2)
  ttk.Label(controls,text='Column sorting does not change radio order.').pack(side='left',padx=8)
  self.titlelabel=ttk.Label(right,text='Record details',font=('TkDefaultFont',15,'bold'));self.titlelabel.pack(anchor='w',pady=(0,12))
  detail=ttk.Frame(right);detail.pack(fill='both',expand=True)
  canvas=tk.Canvas(detail,highlightthickness=0);scroll=ttk.Scrollbar(detail,orient='vertical',command=canvas.yview);canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
  self.form=ttk.Frame(canvas);window=canvas.create_window((0,0),window=self.form,anchor='nw')
  self.form.bind('<Configure>',lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
  canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
  self.bottom=ttk.Frame(right);self.bottom.pack(fill='x')
  ttk.Button(self.bottom,text='Apply changes',command=self.apply).pack(side='left')
  ttk.Button(self.bottom,text='Edit members…',command=self.members).pack(side='left',padx=5)
  ttk.Label(right,text='Changes stay in memory until Save as. Original files never overwritten.',wraplength=480).pack(anchor='w',pady=8)
  self.protocol('WM_DELETE_WINDOW',self.close)
  self.bind('<Control-s>',lambda _:self.save())
 def error(self,e):messagebox.showerror('XCTB Workbench',str(e),parent=self)
 def open(self):
  path=filedialog.askopenfilename(filetypes=[('CPS2 codeplug','*.xctb'),('All files','*')])
  if not path:return
  if not self.confirm_leave():return
  try:
   self.ed=Editor(path);self.checked.clear();self.g=self.i=None;self.categories={v[0]:g for g,v in SCHEMA.items() if g in self.ed.doc.groups};self.categories['Two-tone contacts']=QC_CONTACTS;self.categories['All records']=ALL;self.category['values']=list(self.categories);self.category.set('Channels' if 'Channels' in self.categories else next(iter(self.categories)));self.filter.set('');self.rebuild_grid();self.change_category();self.status.set(f'{self.ed.doc.model} | band not set')
  except Exception as e:self.error(e)
 def band(self):
  if not self.ed:return
  s=simpledialog.askstring('Radio frequency range','Enter the actual model band in MHz, low,high (e.g. 136,174):',parent=self)
  if s is None:return
  try:
   from editor import dec
   b=tuple(map(dec,s.split(',')))
   if len(b)!=2 or not 0<b[0]<b[1]<=1300:raise ValueError('Invalid range')
   self.ed.band=b;self.status.set(f'{self.ed.doc.model} | {b[0]}–{b[1]} MHz')
  except Exception as e:self.error(e)
 def rebuild_grid(self):
  self.gridmodel=Grid(self.ed)
  self.checked.intersection_update(r.id for r in self.gridmodel.rows if r.group==CHANNELS)
  self.update_dirty_title()
 def scope(self):return self.categories.get(self.category.get(),ALL)
 def change_category(self,*_):
  self.g=self.i=None;self.field.set('All fields');self.sortkey='Original order';self.reverse=False
  self.sortvar.set('Original order');self.refresh()
 def schedule_filter(self,*_):
  if self._filter_job:self.after_cancel(self._filter_job)
  self._filter_job=self.after(140,self.filter_now)
 def filter_now(self):
  self._filter_job=None;self.refresh()
 def refresh(self,*_):
  if not self.gridmodel:return
  old=(self.g,self.i);scope=self.scope()
  available=self.gridmodel.columns(scope);self.fieldpick['values']=['All fields',*available];self.sortpick['values']=['Original order',*available]
  if self.field.get() not in self.fieldpick['values']:self.field.set('All fields')
  if self.sortkey not in self.sortpick['values']:self.sortkey='Original order';self.reverse=False
  self.sortvar.set(self.sortkey);self.sortbutton.config(text='↓ Desc' if self.reverse else '↑ Asc')
  field=None if self.field.get()=='All fields' else self.field.get()
  hits=self.gridmodel.search(scope,self.filter.get(),field)
  if self.sortkey!='Original order':hits=self.gridmodel.sort(hits,self.sortkey,self.reverse)
  elif self.reverse:hits=list(reversed(hits))
  cols=available if self.allcols.get() else self.gridmodel.default_columns(scope)
  if self.sortkey in available and self.sortkey not in cols:cols=cols+[self.sortkey]
  if self.filter.get().strip():cols=cols[:2]+['Matched fields']+cols[2:]
  self.g=self.i=None
  self.tree.delete(*self.tree.get_children());self.tree['columns']=tuple('c'+str(j) for j in range(len(cols)));self.cell_columns=cols
  for j,col in enumerate(cols):
   c='c'+str(j);arrow=(' ↓' if self.reverse else ' ↑') if col==self.sortkey else ''
   self.tree.heading(c,text=col+arrow,command=(lambda name=col:self.sort_by(name,None)) if col!='Matched fields' else '')
   self.tree.column(c,width=min(260,max(105,len(col)*8+18)),stretch=False)
  self.rowkeys={};self.keyrows={};self.visible=[];self.hits={}
  for j,(r,matches) in enumerate(hits):
   item='r'+str(j);self.rowkeys[item]=r.key;self.keyrows[r.key]=item;self.visible.append(r);self.hits[r.key]=matches
   vals=['; '.join(matches) if col=='Matched fields' else r.cells.get(col,'') for col in cols]
   self.tree.insert('','end',iid=item,text=self.mark(r),values=vals,tags=('even' if j%2==0 else 'odd',))
  if old in self.keyrows:
   self.g,self.i=old;self.tree.selection_set(self.keyrows[old])
  self.update_count();self.render()
 def sort_by(self,col,reverse=None):
  if reverse is None:reverse=not self.reverse if col==self.sortkey else False
  self.sortkey=col;self.reverse=reverse;self.refresh()
 def mark(self,row):
  return ('☑' if row.id in self.checked else '☐') if row.group==CHANNELS else ''
 def update_count(self):
  n=sum(r.group==CHANNELS and r.id in self.checked for r in self.visible)
  self.count.set(f'{len(self.visible)} rows | {len(self.checked)} checked ({len(self.checked)-n} hidden)')
  self.bulkbutton.config(state='normal' if self.checked else 'disabled')
  for button in ('movechecked','deletechecked'):
   if hasattr(self,button):getattr(self,button).config(state='normal' if self.checked else 'disabled')
 def toggle(self,item):
  key=self.rowkeys.get(item)
  if not key or key[0]!=CHANNELS:return
  if key[1] in self.checked:self.checked.remove(key[1])
  else:self.checked.add(key[1])
  self.tree.item(item,text=self.mark(self.gridmodel.bykey[key]));self.update_count()
 def click_check(self,event):
  if self.tree.identify_region(event.x,event.y)=='tree' and self.tree.identify_column(event.x)=='#0':
   self.toggle(self.tree.identify_row(event.y));return 'break'
 def keyboard_check(self,event):
  for item in self.tree.selection():self.toggle(item)
  return 'break'
 def check_visible(self):
  self.checked.update(r.id for r in self.visible if r.group==CHANNELS)
  self.redraw_checks()
 def clear_checks(self):
  self.checked.clear();self.redraw_checks()
 def redraw_checks(self):
  for r in self.visible:self.tree.item(self.keyrows[r.key],text=self.mark(r))
  self.update_count()
 def select(self,*_):
  sel=self.tree.selection();self.g,self.i=self.rowkeys.get(sel[0],(None,None)) if sel else (None,None);self.render()
 def double_row(self,event):
  column=self.tree.identify_column(event.x);item=self.tree.identify_row(event.y)
  if column=='#0' or not item:return
  # Retain original row-inspector/contact fallback for read-only cells.
  if hasattr(self,'cell_columns') and column.startswith('#') and column[1:].isdigit():
   j=int(column[1:])-1
   if 0<=j<len(self.cell_columns):
    g,i=self.rowkeys.get(item,(None,None))
    if g and i:
     self.tree.selection_set(item);self.select()
     field=editable_field(self.ed,g,i,self.cell_columns[j])
     if field:
      self.cell_editor(g,i,field,self.cell_columns[j],item,column);return 'break'
  self.select()
  if self.g=='PCRContacts':self.contact_dialog()
  else:self.full_row()
 def cell_editor(self,g,i,field,label,item,column):
  # Compact, cell-anchored editor. The explicit Apply/Enter is transactional;
  # cancelling or dismissing never changes data.
  r=self.ed.get(g,i)
  win=tk.Toplevel(self);win.title('Edit '+label);win.transient(self);win.resizable(False,False);win.grab_set()
  box=ttk.Frame(win,padding=10);box.pack(fill='both',expand=True)
  ttk.Label(box,text=self.ed.label(g,r)+' — '+label).pack(anchor='w',pady=(0,6))
  if field=='MOVE_ZONE':
   current=self.ed.owner(i);raw=uid(current) if current is not None else ''
   mapping={f'{self.ed.label("Zone",z)} [{uid(z)[:8]}]':uid(z) for z in self.ed.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL'}
   var=tk.StringVar(value=next((k for k,v in mapping.items() if v==raw),''))
   widget=ttk.Combobox(box,textvariable=var,values=list(mapping),state='readonly',width=40)
  else:
   raw=self.ed.fields(g,r)[field][1];widget,var,mapping=self.field_widget(box,field,raw,[i] if g==CHANNELS else [])
  widget.pack(fill='x',expand=True)
  def save(*_):
   try:
    v=mapping[var.get()] if mapping else var.get()
    if v!=raw:
     if field=='MOVE_ZONE':self.ed.perform('move_channels',ids=[i],zone=v)
     else:self.ed.perform('edit',g=g,i=i,changes={field:v})
     self.rebuild_grid();self.refresh()
    win.destroy()
   except Exception as e:messagebox.showerror('Cell edit failed',str(e),parent=win)
  buttons=ttk.Frame(box);buttons.pack(fill='x',pady=(8,0));ttk.Button(buttons,text='Apply',command=save).pack(side='left');ttk.Button(buttons,text='Cancel',command=win.destroy).pack(side='left',padx=5)
  win.bind('<Return>',save);win.bind('<Escape>',lambda _:win.destroy())
  win.update_idletasks();bounds=self.tree.bbox(item,column)
  if bounds:
   x,y,w,h=bounds
   px=min(self.tree.winfo_rootx()+x,max(0,win.winfo_screenwidth()-win.winfo_reqwidth()-20));py=min(self.tree.winfo_rooty()+y+h,max(0,win.winfo_screenheight()-win.winfo_reqheight()-60));win.geometry(f'+{px}+{py}')
  widget.focus_set()
  if isinstance(widget,ttk.Entry) and not isinstance(widget,ttk.Combobox):widget.selection_range(0,'end')
 def full_row(self):
  if not self.i:return
  row=self.gridmodel.bykey[(self.g,self.i)];matches=set(self.hits.get(row.key,()))
  win=tk.Toplevel(self);win.title('Complete record — '+row.cells['Name']);win.geometry('900x620');win.transient(self)
  frame=ttk.Frame(win,padding=10);frame.pack(fill='both',expand=True)
  t=ttk.Treeview(frame,columns=('field','value'),show='headings',selectmode='browse');t.heading('field',text='Field');t.heading('value',text='Value');t.column('field',width=360,stretch=False);t.column('value',width=480)
  sy=ttk.Scrollbar(frame,orient='vertical',command=t.yview);sx=ttk.Scrollbar(frame,orient='horizontal',command=t.xview);t.configure(yscrollcommand=sy.set,xscrollcommand=sx.set);frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1);t.grid(row=0,column=0,sticky='nsew');sy.grid(row=0,column=1,sticky='ns');sx.grid(row=1,column=0,sticky='ew')
  t.tag_configure('match',background='#fff2b3',foreground='#202020')
  for field,v in row.cells.items():t.insert('','end',values=(field,v),tags=('match',) if field in matches else ())
  def copy_row():
   self.clipboard_clear();self.clipboard_append('\n'.join(f'{k}\t{v}' for k,v in row.cells.items()))
  ttk.Button(win,text='Copy complete row',command=copy_row).pack(pady=(0,7))
 def sort_contacts(self):
  if not self.ed or 'PCRContacts' not in self.ed.doc.groups:return
  if not messagebox.askyesno('Sort contacts A–Z','Reorder the actual contact list alphabetically (all contacts, including filtered-out contacts)? Existing IDs and references stay unchanged. Save as will write the order into the XCTB.',parent=self):return
  try:
   n=self.ed.perform('sort_contacts')
   self.rebuild_grid();self.category.set('Contacts');self.filter.set('');self.change_category()
   messagebox.showinfo('Contacts sorted',f'{n} contacts sorted in the working codeplug. Use Save as to write the order into a new XCTB. Undo reverses the sort.',parent=self)
  except Exception as e:self.error(e)
 def contact_dialog(self):
  if not self.i or self.g!='PCRContacts':
   messagebox.showinfo('Edit contact','Select a contact row first.',parent=self);return
  i=self.i;g='PCRContacts';r=self.ed.get(g,i);fields=self.ed.fields(g,r)
  win=tk.Toplevel(self);win.title('Edit contact — '+self.ed.label(g,r));win.geometry('600x420');win.transient(self);win.grab_set()
  pane=ttk.Frame(win,padding=12);pane.pack(fill='both',expand=True);pane.columnconfigure(1,weight=1)
  inputs={}
  for j,(f,(label,raw)) in enumerate(fields.items()):
   ttk.Label(pane,text=label).grid(row=j,column=0,sticky='w',pady=5)
   widget,var,mapping=self.field_widget(pane,f,raw);widget.grid(row=j,column=1,sticky='ew',padx=8,pady=5);inputs[f]=(var,mapping,var.get())
  note='Group # and Call ID are the same number for a DMR group call. Your channel references are preserved.'
  if any(f.startswith('QCII:') for f in fields):note='Quick Call II tones: select frequency/code pairs observed in this codeplug. No digital group number applies to analog-only contacts.'
  elif not any(f.startswith('DIGITAL_ID') for f in fields):note='No supported digital or Quick Call II record on this contact. Name can be edited.'
  ttk.Label(pane,text=note,wraplength=535).grid(row=len(fields),column=0,columnspan=2,sticky='w',pady=12)
  def save():
   try:
    changes={f:(m[v.get()] if m else v.get()) for f,(v,m,initial) in inputs.items() if v.get()!=initial}
    if changes:self.ed.perform('edit',g=g,i=i,changes=changes);self.rebuild_grid();self.refresh()
    win.destroy()
   except Exception as e:messagebox.showerror('Contact edit failed',str(e),parent=win)
  buttons=ttk.Frame(win,padding=10);buttons.pack(fill='x')
  ttk.Button(buttons,text='Apply changes',command=save).pack(side='left');ttk.Button(buttons,text='Cancel',command=win.destroy).pack(side='left',padx=6)
 def csv_template(self):
  try:
   from csv_import import write_template_current
   p=write_template_current()
   messagebox.showinfo('CSV template created',f'Saved to:\n{p}\n\nKEEP row 1 (headers). Start records on row 2. Leave the first instruction column blank. Use Action=add for new records or update with a Record UUID. See README for supported columns.',parent=self)
  except Exception as e:self.error(e)
 def import_csv(self):
  if not self.ed:return
  p=filedialog.askopenfilename(filetypes=[('CSV table','*.csv'),('All files','*')])
  if not p:return
  try:
   from csv_import import preview_csv
   preview=preview_csv(self.ed,p,'PCRContacts' if self.scope()==QC_CONTACTS else self.scope())
  except Exception as e:self.error(e);return
  win=tk.Toplevel(self);win.title('CSV import preview');win.geometry('900x580');win.transient(self);win.grab_set()
  ttk.Label(win,text=f'{preview.rows} CSV rows | {len(preview.changes)} changes | {preview.ignored_raw} raw cells ignored',padding=10).pack(anchor='w')
  ttk.Label(win,text='Blank cells preserve settings. Raw columns are read-only. Added channels clone their explicitly selected template. No changes have been applied yet.',wraplength=860,padding=(10,0,10,8)).pack(anchor='w')
  frame=ttk.Frame(win,padding=10);frame.pack(fill='both',expand=True)
  t=tk.Text(frame,wrap='word');s=ttk.Scrollbar(frame,orient='vertical',command=t.yview);t.configure(yscrollcommand=s.set);s.pack(side='right',fill='y');t.pack(fill='both',expand=True)
  t.insert('1.0','\n'.join(preview.changes) or 'No changes detected.');t.configure(state='disabled')
  def commit():
   try:
    n=preview.commit(self.ed);self.rebuild_grid();self.refresh();win.destroy()
    messagebox.showinfo('CSV imported',f'{n} changes applied. Save as to write them to a new XCTB. One undo reverses the import.',parent=self)
   except Exception as e:messagebox.showerror('Import failed',str(e),parent=win)
  b=ttk.Frame(win,padding=8);b.pack(fill='x');ttk.Button(b,text='Apply import',command=commit,state='normal' if preview.changes else 'disabled').pack(side='left');ttk.Button(b,text='Cancel',command=win.destroy).pack(side='left',padx=6)
 def export_rows(self):
  if not self.visible:return
  p=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV table','*.csv')],confirmoverwrite=True,parent=self)
  if not p:return
  try:
   from grid import write_csv
   write_csv(p,self.visible,self.hits,overwrite=True)
   messagebox.showinfo('Exported',f'{len(self.visible)} complete rows exported.',parent=self)
  except Exception as e:self.error(e)
 def render(self):
  for w in self.form.winfo_children():w.destroy()
  self.inputs={};self.form_initial={}
  if not self.i:self.titlelabel.config(text='Record details');return
  r=self.ed.get(self.g,self.i);self.titlelabel.config(text=self.ed.label(self.g,r))
  for j,(field,(label,raw)) in enumerate(self.ed.fields(self.g,r).items()):
   ttk.Label(self.form,text=label).grid(row=j,column=0,sticky='w',padx=(0,8),pady=3)
   widget,var,mapping=self.field_widget(self.form,field,raw,[self.i] if self.g==CHANNELS else [])
   widget.grid(row=j,column=1,sticky='ew',pady=3);self.inputs[field]=(var,mapping);self.form_initial[field]=var.get()
  self.form.columnconfigure(1,weight=1)
  if self.g in MEMBERS or self.g=='Zone':
   if self.g=='Zone':line='\n'.join(self.ed.label(CHANNELS,self.ed.get(CHANNELS,i)) for i in self.ed.zone_channel_ids(self.i))
   else:
    coll,key,_,_=MEMBERS[self.g];names=dict(self.ed.member_choices('ScanItems' if self.g=='RoamList' else self.g));line='\n'.join((['Selected'] if self.ed.selected_slot(self.g,r) else [])+[names.get(value(m,key),value(m,key)) for m in records(child(r,coll))])
   ttk.Label(self.form,text='Members (ordered)',font=('TkDefaultFont',10,'bold')).grid(column=0,columnspan=2,sticky='w',pady=(12,3))
   t=tk.Text(self.form,height=8,wrap='word');t.insert('1.0',line or '(empty)');t.configure(state='disabled');t.grid(column=0,columnspan=2,sticky='nsew')
 def field_widget(self,parent,field,raw,ids=None,bulk=False):
  var=tk.StringVar(value=raw or '');mapping=None
  if field==BANDWIDTH_FIELD:
   mapping=self.ed.bandwidth_choices()
   var.set(bandwidth_label(raw) or '')
   widget=ttk.Combobox(parent,textvariable=var,values=list(mapping),state='readonly')
  elif bulk and field in BOOL_FIELDS|{'CP_RXONLY'}:widget=ttk.Combobox(parent,textvariable=var,values=('True','False'),state='readonly')
  elif bulk and field in ('CP_COLORCODE','CP_TOT'):
   widget=ttk.Spinbox(parent,textvariable=var,from_=0,to=15 if field=='CP_COLORCODE' else 600,increment=1)
  elif bulk and field in ('RX_TONE','TX_TONE'):
   choices={'CSQ'}
   for p in self.ed.rows(CHANNELS):
    fields=self.ed.fields(CHANNELS,p)
    for key in ('RX_TONE','TX_TONE'):
     if key in fields and fields[key][1]:choices.add(fields[key][1])
   var.set(raw or 'CSQ')
   widget=ttk.Combobox(parent,textvariable=var,values=sorted(choices),state='normal')
  elif field.split(':')[-1]=='QU_STRIPPLDPL' or field in BOOL_FIELDS:widget=ttk.Checkbutton(parent,variable=var,onvalue='True',offvalue='False')
  elif field.split(':')[-1] in ('QU_TONEATXFRE','QU_TONEBTXFRE') or field in ('QCIISYS_TONEARF','QCIISYS_TONEBRF','QCIISYS_TONECRF','QCIISYS_TONEDRF'):
   opts=list(dict.fromkeys([raw or '',*self.ed.qc_choices()]));widget=ttk.Combobox(parent,textvariable=var,values=opts,state='readonly')
  elif field.split(':')[-1]=='QU_CALLFORMAT':widget=ttk.Combobox(parent,textvariable=var,values=('TWO_TONE','LONG_TONE'),state='readonly')
  elif field in KEY_FIELDS or field in ('CP_TXINHXPLEN','CP_MYCALLADCRTR'):
   if field in KEY_FIELDS:
    mapping={'None':'NONE'}
    for ref,alias in self.ed.key_choices(field):mapping[f'{alias} [{ref[:8]}…{ref[-5:]}]']=ref
   elif field=='CP_TXINHXPLEN':mapping={v:k for k,v in self.ed.admit_choices(ids or []).items()}
   else:mapping={'Always':'ALWAYS','Follow Admit Criteria':'FOLLOW_ADMIT_CRITERIA'}
   if not bulk and raw and raw not in mapping.values():mapping['Current (unsupported or unresolved)']=raw
   var.set(next((k for k,v in mapping.items() if v==raw),''));widget=ttk.Combobox(parent,textvariable=var,values=list(mapping),state='readonly')
  elif field in ENUM:widget=ttk.Combobox(parent,textvariable=var,values=ENUM[field],state='readonly')
  elif field.split(':')[-1] in ('CP_UKPPERS','CP_TGLISTIT','CP_SCNROAMLISTIT','LCPSTLST_VCLSTIT','LCPSTLST_DTLSTIT','LCPSTLST_RXGRPLSTIT'):
   gs={'CP_UKPPERS':['PCRContacts'],'CP_TGLISTIT':['DigitalRXGroupList'],'CP_SCNROAMLISTIT':['ScanItems','RoamList'],'LCPSTLST_VCLSTIT':['CapacityPlusVoiceList'],'LCPSTLST_DTLSTIT':['CapacityPlusDataList'],'LCPSTLST_RXGRPLSTIT':['CapacityPlusRXGroupList']}[field.split(':')[-1]]
   mapping={'None':'NONE'}
   if bulk and field=='CP_SCNROAMLISTIT' and any(value(self.ed.get(CHANNELS,i),'CP_PERSTYPE')!='DGTLCONV6PT25' for i in ids or []):gs=['ScanItems']
   for g in gs:
    for i,n in (self.ed.choices(g) if g in self.ed.doc.groups else []):
     if bulk and field=='CP_UKPPERS' and len(records(child(self.ed.get(g,i),'DigitalCalls')))!=1:continue
     mapping[f'{n} [{i[:8]}…{i[-5:]}] — {SCHEMA[g][0]}']=i
   if not bulk and raw and raw not in mapping.values():mapping[f'Current ({raw})']=raw
   var.set(next((k for k,v in mapping.items() if v==raw),''));widget=ttk.Combobox(parent,textvariable=var,values=list(mapping),state='readonly')
  else:widget=ttk.Entry(parent,textvariable=var)
  return widget,var,mapping
 def bulk(self):
  if not self.checked:return
  if self.pending_form():
   if not messagebox.askyesno('Pending record changes','Apply the pending record edits before building bulk changes?',parent=self):return
   if not self.apply():return
  checked=[r.id for r in self.gridmodel.rows if r.group==CHANNELS and r.id in self.checked]
  if not checked:return
  visible={r.id for r in self.visible if r.group==CHANNELS}
  win=tk.Toplevel(self);win.title('Build bulk changes');win.geometry('1000x690');win.minsize(850,500);win.transient(self);win.grab_set()
  top=ttk.Frame(win,padding=12);top.pack(fill='x')
  ttk.Label(top,text='Build a change set',font=('TkDefaultFont',14,'bold')).pack(anchor='w')
  ttk.Label(top,text='Choose targets, add fields, then preview. Each field shows its exact compatible channel count.').pack(anchor='w',pady=(4,8))
  scopes={'All checked — compatible fields':checked}
  for mode,label in [('ANLGCONV','FM only'),('DGTLCONV6PT25','DMR only')]:
   subset=[i for i in checked if value(self.ed.get(CHANNELS,i),'CP_PERSTYPE')==mode]
   if subset:scopes[label]=subset
  scope=tk.StringVar(value='All checked — compatible fields')
  scopebox=ttk.Combobox(top,textvariable=scope,values=list(scopes),state='readonly');scopebox.pack(anchor='w',fill='x')
  status=tk.StringVar();ttk.Label(top,textvariable=status,wraplength=940).pack(anchor='w',pady=(5,8))
  options=ttk.Frame(top);options.pack(fill='x')
  pick=tk.StringVar();picker=ttk.Combobox(options,textvariable=pick,state='readonly');picker.pack(side='left',fill='x',expand=True)
  frame=ttk.Frame(win,padding=(12,0));frame.pack(fill='both',expand=True)
  cv=tk.Canvas(frame,highlightthickness=0);scroll=ttk.Scrollbar(frame,orient='vertical',command=cv.yview);cv.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');cv.pack(side='left',fill='both',expand=True)
  form=ttk.Frame(cv);window=cv.create_window((0,0),window=form,anchor='nw');form.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')));cv.bind('<Configure>',lambda e:cv.itemconfigure(window,width=e.width))
  form.columnconfigure(1,weight=1)
  fields={};common={};ids=[];pick_fields={}
  def refresh_picker():
   pick_fields.clear()
   for f,(label,_,targets) in common.items():
    if f not in fields:pick_fields[f'{label}  ({len(targets)}/{len(ids)} channels)']=f
   choices=list(pick_fields)
   picker['values']=choices;pick.set(choices[0] if choices else '')
   addbutton.configure(state='normal' if choices else 'disabled')
  def reset():
   nonlocal ids,common
   ids=scopes[scope.get()]
   common=self.ed.bulk_change_fields(ids)
   for w in form.winfo_children():w.destroy()
   fields.clear()
   for j,label in enumerate(('Field','New value','Targets / current','')):
    ttk.Label(form,text=label,font=('TkDefaultFont',10,'bold')).grid(row=0,column=j,sticky='w',padx=5,pady=8)
   status.set(f'{len(ids)} target channels / {len(checked)} checked; {len(set(ids)-visible)} hidden in grid. Fields apply only to the displayed compatible targets; use FM/DMR scope for mode-specific choices.')
   refresh_picker()
  def add():
   f=pick_fields.get(pick.get())
   if f is None or f in fields:return
   label,vals,targets=common[f];mixed=len(set(vals))!=1
   j=max((w.grid_info().get('row',0) for w in form.winfo_children()),default=0)+1
   title=ttk.Label(form,text=label);title.grid(row=j,column=0,sticky='w',padx=5,pady=5)
   widget,var,mapping=self.field_widget(form,f,vals[0] if not mixed else '',targets,bulk=True)
   if mixed:var.set('')
   widget.grid(row=j,column=1,sticky='ew',padx=5,pady=5)
   current=ttk.Label(form,text=f'{len(targets)}/{len(ids)} • '+('Mixed' if mixed else 'Same'));current.grid(row=j,column=2,sticky='w',padx=5)
   def remove():
    for w in (title,widget,current,removebutton):w.destroy()
    fields.pop(f);refresh_picker()
   removebutton=ttk.Button(form,text='Remove',command=remove);removebutton.grid(row=j,column=3,padx=5)
   fields[f]=(var,mapping);refresh_picker()
  addbutton=ttk.Button(options,text='Add field',command=add);addbutton.pack(side='left',padx=(8,0))
  def unavailable():
   labels={**FIELDS[CHANNELS],'CP_VOICEPRIVACYEN':'Privacy enabled','PRIVACY_KEY':'Privacy key (CPS alias)','RAS_ENABLED':'RAS enabled','RAS_KEY':'RAS key (CPS alias)'}
   missing=[label for f,label in labels.items() if f not in common]
   messagebox.showinfo('Unavailable fields',('No compatible channels or supported record layout for:\n\n'+'\n'.join(missing)) if missing else 'All supported channel fields are available for this target selection.',parent=win)
  ttk.Button(options,text='Unavailable fields…',command=unavailable).pack(side='left',padx=(8,0))
  def change_scope(_):
   if fields and not messagebox.askyesno('Change target','Discard the current change set and change target?',parent=win):
    scope.set(next(k for k,v in scopes.items() if v==ids));return
   reset()
  scopebox.bind('<<ComboboxSelected>>',change_scope)
  def preview():
   try:
    changes={}
    for f,(var,mapping) in fields.items():
     raw=var.get().strip()
     if not raw:raise ValueError('Choose an explicit value for '+common[f][0]+' (use CSQ for no tone).')
     if mapping is not None and raw not in mapping:raise ValueError('Select a valid value for '+common[f][0])
     changes[f]=mapping[raw] if mapping is not None else ('' if f in ('RX_TONE','TX_TONE') and raw.upper()=='CSQ' else raw)
    if not changes:raise ValueError('Add at least one field')
    targets={f:common[f][2] for f in changes}
    rows=self.ed.preview_bulk_change_set(ids,changes,targets)
    if not rows:messagebox.showinfo('No changes','All target values already match.',parent=win);return
    pw=tk.Toplevel(win);pw.title('Preview bulk changes');pw.geometry('900x480');pw.transient(win);pw.grab_set()
    ttk.Label(pw,text=f'{len(rows)} actual field changes across {len({r[0] for r in rows})} channels; {len(set(ids)-visible)} hidden targets.',padding=10).pack(anchor='w')
    partial=[f'{common[f][0]}: {len(t)}/{len(ids)}' for f,t in targets.items() if len(t)!=len(ids)]
    if partial:ttk.Label(pw,text='Partial-target fields (other checked channels untouched): '+', '.join(partial),wraplength=850,padding=(10,0,10,8)).pack(anchor='w')
    body=ttk.Frame(pw);body.pack(fill='both',expand=True,padx=10)
    table=ttk.Treeview(body,columns=('channel','field','before','after'),show='headings')
    for key,label,width in [('channel','Channel',180),('field','Field',240),('before','Before',190),('after','After',190)]:
     table.heading(key,text=label);table.column(key,width=width)
    sb=ttk.Scrollbar(body,orient='vertical',command=table.yview);table.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');table.pack(fill='both',expand=True)
    def display(f,v):
     if f==BANDWIDTH_FIELD:return bandwidth_label(v) or v
     if f in ('RX_TONE','TX_TONE'):return v or 'CSQ'
     if f in KEY_FIELDS:return 'None' if v=='NONE' else dict(self.ed.key_choices(f)).get(v,'Unresolved CPS key alias')
     if f in ('CP_UKPPERS','CP_TGLISTIT','CP_SCNROAMLISTIT'):
      return 'None' if v=='NONE' else self.gridmodel.labels.get(v,('','Unresolved reference'))[1]
     if f=='CP_TXINHXPLEN':
      from editor import ADMIT
      return next((m[v] for m in ADMIT.values() if v in m),v)
     return v
    for i,name,f,label,old,new in rows:table.insert('','end',values=(name,label,display(f,old),display(f,new)))
    def cancel_preview():
     pw.destroy();win.grab_set()
    def commit():
     try:
      self.ed.perform('bulk_change_set',ids=ids,changes=changes,targets=targets)
      self.rebuild_grid();self.refresh();pw.destroy();win.destroy()
     except Exception as e:messagebox.showerror('Bulk edit failed',str(e),parent=pw)
    pw.protocol('WM_DELETE_WINDOW',cancel_preview)
    buttons=ttk.Frame(pw,padding=10);buttons.pack(fill='x')
    ttk.Button(buttons,text='Apply changes',command=commit).pack(side='left')
    ttk.Button(buttons,text='Back',command=cancel_preview).pack(side='left',padx=8)
   except Exception as e:messagebox.showerror('Bulk edit failed',str(e),parent=win)
  b=ttk.Frame(win,padding=10);b.pack(fill='x')
  ttk.Button(b,text='Preview changes…',command=preview).pack(side='left')
  ttk.Button(b,text='Cancel',command=win.destroy).pack(side='left',padx=8)
  reset()
 def execute(self,action,**kw):
  try:
   res=self.ed.perform(action,**kw);self.rebuild_grid();self.refresh();return res
  except Exception as e:self.error(e)
 def pending_form(self):
  # Compare actual widget values to their initial displayed values. This avoids
  # treating an unchanged missing/empty or unresolved field as a draft.
  return bool(self.ed and self.i and any(v.get()!=self.form_initial.get(f) for f,(v,m) in self.inputs.items()))
 def apply(self):
  if not self.pending_form():return True
  try:
   changes={f:(m[v.get()] if m else v.get()) for f,(v,m) in self.inputs.items() if v.get()!=self.form_initial.get(f)}
   self.ed.perform('edit',g=self.g,i=self.i,changes=changes)
   self.rebuild_grid();self.refresh()
   return True
  except Exception as e:self.error(e);return False
 def update_dirty_title(self):
  self.title('XCTB Workbench 0.4.5 RC4'+(' *' if self.ed and self.ed.dirty else ''))
 def confirm_leave(self):
  if not self.ed or not (self.ed.dirty or self.pending_form()):return True
  answer=messagebox.askyesnocancel('Unsaved codeplug changes','Save your changes before continuing?\n\nYes: Save as a new XCTB\nNo: Discard changes\nCancel: Keep editing',parent=self)
  if answer is None:return False
  if answer is False:return True
  return self.save()
 def close(self):
  if self.confirm_leave():self.destroy()
 def choose(self,title,pairs):
  win=tk.Toplevel(self);win.title(title);win.geometry('620x420');win.transient(self);win.grab_set()
  lb=tk.Listbox(win,exportselection=False);lb.pack(fill='both',expand=True,padx=10,pady=10)
  for _,n in pairs:lb.insert('end',n)
  chosen=[]
  def ok():
   if lb.curselection():chosen.append(pairs[lb.curselection()[0]][0]);win.destroy()
  ttk.Button(win,text='Select',command=ok).pack(pady=6);lb.bind('<Double-1>',lambda e:ok());self.wait_window(win);return chosen[0] if chosen else None
 def add(self):
  if not self.i:return
  n=simpledialog.askstring('Duplicate record','Name for the new record:',parent=self)
  if n is None:return
  kw={}
  if self.g=='ConventionalPersonality':
   z=self.choose('Destination zone',self.ed.choices('Zone'))
   if not z:return
   if not messagebox.askyesno('Clone channel','Duplicate all template settings, including existing signaling and privacy configuration? Review before radio use.',parent=self):return
   kw['zone']=z
  if self.g=='PCRContacts':
   cid=simpledialog.askstring('DMR contact','New call ID:',parent=self)
   if cid is None:return
   kw['call_id']=cid
  g=self.g;new=self.execute('add',g=g,template=self.i,name=n,**kw)
  if new and (g,new) in self.keyrows:self.tree.selection_set(self.keyrows[(g,new)])
 def _checked_ids(self):
  return [r.id for r in self.gridmodel.rows if r.group==CHANNELS and r.id in self.checked] if self.gridmodel else []
 def _report_delete(self,result):
  if result:messagebox.showinfo('Deleted',f"{result['channels']} channel(s), {result['zones']} zone(s), {result['scan_members']} scan and {result['roam_members']} roam memberships removed. {result['priority_resets']} priority/TX references reset. Save as to commit to XCTB.",parent=self)
 def bulk_delete(self):
  ids=self._checked_ids()
  if not ids:return
  hidden=len(ids)-sum(r.group==CHANNELS and r.id in self.checked for r in self.visible)
  if messagebox.askyesno('Delete checked channels',f'Delete all {len(ids)} checked channels ({hidden} hidden), including their scan/roam memberships? Other unverified references block the entire deletion. One Undo restores everything.',parent=self):
   self._report_delete(self.execute('delete_channels',ids=ids))
 def bulk_move(self):
  ids=self._checked_ids()
  if not ids:return
  z=self.choose('Destination zone',[(uid(z),self.ed.label('Zone',z)) for z in self.ed.rows('Zone') if value(z,'ZP_ZONETYPE')=='NORMAL'])
  if not z:return
  hidden=len(ids)-sum(r.group==CHANNELS and r.id in self.checked for r in self.visible)
  if messagebox.askyesno('Move checked channels',f'Move {len(ids)} checked channels ({hidden} hidden) to the selected zone? Existing scan/roam memberships are preserved.',parent=self):
   result=self.execute('move_channels',ids=ids,zone=z)
   if result:messagebox.showinfo('Moved',f"{result['channels']} channels moved; {result['qualifiers']} zone qualifiers updated.",parent=self)
 def delete(self):
  if not self.i:return
  if self.g=='Zone':
   n=len(self.ed.zone_channel_ids(self.i))
   if messagebox.askyesno('Delete entire zone',f'Delete the zone, all {n} channels in it, and their scan/roam references? One Undo reverses the deletion.',parent=self):
    self._report_delete(self.execute('delete_zone',i=self.i))
  elif self.g==CHANNELS:
   if messagebox.askyesno('Delete channel','Delete this channel and its scan/roam references?',parent=self):self._report_delete(self.execute('delete_channels',ids=[self.i]))
  elif messagebox.askyesno('Delete record','Delete selected record? References will be checked.',parent=self):self.execute('delete',g=self.g,i=self.i)
 def reorder(self,d):
  if self.i:self.execute('reorder',g=self.g,i=self.i,direction=d)
 def move(self):
  if self.i and self.g=='ConventionalPersonality':
   z=self.choose('Destination zone',self.ed.choices('Zone'))
   if z:self.execute('move_channels',ids=[self.i],zone=z)
 def zone_members_dialog(self,zone):
  z=self.ed.get('Zone',zone)
  if value(z,'ZP_ZONETYPE')!='NORMAL':
   messagebox.showinfo('Zone members','This is a special zone. Its members cannot be edited in Workbench.',parent=self);return
  win=tk.Toplevel(self);win.title('Zone members — '+self.ed.label('Zone',z));win.geometry('820x600');win.transient(self);win.grab_set()
  ttk.Label(win,text='Copy, move, delete or reorder channels. Each successful operation is undoable in the main window.',wraplength=780,padding=10).pack(anchor='w')
  frame=ttk.Frame(win,padding=8);frame.pack(fill='both',expand=True)
  lb=tk.Listbox(frame,exportselection=False);scroll=ttk.Scrollbar(frame,orient='vertical',command=lb.yview);lb.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');lb.pack(fill='both',expand=True)
  ids=[]
  def draw(selected=None):
   ids[:]=self.ed.zone_channel_ids(zone);lb.delete(0,'end')
   for n,i in enumerate(ids,1):lb.insert('end',f'{n:3}. {self.ed.label(CHANNELS,self.ed.get(CHANNELS,i))}')
   if selected in ids:lb.selection_set(ids.index(selected));lb.see(ids.index(selected))
  def selected():return ids[lb.curselection()[0]] if lb.curselection() else None
  def op(action,**kw):
   try:
    result=self.ed.perform(action,**kw);self.rebuild_grid();self.refresh();draw(result if isinstance(result,str) else None);return result
   except Exception as e:messagebox.showerror('Zone member edit failed',str(e),parent=win)
  def pick(title,pairs):
   try:return self.choose(title,pairs)
   finally:win.grab_set()
  def copy_in():
   src=pick('Channel to copy',self.ed.choices(CHANNELS))
   if not src:return
   default=self.ed.label(CHANNELS,self.ed.get(CHANNELS,src));name=simpledialog.askstring('New channel name','Copy all channel settings, including existing key assignments. Enter the name for the new channel:',initialvalue=default,parent=win)
   if name is not None:op('add',g=CHANNELS,template=src,name=name,zone=zone)
  def move_in():
   src=pick('Move channel into this zone',[(i,n) for i,n in self.ed.choices(CHANNELS) if i not in ids])
   if src:op('move_channels',ids=[src],zone=zone)
  def move_out():
   i=selected()
   if not i:return
   dest=pick('Destination zone',[(uid(z),self.ed.label('Zone',z)) for z in self.ed.rows('Zone') if uid(z)!=zone and value(z,'ZP_ZONETYPE')=='NORMAL'])
   if dest:op('move_channels',ids=[i],zone=dest)
  def delete():
   i=selected()
   if i and messagebox.askyesno('Delete channel','Delete this channel from the codeplug? This is not just a removal from this zone. References will be checked.',parent=win):op('delete_channels',ids=[i])
  def shift(d):
   i=selected()
   if i is None:return
   j=ids.index(i);k=j+d
   if 0<=k<len(ids):
    order=list(ids);order[j],order[k]=order[k],order[j];op('zone_order',i=zone,ids=order);draw(i)
  buttons=ttk.Frame(win,padding=8);buttons.pack(fill='x')
  for label,fn in [('Copy channel…',copy_in),('Move in…',move_in),('Move out…',move_out),('Delete channel…',delete),('Up',lambda:shift(-1)),('Down',lambda:shift(1)),('Done',win.destroy)]:
   ttk.Button(buttons,text=label,command=fn).pack(side='left',padx=3)
  draw()
 def members(self):
  if not self.i:return
  if self.g=='Zone':self.zone_members_dialog(self.i);return
  if self.g not in MEMBERS:
   messagebox.showinfo('Edit members','This category has no supported membership editor.',parent=self);return
  g,i=self.g,self.i;coll,key,_,cap=MEMBERS[g];r=self.ed.get(g,i)
  available=dict(self.ed.member_choices(g));ids=[value(m,key) for m in records(child(r,coll))]
  all_names=dict(self.ed.member_choices('ScanItems')) if g in ('ScanItems','RoamList') else available
  fixed=int(self.ed.selected_slot(g,r));limit=self.ed.member_limit(g,r)
  win=tk.Toplevel(self);win.title('Edit ordered membership');win.geometry('1100x620');win.minsize(760,420);win.transient(self);win.grab_set()
  header=ttk.Frame(win,padding=10);header.pack(fill='x')
  count=tk.StringVar();ttk.Label(header,textvariable=count).pack(side='left')
  if g=='RoamList':ttk.Label(header,text='Available: digital channels with IP Site Connect enabled').pack(side='right')
  panes=ttk.Panedwindow(win,orient='horizontal');panes.pack(fill='both',expand=True,padx=10,pady=(0,8))
  left=ttk.Frame(panes,padding=5);right=ttk.Frame(panes,padding=5);panes.add(left,weight=1);panes.add(right,weight=1)
  ttk.Label(left,text='Current members (ordered)').pack(anchor='w')
  def listbox(parent):
   f=ttk.Frame(parent);f.pack(fill='both',expand=True)
   lb=tk.Listbox(f,exportselection=False,selectmode='extended');sc=ttk.Scrollbar(f,orient='vertical',command=lb.yview);lb.configure(yscrollcommand=sc.set)
   sc.pack(side='right',fill='y');lb.pack(side='left',fill='both',expand=True);return lb
  lb=listbox(left)
  ttk.Label(right,text='Available entries — search by zone or channel').pack(anchor='w')
  search=tk.StringVar();ttk.Entry(right,textvariable=search).pack(fill='x',pady=(3,5))
  candidates=listbox(right);visible=[]
  def draw_available(*_):
   q=search.get().strip().casefold();visible[:]=[(u,n) for u,n in available.items() if u not in ids and q in n.casefold()]
   candidates.delete(0,'end')
   for u,n in visible:candidates.insert('end',n)
  def draw():
   lb.delete(0,'end')
   if fixed:lb.insert('end','Selected (fixed slot)')
   for x in ids:
    n=all_names.get(x,x)
    if g=='RoamList' and x not in available:n+=' [IP Site Connect off]'
    lb.insert('end',n)
   count.set(f'{len(ids)+fixed} / {cap} slots used ({max(0,limit-len(ids))} available)')
   draw_available()
  def add():
   picks=[visible[j][0] for j in candidates.curselection()]
   if len(ids)+len(picks)>limit:
    messagebox.showerror('List full',f'Only {max(0,limit-len(ids))} slots remain. Select fewer channels.',parent=win);return
   ids.extend(picks);draw()
  def remove():
   for j in reversed(lb.curselection()):
    if j>=fixed:ids.pop(j-fixed)
   draw()
  def shift(d):
   sel=lb.curselection()
   if len(sel)!=1:return
   j=sel[0]-fixed;k=j+d
   if 0<=j<len(ids) and 0<=k<len(ids):ids[j],ids[k]=ids[k],ids[j];draw();lb.selection_set(k+fixed)
  def save():
   try:self.ed.perform('members',g=g,i=i,ids=ids);win.destroy();self.rebuild_grid();self.refresh()
   except Exception as e:messagebox.showerror('Membership edit failed',str(e),parent=win)
  b=ttk.Frame(left);b.pack(fill='x',pady=5)
  for label,fn in [('Remove selected',remove),('Up',lambda:shift(-1)),('Down',lambda:shift(1))]:ttk.Button(b,text=label,command=fn).pack(side='left',padx=3)
  b=ttk.Frame(right);b.pack(fill='x',pady=5)
  ttk.Button(b,text='Select all matching',command=lambda:candidates.selection_set(0,'end')).pack(side='left',padx=3)
  ttk.Button(b,text='Add selected',command=add).pack(side='left',padx=3)
  ttk.Button(win,text='Apply',command=save).pack(side='left',padx=12,pady=(0,10))
  ttk.Button(win,text='Cancel',command=win.destroy).pack(side='left',pady=(0,10))
  search.trace_add('write',draw_available);draw()
 def undo(self):
  if self.ed:self.ed.undo();self.rebuild_grid();self.refresh()
 def save(self):
  if not self.ed:return False
  p=filedialog.asksaveasfilename(defaultextension='.xctb',filetypes=[('CPS2 codeplug','*.xctb')],parent=self)
  if not p:return False
  if not self.apply():return False
  try:self.ed.save(p)
  except Exception as e:self.error(e);return False
  self.update_dirty_title()
  messagebox.showinfo('Saved','Output reopened and verified. Test in original CPS before programming.',parent=self)
  return True
if __name__=='__main__':App().mainloop()
