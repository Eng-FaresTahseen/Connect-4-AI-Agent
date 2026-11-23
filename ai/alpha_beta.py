"""
alpha_beta.py
-------------
Minimax with alpha-beta pruning, depth-limited to K levels.

* The tree is cut after K plies; non-terminal cut-off states are scored with
  heuristic.evaluate().  A full board is scored exactly (difference in fours).
* The search records a tree of TreeNode objects so it can be printed afterwards.
* Move ordering (centre columns first) makes pruning much more effective.
"""
import time
from ai.heuristic import evaluate_detailed, terminal_value
from ai.tree_printer import TreeNode, board_to_text

INF = float("inf")


class AlphaBetaAgent:
    def __init__(self, ai_piece, human_piece, k, symbols=None, show_leaf_boards=True):
        """
        ai_piece / human_piece : piece ids used in board.grid
        k                      : depth limit (number of plies searched)
        symbols                : {piece_id: char} for printing leaf boards
        show_leaf_boards       : store board + heuristic breakdown inside leaves
        """
        self.ai, self.human, self.k = ai_piece, human_piece, k
        self.symbols = symbols or {ai_piece: "C", human_piece: "H"}
        self.show_leaf_boards = show_leaf_boards
        self.nodes = 0          # every state visited (root included)
        self.leaves = 0         # states evaluated by the heuristic / terminal test
        self.pruned = 0         # number of alpha-beta cut-offs

    # ------------------------------------------------------------------
    def get_best_move(self, board):
        """Return (best_column, root_TreeNode, stats_dict) for the computer."""
        self.nodes = self.leaves = self.pruned = 0
        start = time.perf_counter()
        root = self._search(board, self.k, -INF, INF, True, None)
        elapsed = time.perf_counter() - start

        # the root value equals the value of the first child that achieved it
        best_col = next(ch.col for ch in root.children if ch.value == root.value)
        stats = {"time": elapsed, "nodes": self.nodes, "leaves": self.leaves,
                 "cutoffs": self.pruned, "value": root.value, "k": self.k}
        return best_col, root, stats

    # ------------------------------------------------------------------
    @staticmethod
    def _ordered_moves(board):
        """Valid columns ordered from the centre outwards (better pruning)."""
        mid = (board.cols - 1) / 2
        return sorted(board.valid_moves(), key=lambda c: (abs(c - mid), c))

    def _search(self, board, depth, alpha, beta, maximizing, col):
        self.nodes += 1
        a0, b0 = alpha, beta

        # ---- full board: exact final score (game ends only when board is full)
        if board.is_full():
            self.leaves += 1
            n = TreeNode(col, "FULL", a0, b0)
            n.value = terminal_value(board, self.ai, self.human)
            if self.show_leaf_boards:
                n.board_text = board_to_text(board, self.symbols)
            return n

        # ---- depth limit reached: heuristic
        if depth == 0:
            self.leaves += 1
            n = TreeNode(col, "LEAF", a0, b0)
            d = evaluate_detailed(board, self.ai, self.human)
            n.value = d["value"]
            if self.show_leaf_boards:
                n.board_text = board_to_text(board, self.symbols) + [
                    "fours C/H=%d/%d  threes=%d/%d  playable threes=%d/%d  twos=%d/%d  centre=%d/%d"
                    % (d["fours"] + d["threes"] + d["playable_threes"] + d["twos"] + d["centre"])]
            return n

        node = TreeNode(col, "MAX" if maximizing else "MIN", a0, b0)
        moves = self._ordered_moves(board)
        piece = self.ai if maximizing else self.human

        if maximizing:
            best = -INF
            for i, m in enumerate(moves):
                child = board.copy()
                child.drop_piece(m, piece)
                cn = self._search(child, depth - 1, alpha, beta, False, m)
                node.children.append(cn)
                best = max(best, cn.value)
                alpha = max(alpha, best)
                if alpha >= beta:                     # beta cut-off
                    node.pruned_cols = moves[i + 1:]
                    if node.pruned_cols:
                        self.pruned += 1
                    break
        else:
            best = INF
            for i, m in enumerate(moves):
                child = board.copy()
                child.drop_piece(m, piece)
                cn = self._search(child, depth - 1, alpha, beta, True, m)
                node.children.append(cn)
                best = min(best, cn.value)
                beta = min(beta, best)
                if alpha >= beta:                     # alpha cut-off
                    node.pruned_cols = moves[i + 1:]
                    if node.pruned_cols:
                        self.pruned += 1
                    break
        node.value = best
        return node