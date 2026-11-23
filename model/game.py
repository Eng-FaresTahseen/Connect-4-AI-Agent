"""
game.py
-------
Game state on top of Board: whose turn it is, scores and the end condition.

Rules of this project: the game does NOT stop at the first connect-four.
Players alternate until the board is full; the winner is whoever has more
connected-fours (see Board.count_fours).
"""
from model.board import Board

EMPTY, HUMAN, COMPUTER = 0, 1, 2


class Game:
    def __init__(self, rows=6, cols=7, human_first=True, human=HUMAN, computer=COMPUTER):
        self.human, self.computer = human, computer
        self.human_first = human_first
        self.board = Board(rows, cols)
        self.current = human if human_first else computer

    # ------------------------------------------------------------------
    def reset(self, human_first=None):
        if human_first is not None:
            self.human_first = human_first
        self.board.reset()
        self.current = self.human if self.human_first else self.computer

    def is_over(self):
        return self.board.is_full()

    def valid_moves(self):
        return self.board.valid_moves()

    def play(self, col):
        """Current player drops a disc in `col`.  Returns (row, piece) so the view
        can animate it.  Raises ValueError for an illegal move or a finished game."""
        if self.is_over():
            raise ValueError("game is over")
        piece = self.current
        row = self.board.drop_piece(col, piece)
        self.current = self.computer if piece == self.human else self.human
        return row, piece

    def is_human_turn(self):
        return self.current == self.human

    # ------------------------------------------------------------------
    def scores(self):
        """(human_fours, computer_fours)"""
        return self.board.count_fours(self.human), self.board.count_fours(self.computer)

    def winner(self):
        """human / computer piece id, or None for a draw (or a game still running)."""
        if not self.is_over():
            return None
        h, c = self.scores()
        return self.human if h > c else self.computer if c > h else None
