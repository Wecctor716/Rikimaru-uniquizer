import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.main_window import VideoUniqueApp

if __name__ == "__main__":
    app = VideoUniqueApp()
    app.mainloop()