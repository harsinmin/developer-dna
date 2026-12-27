"""Optional function-level C parser for preprocessed input."""
import re
from collections import Counter


def c_snapshot(source):
    try:
        from pycparser import c_parser, c_ast, c_generator
    except ImportError:
        raise ValueError("missing_parser") from None
    text = source.decode("utf8")
    # Preserve literals and line numbers when stripping comments.
    pattern = r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|//[^\n]*|/\*.*?\*/'''
    text = re.sub(pattern, lambda m: " " + "\n"*m[0].count("\n")
                  if m[0].startswith("/") else m[0], text, flags=re.S)
    try:
        tree = c_parser.CParser().parse(text)
    except c_parser.ParseError:
        raise ValueError("parse_error") from None
    result = {}
    generator = c_generator.CGenerator()
    for node in tree.ext:
        if isinstance(node, c_ast.FuncDef):
            key = ("function", node.decl.name)
            if key in result:
                raise ValueError("duplicate")
            result[key] = (node.decl.coord.line, generator.visit(node))
    return result, Counter()
