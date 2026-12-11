"""Exercise real Tk wrapping geometry, resizing, scrolling and row selection."""
import sys
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from gui.app import App
from src.storage import Store


def run():
    with tempfile.TemporaryDirectory(dir=ROOT/'data') as directory:
        app = App(Store(directory),demo=True)
        try:
            app.show_page('about')
            app.row('Long unbroken identifier','x'*200,'A long source description that must wrap without losing any text.')
            longest = app.table.get_children()[-1]
            heights = []
            for width in (1477,1180,900):
                app.geometry(f'{width}x780')
                app.update()
                app.update_idletasks()
                table = app.table
                for canvas in (table.header,table.canvas):
                    for item in canvas.find_all():
                        if canvas.type(item) == 'text':
                            left,top,right,bottom = canvas.bbox(item)
                            assert left >= 0,(width,'left overflow')
                            assert right <= canvas.winfo_width(),(width,'right overflow',canvas.itemcget(item,'text'))
                heights.append(table.bounds[longest][1]-table.bounds[longest][0])
            assert heights[-1] > heights[0],heights
            table.selection_set(longest)
            app.update()
            assert 'x'*200 in app.detail.get('1.0','end')
            table.canvas.yview_moveto(1)
            app.update()
            assert table.canvas.yview()[1] == 1.0
            print('WRAPPING_GUI_OK: 1477/1180/900px, headers, long values, identifiers, selection and scrolling')
        finally:
            app.close()


if __name__ == '__main__':
    run()
