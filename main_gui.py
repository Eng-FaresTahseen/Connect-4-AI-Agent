"""
main_gui.py - entry point of the GUI version.
Same GameController as the console version, only the view is different.
Run:  python main_gui.py
"""
import tkinter as tk

from model.board import Board
from view.game_view import ConnectFourView, NewGameRequested, WindowClosed
from controller.game_controller import GameController

ROWS, COLS = 6, 7          # required minimum: width >= 7, length >= 6


def main():
    view = ConnectFourView(ROWS, COLS)
    try:
        while True:
            s = view.ask_settings()                       # home page (blocks until Start)
            controller = GameController(Board(ROWS, COLS), view, s["k"],
                                        human_first=(s["first"] == "human"),
                                        show_leaf_boards=False, save_trees_dir=None)
            try:
                controller.run()
            except NewGameRequested:
                continue                                  # New Game pressed mid-game
            view.wait_for_new_game()                      # game over: wait for New Game
    except (WindowClosed, tk.TclError):
        pass


if __name__ == "__main__":
    main()
