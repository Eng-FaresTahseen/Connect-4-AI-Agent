"""
tree_printer.py
---------------
Builds / prints the minimax tree in a readable, traceable form.

Every node line shows:  the move that led to it (column, 1-based), node type
(MAX / MIN / LEAF / FULL), the alpha/beta window it was entered with and the
value it returned.  Leaves show the heuristic value (and, optionally, the board
with a breakdown).  Skipped siblings are shown as PRUNED lines.
"""


def fmt(x):
    """Pretty number; shows +inf / -inf."""
    if x == float("inf"):
        return "+inf"
    if x == float("-inf"):
        return "-inf"
    return str(x)


class TreeNode:
    __slots__ = ("col", "kind", "alpha", "beta", "value",
                 "children", "pruned_cols", "board_text")

    def __init__(self, col, kind, alpha, beta):
        self.col = col            # 0-based column of the move leading here (None for root)
        self.kind = kind          # "MAX", "MIN", "LEAF" or "FULL"
        self.alpha = alpha        # window on entry
        self.beta = beta
        self.value = None
        self.children = []
        self.pruned_cols = []     # sibling columns skipped by the cut-off
        self.board_text = None    # board + heuristic breakdown (leaves only)


def board_to_text(board, symbols):
    """Plain-text board, row 0 on top. `symbols` maps piece id -> character."""
    lines = []
    for r in range(board.rows):
        lines.append(" ".join(symbols.get(board.grid[r][c], ".") for c in range(board.cols)))
    return lines


class TreePrinter:
    def __init__(self, max_print_depth=None, out=print):
        """
        max_print_depth: only print nodes up to this depth (None = whole tree).
        out: function used for output (print by default).
        """
        self.max_print_depth = max_print_depth
        self.out = out

    def render(self, root):
        """Return the whole tree as a list of text lines."""
        lines = ["=" * 70,
                 "MINIMAX TREE WITH ALPHA-BETA   (columns are 1-based)",
                 "format: move [type] (alpha, beta on entry) => returned value",
                 "=" * 70]
        self._node(root, "", "", 0, lines, is_root=True)
        lines.append("=" * 70)
        return lines

    def _label(self, n, is_root):
        move = "ROOT" if is_root else "col %d" % (n.col + 1)
        if n.kind == "LEAF":
            return "%s [LEAF] heuristic = %s" % (move, fmt(n.value))
        if n.kind == "FULL":
            return "%s [FULL BOARD] final score value = %s" % (move, fmt(n.value))
        return "%s [%s] (a=%s, b=%s) => %s" % (move, n.kind, fmt(n.alpha), fmt(n.beta), fmt(n.value))

    def _node(self, n, head, tail, depth, lines, is_root=False):
        lines.append(head + self._label(n, is_root))
        if n.board_text:
            for t in n.board_text:
                lines.append(tail + "    " + t)
        if self.max_print_depth is not None and depth >= self.max_print_depth:
            if n.children:
                lines.append(tail + "    ... (%d children hidden, print depth limit)" % len(n.children))
            return
        items = list(n.children)
        has_pruned = bool(n.pruned_cols)
        for i, ch in enumerate(items):
            last = (i == len(items) - 1) and not has_pruned
            self._node(ch, tail + ("`-- " if last else "|-- "),
                       tail + ("    " if last else "|   "), depth + 1, lines)
        if has_pruned:
            cols = [c + 1 for c in n.pruned_cols]
            lines.append(tail + "`-- PRUNED cols %s (cut-off: alpha >= beta)" % cols)

    def print_tree(self, root, file_path=None):
        lines = self.render(root)
        for l in lines:
            self.out(l)
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")