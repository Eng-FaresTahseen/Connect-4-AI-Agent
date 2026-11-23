"""
game_controller.py
------------------
Glue between the model (Board), the view (console / GUI) and the AI agent.

Flow: players alternate until the board is FULL.  The human picks a column via
the view; on the computer's turn the alpha-beta agent searches K levels, the
minimax tree is printed, and the chosen disc is dropped.  At the end the number
of connected-fours of each side is compared.

View interface (implemented by view/console_view.py AND view/game_view.py):
    show_board(board)               draw the board
    get_human_move(board) -> int    0-based column chosen by the human
    show_message(text)              print any message
    show_result(human_score, ai_score)
"""
import os
from ai.alpha_beta import AlphaBetaAgent
from ai.tree_printer import TreePrinter
from ai.heuristic import count_fours

EMPTY, HUMAN, AI = 0, 1, 2


class GameController:
    def __init__(self, board, view, k, human_first=True, print_depth=None,
                 show_leaf_boards=True, save_trees_dir="trees",
                 human_piece=HUMAN, ai_piece=AI, symbols=None):
        self.board, self.view, self.k = board, view, k
        self.human, self.ai = human_piece, ai_piece
        self.human_turn = human_first
        self.symbols = symbols or {human_piece: "H", ai_piece: "C"}
        self.agent = AlphaBetaAgent(ai_piece, human_piece, k, self.symbols, show_leaf_boards)
        self.printer = TreePrinter(print_depth,
                                   out=view.show_message if view.prints_tree_text else (lambda _line: None))
        self.save_dir = save_trees_dir
        self.turn_stats = []                      # one dict per computer move (for the report)
        if save_trees_dir:
            os.makedirs(save_trees_dir, exist_ok=True)

    # ------------------------------------------------------------------
    def run(self):
        self.view.show_board(self.board)
        while not self.board.is_full():
            if self.human_turn:
                self._human_move()
            else:
                self._ai_move()
            self.human_turn = not self.human_turn
            self.view.show_board(self.board)
            self.view.show_scores(count_fours(self.board, self.human),
                                  count_fours(self.board, self.ai))
        self._finish()

    # ------------------------------------------------------------------
    def _human_move(self):
        col = self.view.get_human_move(self.board)
        while col not in self.board.valid_moves():
            self.view.show_message("Invalid / full column, try again.")
            col = self.view.get_human_move(self.board)
        self.board.drop_piece(col, self.human)

    def _ai_move(self):
        self.view.show_message("Computer is thinking (K=%d)..." % self.k)
        col, root, stats = self.agent.get_best_move(self.board)

        n = len(self.turn_stats) + 1
        path = os.path.join(self.save_dir, "tree_turn_%02d.txt" % n) if self.save_dir else None
        self.printer.print_tree(root, path)       # console text (+ file for the report)
        self.view.show_search_tree(root, self.board, self.ai, self.human, col, stats)

        self.turn_stats.append(stats)
        self.view.show_message("Computer plays column %d | value=%s | nodes=%d | cut-offs=%d | time=%.3fs"
                               % (col + 1, stats["value"], stats["nodes"], stats["cutoffs"], stats["time"]))
        self.board.drop_piece(col, self.ai)

    def _finish(self):
        h, c = count_fours(self.board, self.human), count_fours(self.board, self.ai)
        self.view.show_result(h, c)
        if self.turn_stats:
            t = sum(s["time"] for s in self.turn_stats)
            nodes = sum(s["nodes"] for s in self.turn_stats)
            self.view.show_message("Totals over %d computer moves: time=%.2fs, nodes=%d (avg %.0f nodes, %.3fs / move)"
                                   % (len(self.turn_stats), t, nodes,
                                      nodes / len(self.turn_stats), t / len(self.turn_stats)))