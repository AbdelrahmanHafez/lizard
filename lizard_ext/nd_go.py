"""Go statement boundaries for nesting depth."""


def go_nesting_tokens(tokens, context):
    """The semicolon after an initializer does not end its if statement."""
    for token in tokens:
        if token == 'if':
            function = context.current_function
            function.go_if_header = True
            function.go_header_depth = len(function.block_levels)
            function.go_initializer = False
        elif token in ('=', ':=', ';'):
            function = context.current_function
            if getattr(function, 'go_if_header', False) and not function.condition_depth:
                function.go_initializer = token != ';'
        elif token == '}':
            function = context.current_function
            if not getattr(function, 'go_if_header', False) and not function.condition_depth:
                # A case or a statement can end at a brace without a semicolon.
                context.end_statement()
        yield token


def opens_header_expression(function, token):
    """Only the body brace takes ownership of the pending if level."""
    if not getattr(function, 'go_if_header', False):
        return False
    if (len(function.block_levels) > function.go_header_depth
            or function.go_initializer or function.condition_depth
            or getattr(token, 'is_composite_literal_brace', False)):
        return True
    function.go_if_header = False
    return False
