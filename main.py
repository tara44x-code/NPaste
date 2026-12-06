"""NeonPaste – entry point.

Run from source:   python main.py
"""
import sys


def main() -> None:
    if sys.platform != "win32":
        print("NeonPaste is designed for Windows.")

    from neonpaste.system import acquire_single_instance
    if not acquire_single_instance():
        from tkinter import Tk, messagebox
        root = Tk()
        root.withdraw()
        messagebox.showinfo("NeonPaste", "البرنامج شغال من قبل – شوف الأيقونة جنب الساعة.")
        return

    from neonpaste.storage import Store
    from neonpaste.ui import App

    app = App(Store())
    app.mainloop()


if __name__ == "__main__":
    main()
