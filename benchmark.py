"""
benchmark.py - time / nodes for different K (fills the report's analysis table).
Run:  python benchmark.py
"""
from model.board import Board
from ai.alpha_beta import AlphaBetaAgent

HUMAN, AI = 1, 2

def position():
    """A fixed mid-game position so results are comparable."""
    b = Board(6, 7)
    for col, p in [(3, AI), (3, HUMAN), (2, AI), (4, HUMAN), (2, AI), (2, HUMAN), (4, AI), (1, HUMAN)]:
        b.drop_piece(col, p)
    return b

print("%3s %12s %10s %9s %10s" % ("K", "nodes", "leaves", "cutoffs", "time(s)"))
for k in range(1, 8):
    agent = AlphaBetaAgent(AI, HUMAN, k, show_leaf_boards=False)   # no board text -> faster
    col, _, s = agent.get_best_move(position())
    print("%3d %12d %10d %9d %10.3f   best col=%d" % (k, s["nodes"], s["leaves"], s["cutoffs"], s["time"], col + 1))