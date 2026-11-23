"""
main.py - entry point: Connect 4, human vs. computer (minimax + alpha-beta, depth K).
Run:  python main.py
"""
from model.board import Board
from view.console_view import ConsoleView
from controller.game_controller import GameController

ROWS, COLS = 6, 7          # required minimum: width >= 7, length >= 6


def ask_int(prompt, low, high, default=None):
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        print("Please enter a number between %d and %d." % (low, high))


def main():
    print("=== Connect 4 : Human vs Computer (Minimax + Alpha-Beta) ===")
    k = ask_int("Search depth K (1-8, e.g. 4): ", 1, 8)
    human_first = ask_int("Who starts? 1 = Human, 2 = Computer: ", 1, 2) == 1
    leaf = input("Print every leaf board in the tree? (y/N): ").strip().lower() == "y"
    depth = input("Max tree depth to print (Enter = whole tree): ").strip()
    print_depth = int(depth) if depth.isdigit() else None

    controller = GameController(Board(ROWS, COLS), ConsoleView(), k,
                                human_first=human_first, print_depth=print_depth,
                                show_leaf_boards=leaf)
    controller.run()


if __name__ == "__main__":
    main()