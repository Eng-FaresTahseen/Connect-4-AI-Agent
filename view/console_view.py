"""
console_view.py - text-mode view used by game_controller.py / main.py.

Interface expected by GameController (same as view/game_view.py):
    show_board(board)               draw the board
    get_human_move(board) -> int    0-based column chosen by the human
    show_message(text)              print any message
    show_result(human_score, ai_score)
"""
SYMBOLS = {0: ".", 1: "H", 2: "C"}


class ConsoleView:
    prints_tree_text = True         # the controller prints the tree as text through show_message

    def show_board(self, board):
        print()
        print(" ".join(str(c + 1) for c in range(board.cols)))
        for row in board.grid:
            print(" ".join(SYMBOLS.get(v, "?") for v in row))
        print()

    def get_human_move(self, board):
        """Ask until the user types a valid, non-full column (1-based); returns it 0-based."""
        while True:
            raw = input("Your move (column 1-%d): " % board.cols).strip()
            if raw.isdigit() and board.is_valid_move(int(raw) - 1):
                return int(raw) - 1
            print("Invalid / full column, try again.")

    def show_message(self, text):
        print(text)

    def show_scores(self, human, computer):
        print("Score  Human: %d   Computer: %d" % (human, computer))

    def show_search_tree(self, root, board, ai_piece, human_piece, best_col, stats):
        pass                        # already printed as text by the controller

    def show_result(self, human, computer):
        print("=" * 40)
        if human > computer:
            print("You win!  %d - %d" % (human, computer))
        elif computer > human:
            print("Computer wins.  %d - %d" % (computer, human))
        else:
            print("Draw.  %d - %d" % (human, computer))
        print("=" * 40)
