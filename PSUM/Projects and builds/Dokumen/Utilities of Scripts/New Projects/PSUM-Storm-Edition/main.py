import argparse
import sys
import tkinter as tk

from gui.panel import Panel


def main():
    parser = argparse.ArgumentParser(description='PSUM Storm Edition battery instruments')
    parser.add_argument('--demo', action='store_true', help='Open with simulated battery readings')
    args = parser.parse_args()
    if sys.platform == 'win32':
        from ctypes import windll

        # Tk uses the system DPI at startup. Set awareness before creating its window.
        windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    Panel(root, demo=args.demo)
    root.mainloop()


if __name__ == '__main__':
    main()
