import tkinter as tk
import unittest

from psum.gui.schematic_reference import PARTS, SCHEMATIC, open_schematic_reference


class SchematicReferenceTests(unittest.TestCase):
    def test_essential_parts_are_distinct(self) -> None:
        self.assertTrue(SCHEMATIC.is_file())
        entries = {number: title for number, title, _ in PARTS}
        self.assertEqual(entries["21"], "BUILT-IN BATTERY")
        self.assertEqual(entries["27"], "COIN-CELL BATTERY")
        self.assertEqual(entries["b"], "AC POWER ADAPTER")

    def test_reference_window_loads_user_schematic(self) -> None:
        root = tk.Tk()
        try:
            window = open_schematic_reference(root)
            root.update()
            self.assertTrue(window.winfo_exists())
            self.assertGreater(window.winfo_width(), 750)
            self.assertEqual(window.image_canvas.cget("scrollregion"), "0 0 407 772")
            window.geometry("760x580")
            root.update()
            window.image_canvas.yview_moveto(1)
            window.legend_canvas.yview_moveto(1)
            root.update()
            self.assertAlmostEqual(window.image_canvas.yview()[1], 1.0)
            self.assertAlmostEqual(window.legend_canvas.yview()[1], 1.0)
            window.destroy()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
