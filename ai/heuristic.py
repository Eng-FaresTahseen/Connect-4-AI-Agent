"""
heuristic.py
------------
Static evaluation of a Connect-4 board, used when the minimax tree is cut off
after K levels.

Game rule used by this project (from the assignment): the game does NOT stop at
the first connect-four.  Play continues until the board is full and the winner
is the player with MORE connected-fours.  A "connected-four" is counted as every
window of 4 consecutive cells (horizontal, vertical, both diagonals) that holds
the same colour, so 5-in-a-row = 2 fours, 6-in-a-row = 3 fours.

Board interface expected (see README at the bottom of this file):
    board.rows, board.cols, board.grid[r][c]   (row 0 = TOP row, last row = bottom)

Returned value: positive  -> good for the computer
                negative  -> good for the human
"""

# ---------------------------------------------------------------- weights
W_FOUR = 1000            # an already completed four (the real score)
W_THREE = 10             # 3 own discs + 1 empty cell in a window (needs 1 more)
W_THREE_PLAYABLE = 15    # ...and that empty cell can be filled right now (immediate threat)
W_TWO = 3                # 2 own discs + 2 empty cells in a window
W_CENTER = 3             # each disc in the centre column(s) (part of most windows)
W_TERMINAL = 100000      # full board: only the final score matters

# (d_row, d_col) for horizontal, vertical, diagonal "\" and diagonal "/"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def _windows(rows, cols):
    """Yield every window of 4 cells as a list of (r, c)."""
    for r in range(rows):
        for c in range(cols):
            for dr, dc in DIRECTIONS:
                er, ec = r + 3 * dr, c + 3 * dc
                if 0 <= er < rows and 0 <= ec < cols:
                    yield [(r + i * dr, c + i * dc) for i in range(4)]


# Windows depend only on the board size, so cache them (big speed-up).
_cache = {}
def _get_windows(rows, cols):
    key = (rows, cols)
    if key not in _cache:
        _cache[key] = list(_windows(rows, cols))
    return _cache[key]


def count_fours(board, piece):
    """Number of connected-fours (4-windows) of `piece` on the board."""
    g = board.grid
    total = 0
    for w in _get_windows(board.rows, board.cols):
        if all(g[r][c] == piece for r, c in w):
            total += 1
    return total


def evaluate_detailed(board, ai_piece, human_piece, empty=0):
    """Return a dict with every heuristic component (used for printing/report)."""
    g, R, C = board.grid, board.rows, board.cols
    ai_fours = hu_fours = 0
    ai_threes = hu_threes = 0
    ai_threats = hu_threats = 0     # 3-windows whose empty cell is playable now
    ai_twos = hu_twos = 0

    for w in _get_windows(R, C):
        a = h = e = 0
        empty_cell = None
        for r, c in w:
            v = g[r][c]
            if v == ai_piece:
                a += 1
            elif v == human_piece:
                h += 1
            else:
                e += 1
                empty_cell = (r, c)
        if a and h:
            continue                      # dead window: nobody can complete it
        if a == 4:
            ai_fours += 1
        elif h == 4:
            hu_fours += 1
        elif e == 1:                      # three + one empty
            playable = empty_cell[0] == R - 1 or g[empty_cell[0] + 1][empty_cell[1]] != empty
            if a == 3:
                ai_threes += 1
                ai_threats += playable
            elif h == 3:
                hu_threes += 1
                hu_threats += playable
        elif e == 2:
            if a == 2:
                ai_twos += 1
            elif h == 2:
                hu_twos += 1

    # centre-column control
    centre = C // 2
    ai_centre = sum(1 for r in range(R) if g[r][centre] == ai_piece)
    hu_centre = sum(1 for r in range(R) if g[r][centre] == human_piece)

    value = (W_FOUR * (ai_fours - hu_fours)
             + W_THREE * (ai_threes - hu_threes)
             + W_THREE_PLAYABLE * (ai_threats - hu_threats)
             + W_TWO * (ai_twos - hu_twos)
             + W_CENTER * (ai_centre - hu_centre))
    return {"value": value,
            "fours": (ai_fours, hu_fours), "threes": (ai_threes, hu_threes),
            "playable_threes": (ai_threats, hu_threats), "twos": (ai_twos, hu_twos),
            "centre": (ai_centre, hu_centre)}


def evaluate(board, ai_piece, human_piece, empty=0):
    """Heuristic value of a non-terminal board (higher = better for computer)."""
    return evaluate_detailed(board, ai_piece, human_piece, empty)["value"]


def terminal_value(board, ai_piece, human_piece):
    """Exact value of a full board: dominated by the difference in fours."""
    return W_TERMINAL * (count_fours(board, ai_piece) - count_fours(board, human_piece))


"""
README - expected Board interface (model/board.py)
    Board.rows, Board.cols            ints (>=6 rows, >=7 cols)
    Board.grid[r][c]                  0 = empty, otherwise a piece id; row 0 is the TOP row
    Board.copy()                      independent deep copy
    Board.valid_moves()               list of 0-based columns that are not full
    Board.drop_piece(col, piece)      drops piece in col (falls to lowest empty row)
    Board.is_full()                   True when no empty cell remains
"""