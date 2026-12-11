"""Classic Tk table with wrapping cells and independently sized rows."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk


class WrappedTable(ttk.Frame):
    def __init__(self,master,columns,**kwargs):
        super().__init__(master)
        self.columns = tuple(columns)
        self.headings = dict.fromkeys(columns,'')
        self.widths = dict.fromkeys(columns,1)
        self.rows = {}
        self.tags = {}
        self.selected = None
        self.serial = 0
        self.pending = None
        self.font = tkfont.Font(self,family='Tahoma',size=10)
        self.bold = tkfont.Font(self,family='Tahoma',size=10,weight='bold')
        self.header = tk.Canvas(self,height=32,bg='#eeeeee',highlightthickness=0)
        self.header.pack(fill='x')
        self.canvas = tk.Canvas(self,bg='white',highlightthickness=0,takefocus=True)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda event:self.schedule_layout())
        self.canvas.bind('<Button-1>',self.click)
        self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-int(e.delta/120),'units'))
        self.canvas.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-1,'units'))
        self.canvas.bind('<Button-5>',lambda e:self.canvas.yview_scroll(1,'units'))
        self.canvas.bind('<Up>',lambda e:self.move(-1))
        self.canvas.bind('<Down>',lambda e:self.move(1))
        self.canvas.bind('<Home>',lambda e:self.move(-len(self.rows)))
        self.canvas.bind('<End>',lambda e:self.move(len(self.rows)))
        self.canvas.bind('<Prior>',lambda e:self.canvas.yview_scroll(-1,'pages'))
        self.canvas.bind('<Next>',lambda e:self.canvas.yview_scroll(1,'pages'))
        self.bind('<Destroy>',self.destroyed,add='+')
        self.bounds = {}

    def configure(self,**kwargs):
        for name in ('yscrollcommand','xscrollcommand'):
            if name in kwargs:
                self.canvas.configure(**{name:kwargs.pop(name)})
        if kwargs:
            super().configure(**kwargs)

    def heading(self,column,text):
        self.headings[column] = text
        self.schedule_layout()

    def column(self,column,width=None,**kwargs):
        if width is not None:
            self.widths[column] = width
            self.schedule_layout()

    def tag_configure(self,name,**kwargs):
        self.tags[name] = kwargs

    def insert(self,parent,index,values,tags=()):
        self.serial += 1
        iid = str(self.serial)
        self.rows[iid] = {'values':tuple(values),'tags':tags}
        self.schedule_layout()
        return iid

    def get_children(self):
        return tuple(self.rows)

    def item(self,iid,option=None):
        return self.rows[iid].get(option) if option else self.rows[iid]

    def delete(self,*items):
        for iid in items:
            self.rows.pop(iid,None)
        if self.selected not in self.rows:
            self.selected = None
        self.canvas.yview_moveto(0)
        self.schedule_layout()

    def selection(self):
        return (self.selected,) if self.selected else ()

    def selection_set(self,iid):
        self.selected = iid if iid in self.rows else None
        self.schedule_layout()
        self.event_generate('<<TreeviewSelect>>')

    def yview(self,*args):
        return self.canvas.yview(*args)

    def xview(self,*args):
        return self.canvas.xview(*args)

    def schedule_layout(self):
        if self.pending is None:
            self.pending = self.after_idle(self.layout)

    def layout(self):
        self.pending = None
        width = max(60,self.canvas.winfo_width())
        weights = list(self.widths.values())
        total = sum(weights)
        edges = [0]
        for weight in weights[:-1]:
            edges.append(edges[-1]+width*weight/total)
        edges.append(width)
        self.header.delete('all')
        height = 30
        for i,column in enumerate(self.columns):
            text = self.header.create_text(edges[i]+8,6,anchor='nw',width=max(1,edges[i+1]-edges[i]-16),text=self.headings[column],font=self.bold)
            box = self.header.bbox(text)
            height = max(height,box[3]+6)
        self.header.configure(height=height)
        self.header.create_line(0,height-1,width,height-1,fill='#aaaaaa')
        self.canvas.delete('all')
        self.bounds = {}
        y = 0
        for iid,row in self.rows.items():
            style = {}
            for tag in row['tags']:
                style.update(self.tags.get(tag,{}))
            selected = iid == self.selected
            bg = '#dce9f3' if selected else style.get('background','white')
            fg = style.get('foreground','#111111')
            font = self.bold if 'section' in row['tags'] else self.font
            rectangle = self.canvas.create_rectangle(0,y,width,y+28,fill=bg,outline='')
            bottom = y+28
            for i,value in enumerate(row['values']):
                item = self.canvas.create_text(edges[i]+8,y+6,anchor='nw',width=max(1,edges[i+1]-edges[i]-16),text=str(value),font=font,fill=fg)
                box = self.canvas.bbox(item)
                bottom = max(bottom,box[3]+7)
            self.canvas.coords(rectangle,0,y,width,bottom)
            self.canvas.create_line(0,bottom,width,bottom,fill='#eeeeee')
            self.bounds[iid] = (y,bottom)
            y = bottom
        self.canvas.configure(scrollregion=(0,0,width,y),yscrollincrement=max(1,self.font.metrics('linespace')))

    def click(self,event):
        self.canvas.focus_set()
        y = self.canvas.canvasy(event.y)
        for iid,(top,bottom) in self.bounds.items():
            if top <= y < bottom:
                self.selection_set(iid)
                break

    def move(self,delta):
        keys = list(self.rows)
        if not keys:
            return 'break'
        old = keys.index(self.selected) if self.selected in keys else 0
        iid = keys[max(0,min(len(keys)-1,old+delta))]
        self.selection_set(iid)
        self.update_idletasks()
        top,bottom = self.bounds[iid]
        visible_top = self.canvas.canvasy(0)
        visible_bottom = visible_top+self.canvas.winfo_height()
        total = max(bottom,max((b for a,b in self.bounds.values()),default=1))
        if top < visible_top:
            self.canvas.yview_moveto(top/total)
        elif bottom > visible_bottom:
            self.canvas.yview_moveto(max(0,bottom-self.canvas.winfo_height())/total)
        return 'break'

    def destroyed(self,event):
        if event.widget is self and self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
