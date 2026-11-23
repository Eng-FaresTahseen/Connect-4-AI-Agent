"""
board.py
--------
The MODEL of the Connect-4 project: pure game state, no GUI, no AI.

Conventions (shared with ai/heuristic.py and view/game_view.py):
    grid[r][c]   0 = empty, otherwise a piece id (1 = human, 2 = computer)
    row 0 is the TOP row, row rows-1 is the BOTTOM row (discs fall downwards)
    columns are 0-based everywhere inside the code (the UI shows 1-based)
"""

EMPTY = 0

# (d_row, d_col): horizontal, vertical, diagonal "\", diagonal "/"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


class Board:
    def __init__(self, rows=6, cols=7):
        if rows < 4 or cols < 4:
            raise ValueError("board must be at least 4x4 to hold a connect-four")
        self.rows = rows
        self.cols = cols
        self.grid = [[EMPTY] * cols for _ in range(rows)]

    # ------------------------------------------------------------------
    def copy(self):
        """Independent copy (fast: used for every node of the search tree)."""
        b = Board.__new__(Board)
        b.rows, b.cols = self.rows, self.cols
        b.grid = [row[:] for row in self.grid]
        return b

    def reset(self):
        self.grid = [[EMPTY] * self.cols for _ in range(self.rows)]

    # ------------------------------------------------------------------
    def is_valid_move(self, col):
        return 0 <= col < self.cols and self.grid[0][col] == EMPTY

    def valid_moves(self):
        """0-based columns that still have room, left to right."""
        return [c for c in range(self.cols) if self.grid[0][c] == EMPTY]

    def next_open_row(self, col):
        """Row where a disc dropped in `col` would land (None if the column is full)."""
        if not 0 <= col < self.cols:
            return None
        for r in range(self.rows - 1, -1, -1):
            if self.grid[r][col] == EMPTY:
                return r
        return None

    def drop_piece(self, col, piece):
        """Drop `piece` in `col`; returns the row it landed in."""
        if piece == EMPTY:
            raise ValueError("cannot drop an empty piece")
        row = self.next_open_row(col)
        if row is None:
            raise ValueError("column %r is full or out of range" % (col,))
        self.grid[row][col] = piece
        return row

    def is_full(self):
        """True when no empty cell remains (the only end condition of the game)."""
        return all(v != EMPTY for v in self.grid[0])

    # ------------------------------------------------------------------
    def count_fours(self, piece):
        """Number of connected-fours of `piece`: every window of 4 equal cells
        (horizontal / vertical / both diagonals) counts, so 5-in-a-row = 2 fours."""
        g, R, C = self.grid, self.rows, self.cols
        total = 0
        for r in range(R):
            for c in range(C):
                if g[r][c] != piece:
                    continue
                for dr, dc in DIRECTIONS:
                    er, ec = r + 3 * dr, c + 3 * dc
                    if 0 <= er < R and 0 <= ec < C and \
                            all(g[r + i * dr][c + i * dc] == piece for i in range(1, 4)):
                        total += 1
        return total

    def __str__(self):
        sym = {EMPTY: "."}
        lines = [" ".join(str(c + 1) for c in range(self.cols))]
        for row in self.grid:
            lines.append(" ".join(sym.get(v, str(v)) for v in row))
        return "\n".join(lines)
