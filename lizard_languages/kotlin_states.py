"""State machine for Kotlin declarations and function bodies."""

from .code_reader import CodeStateMachine, _previous_code
from .golike import GoLikeStates
from .swift import _next_significant, is_identifier
from .token_pattern import is_grouped_type_argument_token


class KotlinStates(GoLikeStates):  # pylint: disable=R0902,R0903

    FUNC_KEYWORD = 'fun'
    TYPE_KEYWORD = None
    _ACCESSORS = {'get', 'set'}
    _BEFORE_ACCESSOR_IDENTIFIER = {'.', '::', '@', ':', '=', 'typealias', '(', '[', '?:'}
    _ACCESSOR_MODIFIERS = {'public', 'protected', 'internal', 'private', 'inline', 'external'}
    _EXPRESSION_BODY_ENDERS = {
        'fun', 'class', 'interface', 'val', 'var', 'typealias',
    }
    _EXPRESSION_CONTINUES = {
        '=', '.', '::', ',', ':', '->', '+', '-', '*', '/', '%', '&&', '||', '!',
        '?:', '==', '!=', '===', '!==', '<', '>', '<=', '>=', 'in', 'is', 'as', 'as?',
        '@', 'if', 'else', 'when', 'object', 'throw', 'try', 'catch', 'finally',
    }
    _TYPE_PUNCTUATION = {'.', '?', '<', '>', ',', '(', ')', '->', '*'}
    # Words that start a declaration when they begin a line.
    _DECLARATION_STARTS = {
        '@', 'fun', 'val', 'var', 'class', 'interface', 'object', 'typealias',
        'init', 'constructor', 'companion', 'enum', 'data', 'sealed', 'annotation',
        'inner', 'value', 'open', 'abstract', 'final', 'override', 'lateinit',
        'const', 'suspend', 'inline', 'operator', 'infix', 'tailrec', 'expect',
        'actual', 'context', 'import', 'package',
    } | _ACCESSORS | _ACCESSOR_MODIFIERS
    _GLOBAL_TOKENS = _ACCESSORS | frozenset((
        '', None, FUNC_KEYWORD, '{', '}', 'class', 'object', '->', 'val', 'var', ',', 'interface', '[', 'when',
    ))
    _HEADER_OPERATORS = {':', 'where', '.', '->', ',', '<', '(', '&', 'suspend'}
    _EXPRESSION_DECLARATION_PREFIXES = _DECLARATION_STARTS - _EXPRESSION_BODY_ENDERS - _ACCESSORS

    def __init__(self, context, in_when_cases=False, accessor_declaration_scope=None,
                 expression_parent=None):
        super().__init__(context)
        self._in_when_cases = in_when_cases
        self._expression_parent = expression_parent
        self._expr_nesting = 0
        self._accessor_name = None
        self._accessor_declaration_scope = (
            accessor_declaration_scope or context.global_pseudo_function
        )
        self._when_return_state = self._state_global
        self._start_header()

    def _state_global(self, token):
        if token not in self._GLOBAL_TOKENS and token not in self.SPECIAL_FUNCTIONS:
            return
        if (token in self._ACCESSORS and self.last_token not in self._BEFORE_ACCESSOR_IDENTIFIER
                and self.context.current_function is self._accessor_declaration_scope):
            self._start_header()
            self._accessor_name = token
            self.context.push_new_function(token)
            self._state = self._after_accessor_name
        elif (token in ('class', 'object') and self.last_token != '::'
              and self.context.current_function is not self.context.global_pseudo_function):
            self._state = self._local_class_header
        elif token == '->':
            if self._in_when_cases:
                self.context.add_condition()
            else:
                self._state = self._function_type_result
        elif token in ('val', 'var', ',', 'interface', '['):
            if token != '[':
                self._state = self._expect_declaration_name
            elif self.last_token in ('@', ':'):
                self.next(self._annotation_group, token)
        elif token == 'when':
            self._start_when(self._state_global)
        elif token == self.FUNC_KEYWORD:
            self._start_header()
            self._accessor_name = None
            super(KotlinStates, self)._state_global(token)
        elif token == self.TYPE_KEYWORD or token in '{}' or token in self.SPECIAL_FUNCTIONS:
            super(KotlinStates, self)._state_global(token)

    @CodeStateMachine.read_inside_brackets_then("[]", "_state_global")
    def _annotation_group(self, token):
        # Names in `@get:[Trace set("count")]` cannot be accessors.
        pass

    def _local_class_header(self, token):
        if token == '(':
            self.next(self._local_class_parameters, token)
        elif token == '{':
            self.next(self._state_global)
            self._start_local_class_body()
        elif token in self._EXPRESSION_BODY_ENDERS or token in ('}', ';'):
            self.next(self._state_global, token)

    def _start_local_class_body(self):
        # A local class can declare accessors while its enclosing function is active.
        self.sub_state(KotlinStates(
            self.context, accessor_declaration_scope=self.context.current_function,
        ))

    @CodeStateMachine.read_inside_brackets_then("()", "_local_class_header")
    def _local_class_parameters(self, token):
        pass

    def _expect_declaration_name(self, token):
        # A name after `val`, `var` or `,` is not a keyword: `val type`,
        # `(name, set)`. A lambda or a `when` argument, a parameter
        # (`, val x`) and the `->` of a `when` branch keep their role.
        if (token in ('{', 'when', 'val', 'var')
                or token == '->' and self._in_when_cases
                or token == 'fun' and self.last_token == ','):
            self.next(self._state_global, token)
        else:
            self._state = self._state_global

    def _function_type_result(self, token):
        # Only a function type with a lambda initializer starts a function:
        # `val f: () -> Unit = { ... }`. The arrow of a lambda parameter list
        # or of a type with no lambda does not.
        if token == '=':
            self._state = self._lambda_initializer
        elif token not in self._TYPE_PUNCTUATION and not token[0].isupper():
            self.next(self._state_global, token)

    def _lambda_initializer(self, token):
        if token == '{':
            self.context.push_new_function("(anonymous)")
            self.next(self._function_impl, token)
        else:
            self.next(self._state_global, token)

    def _after_accessor_name(self, token):
        # A custom accessor needs parentheses before its body. Without them,
        # `get { ... }` calls a function with a trailing lambda.
        if token == '{':
            self._discard_pending_declaration(token)
        elif token == '(' and self._accessor_name == 'get':
            self._track_type(token)
            self._state = self._after_getter_opening
        else:
            self.next(self._expect_function_impl, token)

    def _after_getter_opening(self, token):
        # A getter has no parameters. An argument such as `get("/")` or
        # `get(route)` calls a function.
        if token == ')':
            self.next(self._expect_function_impl, token)
        else:
            self._discard_pending_declaration(token)

    def _expect_function_impl(self, token):
        if token == '=':
            self._expr_nesting = 0
            self._has_direct_anonymous = False
            self._expr_finished_anonymous = False
            self._expr_if_condition = False
            self._expr_open_ifs = 0
            self._expr_branch_function = False
            self._expr_needs_branch = False
            self._expr_infix = False
            self._expr_type_depth = None
            self._expr_closed_type = False
            self._expr_bang_after_operand = False
            self._expr_postfix_assertion = False
            self._expr_annotated = False
            self._expr_do_depth = 0
            self._expr_do_while = -1
            self._expr_body_operand = None
            self._expr_angles = None if self.context.current_function.name else []
            self._expr_type_end = -1
            # None until the first object expression, then the open header depths.
            self._expr_object_headers = None
            self.context.kotlin_expression_bodies.append(self)
            self._state = self._expression_body
        elif token == '{':
            self.next(self._function_impl, token)
        elif self._ends_declaration(token):
            # `abstract fun f(): Int` or `private set` has no body.
            self._abandon_bodyless_declaration(token)

    def _discard_pending_declaration(self, token):
        # The first line and token already count in the enclosing scope.
        self.fold_into_enclosing_function()
        self.context.current_function.nloc -= 1
        self.context.current_function.token_count -= 1
        self.next(self._state_global, token)

    def _ends_declaration(self, token):
        # Kotlin semicolons are optional, so a declaration without a body
        # also ends where the next declaration starts a line, or where the
        # other accessor follows it: `private set public get() { }`.
        ends = token in (';', '}') or (not self._type_is_open() and (
            (self.context.newline and token in self._DECLARATION_STARTS)
            or (token in self._ACCESSORS and token != self._accessor_name
                and (self.last_token == self._accessor_name
                     or self.last_token in self._ACCESSOR_MODIFIERS))))
        self._track_type(token)
        return ends

    def _start_header(self):
        self._type_depth = 0
        self._type_annotated = False

    def _type_is_open(self):
        # The next token continues a type that has an open `<` or `(`, that
        # follows an operator, or that follows an annotation or a context
        # receiver: `List<out`, `T &`, `@A`, `context(String)`.
        return (self._type_depth > 0 or self._type_annotated
                or self.last_token in self._HEADER_OPERATORS)

    def _track_type(self, token):
        # An annotation keeps its role through a qualified name and its
        # arguments: `@a.B(1)`.
        if token in ('<', '('):
            if self._type_depth == 0 and self.last_token == 'context':
                self._type_annotated = True
            self._type_depth += 1
        elif token in ('>', ')'):
            self._type_depth = max(0, self._type_depth - 1)
        elif self._type_depth == 0:
            self._type_annotated = self.last_token == '@' or (
                self._type_annotated and '.' in (token, self.last_token))

    def _start_when(self, return_state):
        self._when_return_state = return_state
        self._state = self._when_cases

    def _expression_body(self, token):
        if self._starts_nested_function(token):
            self._expr_branch_function = False
            self._has_direct_anonymous = self._has_direct_anonymous or not self._expr_nesting
            self.sub_state(KotlinStates(self.context, expression_parent=self), token=token)
            return
        if not self._expr_nesting:
            self._track_expression_tail(token)
        if token == 'when':
            self._start_when(self._expression_body)
            return
        if token == 'object' and self.last_token != '::':
            if self._expr_object_headers is None:
                self._expr_object_headers = []
            self._expr_object_headers.append(self._expr_nesting)
            return
        if token == '{' and self._at_object_body_depth():
            if self._expr_body_operand != token:
                self._expr_object_headers.pop()
                self._start_local_class_body()
                return
            self._expr_body_operand = None
        if token == '{':
            self.sub_state(self.statemachine_clone())
            return
        if token in ('(', '['):
            self._expr_nesting += 1
            return
        if token in ')]}':
            if self._expr_nesting > 0:
                self._expr_nesting -= 1
                self._expr_needs_branch = not self._expr_nesting and self._expr_if_condition
                return
            if token == '}':
                self._end_expression_body(token)
            return
        if self._expr_nesting == 0 and self._is_expression_body_ender(token):
            self._end_expression_body(token)

    def _at_object_body_depth(self):
        return self._expr_object_headers and self._expr_object_headers[-1] == self._expr_nesting

    def _starts_nested_function(self, token):
        return token == 'fun' and (self.last_token == '=' or self._expr_branch_function
                                   or self._expr_nesting and self.last_token in ('(', '[', ','))

    def _track_expression_tail(self, token):
        previous = self.last_token
        # An infix name can take its right operand on the next line.
        after_operand = (self._expr_finished_anonymous or self._expr_closed_type or self._expr_postfix_assertion
                         or self._is_expression_name(previous) or previous in (')', ']', '}')
                         or previous[:1].isdigit() or previous.startswith(('"', "'")))
        self._expr_finished_anonymous = False
        self._expr_postfix_assertion = token == '!' and self._expr_bang_after_operand
        self._expr_bang_after_operand = (token == '!' and after_operand and previous != '!'
                                         and not (self._expr_infix or self._expr_needs_branch))
        self._expr_infix = (not self._expr_infix and not self._expr_needs_branch
                            and self._is_expression_name(token) and after_operand)
        self._track_expression_type(token, previous)
        self._expr_needs_branch = False
        self._expr_if_condition = token == '(' and previous == 'if'
        if token == 'if':
            self._expr_open_ifs += 1
        elif token == 'else' and self._expr_open_ifs:
            self._expr_open_ifs -= 1
        self._expr_annotated = self._expr_annotated or token == '@'
        if token == 'do':
            self._expr_do_depth += 1

    def _track_expression_type(self, token, previous):
        # A cast or type check can end with `>` without waiting for an operand.
        self._expr_closed_type = False
        if token in _TYPE_OPERATORS:
            self._expr_type_depth = 0
        elif self._expr_type_depth is None:
            return
        elif token == '<':
            self._expr_type_depth += 1
        elif token == '>' and self._expr_type_depth:
            self._expr_type_depth -= 1
            if not self._expr_type_depth:
                self._expr_closed_type = True
                self._expr_type_depth = None
        elif self._expr_type_depth:
            if (token not in self._TYPE_PUNCTUATION and token not in ('in', '&')
                    and not self._is_expression_name(token)):
                self._expr_type_depth = None
        elif token == '(' or (token not in ('.', '?') and previous not in ('as', 'as?', 'is', '.')):
            self._expr_type_depth = None

    def _is_expression_name(self, token):
        return (token[:1].isalpha() or token.startswith(('_', '`'))) and token not in self._EXPRESSION_CONTINUES

    def _is_expression_body_ender(self, token):
        if token == self._expr_body_operand:
            self._expr_body_operand = None
            return False
        if token in self._ACCESSORS:
            return self._starts_sibling_accessor(token)
        if token == 'class' and self.last_token == '::':
            return False
        return token in self._EXPRESSION_BODY_ENDERS and not self._starts_nested_function(token)

    def _starts_sibling_accessor(self, token):
        if self._accessor_name is None or token == self._accessor_name:
            return False
        if self.last_token in ('=', '.', '::'):
            return False
        return (self.context.newline or self.last_token == ';'
                or self.last_token in self._ACCESSOR_MODIFIERS)

    def finish_expression_before(self, tokens, index):
        if self._state != self._expression_body:
            return
        token = tokens[index]
        if token == 'fun':
            control = _control_before_body(tokens, index)
            if control >= 0 and tokens[control] in ('if', 'else') and not self._expr_finished_anonymous:
                self._expr_branch_function = True
                return
        if token == '{' and self._at_object_body_depth() and self._starts_control_body(tokens, index):
            # A delegated control expression can open a block before the object body.
            self._expr_body_operand = token
        if self._expr_nesting:
            return
        if (self._accessor_name and token in self._ACCESSORS
                and (tokens[index + 1:index + 2] == ['@'] or self._starts_control_body(tokens, index)
                     or self._expr_annotated and _follows_annotation(tokens, index))):
            self._expr_body_operand = token
            return
        if token == 'else' and not self.context.current_function.name and not self._expr_open_ifs:
            self._finish_expression_body()
            return
        if (self._in_when_cases and not self.context.current_function.name
                and _starts_line(tokens, index) and not self._expression_needs_operand()
                and not self._starts_control_body(tokens, index)
                and _starts_when_arm(tokens, index, self._EXPRESSION_CONTINUES)):
            self._finish_expression_body()
            return
        if token == ';':
            if not _continues_if_after_semicolon(tokens, index):
                self._finish_expression_body()
            return
        if token == 'while' and self._expr_do_depth and not self._starts_control_body(tokens, index):
            self._expr_do_depth -= 1
            self._expr_do_while = index
            return
        if (token in ('@', 'fun', 'get', 'set')
                and (self._has_direct_anonymous or self._direct_expression_parent())
                and self._starts_control_body(tokens, index)):
            self._expr_body_operand = token
            return
        if (token == '}' or token in self._EXPRESSION_BODY_ENDERS and self._is_expression_body_ender(token)
                or token in ('if', 'while') and self._starts_statement_after_expression(tokens, index)
                or self.context.current_function.defined_in_function and self._starts_block_statement(tokens, index)
                or token in self._DECLARATION_STARTS and self._starts_following_declaration(tokens, index)):
            self._finish_expression_body()
        elif self._expr_angles is not None:
            if (token in (')', ']')
                    or token == ',' and not self._expr_object_headers and not self._callback_type_comma(tokens, index)):
                self._finish_expression_body()
            elif token == '<':
                self._expr_angles.append(index)
            elif token == '>' and self._expr_angles:
                self._expr_angles.pop()

    def _starts_following_declaration(self, tokens, index):
        parent = self._direct_expression_parent()
        local_class_member = self._accessor_declaration_scope is not self.context.global_pseudo_function
        contains_object = self._expr_object_headers is not None
        if self._expression_needs_operand() or not _starts_line(tokens, index):
            return False
        following = index
        while following is not None and tokens[following] in self._EXPRESSION_DECLARATION_PREFIXES:
            prefix = tokens[following]
            if prefix == '@':
                following = _after_annotation(tokens, following)
            else:
                following = _next_significant(tokens, following + 1)
                if following is not None:
                    part = tokens[following]
                    if prefix == 'init' and local_class_member and part == '{':
                        return True
                    if prefix == 'companion' and part == 'object':
                        return True
                    if prefix == 'object' and is_identifier(part):
                        return True
        if following is None:
            return False
        token = tokens[following]
        if following != index and token in self._EXPRESSION_BODY_ENDERS:
            return True
        owner = parent or self
        return (token in self._ACCESSORS and owner._accessor_name is not None
                and token != owner._accessor_name and tokens[following + 1:following + 2] != ['@']
                and (following != index or parent or self._has_direct_anonymous or local_class_member
                     or contains_object or _accessor_has_body(tokens, following)))

    def _direct_expression_parent(self):
        parent = self._expression_parent
        return parent if parent is not None and not parent._expr_nesting else None

    def _callback_type_comma(self, tokens, index):
        # A confirmed close covers the remaining commas in the type list.
        if index < self._expr_type_end:
            return True
        if not self._expr_angles:
            return False
        self._expr_type_end = _find_type_argument_end(tokens, index, self._expr_angles)
        return index < self._expr_type_end

    def _starts_statement_after_expression(self, tokens, index):
        parent = self._direct_expression_parent()
        function = self.context.current_function
        local_expression = function.defined_in_function and (function.name or parent)
        if (not (local_expression or self._has_direct_anonymous) or not _starts_line(tokens, index)
                or self._starts_control_body(tokens, index)):
            return False
        if self._expr_annotated and _follows_cast_target(tokens, index):
            return True
        if self._expression_needs_operand():
            return False
        if tokens[index] == 'if':
            return not self._expr_annotated or not _follows_annotation(tokens, index)
        return self._has_direct_anonymous or parent

    def _starts_block_statement(self, tokens, index):
        token = tokens[index]
        if not self.context.current_function.name or self._expr_object_headers or self._expr_type_depth:
            return False
        if (not _starts_line(tokens, index) or self._expression_needs_operand()
                or self._starts_control_body(tokens, index)):
            return False
        if _follows_annotation(tokens, index):
            return False
        if _starts_prefixed_block(tokens, index):
            return not _continues_with_lambda(tokens, index)
        return (token in ('while', 'for', 'do', 'return', 'throw', 'when', 'try')
                or _is_callable_name(token) and token not in self._EXPRESSION_CONTINUES)

    def _starts_control_body(self, tokens, index):
        if self._expr_finished_anonymous:
            return False
        control = _control_before_body(tokens, index)
        if control < 0 or control == self._expr_do_while:
            return False
        # A do can omit its body and go straight to its while condition.
        return not (tokens[control] == 'do' and tokens[index] == 'while'
                    and control == _previous_code(tokens, index, line_breaks=True))

    def _expression_needs_operand(self):
        return (not self._expr_finished_anonymous
                and (self._expr_needs_branch or self._expr_infix
                     or self.last_token in self._EXPRESSION_CONTINUES
                     and not (self._expr_closed_type or self._expr_postfix_assertion)))

    def _end_expression_body(self, token):
        self._finish_expression_body()
        self.next(self._state_global, token)

    def _finish_expression_body(self):
        self.context.kotlin_expression_bodies.pop()
        self._end_expression_function()
        self._state = self._state_global
        if self._expression_parent is not None:
            self._expression_parent.next(self._expression_parent.saved_state)

    def statemachine_before_return(self):
        nested = self._state
        if isinstance(nested, KotlinStates) and nested._expression_parent is self:
            nested.statemachine_before_return()
        if self._state == self._expression_body:
            self._finish_expression_body()

    def _function_name(self, token):
        if token == '(' and self._expression_parent is not None:
            return self.next(self._function_dec, token)
        if token == "<":
            self.next(self._template, token)
        elif token == "interface":
            self.fold_into_enclosing_function()
            self.next(self._state_global, token)
        elif token == "@":
            self._state = self._receiver_annotation
        elif not self._receiver_type_end(token):
            return super(KotlinStates, self)._function_name(token)

    def _function_impl(self, token):
        if self._expression_parent is None:
            super()._function_impl(token)
        else:
            self.sub_state(self.statemachine_clone(), self._finish_braced_callback)

    def _finish_braced_callback(self):
        self._end_expression_function()
        self.statemachine_return()

    def _end_expression_function(self):
        function = self.context.current_function
        self.context.end_of_function()
        if self._expression_parent is not None:
            enclosing = self.context.current_function
            enclosing.end_line = max(enclosing.end_line, function.end_line)
            parent = self._direct_expression_parent()
            if parent is not None:
                parent._expr_finished_anonymous = True

    def _receiver_annotation(self, _):
        self._state = self._function_name

    def _expect_function_dec(self, token):
        if not self._receiver_type_end(token):
            super()._expect_function_dec(token)

    def _receiver_type_end(self, token):
        # In `fun String.f()` and `fun List<T>?.f()`, the name read so far
        # is the receiver type. The function name comes after the dot.
        # A type argument list with a `?`, such as `<T?>`, is one token.
        if token == '.':
            self.context.current_function.name = ''
            self.context.current_function.long_name = ''
            self._state = self._function_name
        return token in ('.', '?') or token[:1] == '<' and token[-1:] == '>' and len(token) > 1

    @CodeStateMachine.read_inside_brackets_then("<>", "_function_name")
    def _template(self, tokens):
        pass

    def _when_cases(self, token):
        def callback():
            self.context.add_condition(inc=-1)
            self.next(self._when_return_state)
        if token != '{':
            return
        self.sub_state(KotlinStates(self.context, in_when_cases=True), callback)


_TYPE_OPERATORS = {'as', 'as?', 'is'}
_CONTINUES_AT_LINE_START = {'.', '?', '?:', '&&', '||', 'as', 'as?'}
_TYPE_MODIFIERS = {'in', 'out', 'suspend', 'context'}
_TYPE_GROUP_PREFIXES = {'<', ',', '(', '->', ':', '.', '&'} | _TYPE_MODIFIERS
_NULLABLE_MARKERS = {'?', '??'}
_TYPE_SYNTAX = {'.', ',', '*', ':', '->', '&'} | _NULLABLE_MARKERS
_NON_TYPE_NAMES = {
    'if', 'else', 'when', 'try', 'catch', 'finally', 'return', 'throw',
    'true', 'false', 'null', 'this', 'super', 'as', 'is',
    'val', 'var', 'fun', 'object', 'class', 'interface',
}


def _starts_line(tokens, index):
    previous = _previous_code(tokens, index, line_breaks=True)
    return any('\n' in token for token in tokens[previous + 1:index])


def _starts_when_arm(tokens, index, continues_after):
    first = tokens[index]
    if first in _CONTINUES_AT_LINE_START or (_starts_prefixed_block(tokens, index) and _follows_call(tokens, index)):
        return False
    if first == 'else':
        arrow = _next_significant(tokens, index + 1)
        return arrow is not None and tokens[arrow] == '->'
    closing = {'(': ')', '[': ']', '{': '}'}
    cursor = index
    open_ifs = 0
    while cursor < len(tokens):
        token = tokens[cursor]
        if token == '->':
            return cursor > index and not open_ifs
        if token == 'if':
            open_ifs += 1
        elif token == 'else':
            following = _next_significant(tokens, cursor + 1)
            if not open_ifs or following is None or tokens[following] == '->':
                return False
            open_ifs -= 1
        if token in (')', ']', '}', ';'):
            return False
        if token == '\n':
            previous = _previous_code(tokens, cursor, line_breaks=True)
            if previous < index:
                return False
            if not open_ifs and tokens[previous] not in continues_after:
                following = _next_significant(tokens, cursor + 1)
                if following is None:
                    return False
                if tokens[following] == '->':
                    return True
                if tokens[following] not in _CONTINUES_AT_LINE_START:
                    return False
        elif token in closing:
            end = _matching_delimiter(tokens, cursor, token, closing[token], 1)
            if end is None:
                return False
            cursor = end
        cursor += 1
    return False


def _accessor_has_body(tokens, index):
    parameters = _next_significant(tokens, index + 1)
    if parameters is None or tokens[parameters] != '(':
        return False
    body = _after_group(tokens, parameters, '(', ')')
    return body is not None and tokens[body] in ('=', '{', ':')


def _follows_annotation(tokens, index):
    previous = _previous_code(tokens, index, line_breaks=True)
    while previous >= 0 and tokens[previous] == '!':
        previous = _previous_code(tokens, previous, line_breaks=True)
    annotation = _type_annotation_prefix(tokens, previous) if previous >= 0 else -1
    return annotation >= 0 and tokens[annotation] == '@'


def _starts_prefixed_block(tokens, index):
    while index is not None:
        token = tokens[index]
        if token == '@':
            index = _after_annotation(tokens, index)
        elif is_identifier(token) and tokens[index + 1:index + 2] == ['@']:
            index = _next_significant(tokens, index + 2)
        else:
            return token == '{'
    return False


def _follows_call(tokens, index):
    end = _previous_code(tokens, index, line_breaks=True)
    if end < 0 or tokens[end] != ')':
        return False
    name = _before_group(tokens, end, '(', ')')
    if name >= 0 and tokens[name] == '!':
        first_bang = _previous_code(tokens, name, line_breaks=True)
        if first_bang >= 0 and tokens[first_bang] == '!':
            name = _previous_code(tokens, first_bang, line_breaks=True)
    name = _before_type_arguments(tokens, name)
    if name < 0:
        return False
    token = tokens[name]
    if token.endswith('!!'):
        token = token[:-2]
    return token in (')', ']', 'this') or _is_callable_name(token)


def _is_callable_name(token):
    return is_identifier(token) and token not in _NON_TYPE_NAMES and token not in ('for', 'while', 'catch')


def _continues_with_lambda(tokens, index):
    if _follows_call(tokens, index):
        return True
    end = _previous_code(tokens, index, line_breaks=True)
    name = _before_type_arguments(tokens, end)
    return (0 <= name < end and _is_callable_name(tokens[name])
            and not _follows_type_operator(tokens, _before_qualified_name(tokens, name)))


def _control_before_body(tokens, index):
    end = _previous_code(tokens, index, line_breaks=True)
    # Annotations prefix the body and can occupy a separate line.
    while end >= 0:
        if tokens[end] in ('do', 'else', 'try') or (tokens[end] == 'finally' and _follows_try_block(tokens, end)):
            return end
        if tokens[end] == ')':
            header = _before_group(tokens, end, '(', ')')
            if header >= 0:
                keyword = tokens[header]
                if keyword in ('for', 'if', 'while') or (keyword == 'catch' and _follows_try_block(tokens, header)):
                    return header
        if tokens[end] == '@' and end > 0 and is_identifier(tokens[end - 1]):
            end = _previous_code(tokens, end - 1, line_breaks=True)
            continue
        annotation = _type_annotation_prefix(tokens, end)
        if annotation < 0 or tokens[annotation] != '@':
            break
        end = _previous_code(tokens, annotation, line_breaks=True)
    return -1


def _follows_try_block(tokens, handler):
    end = _previous_code(tokens, handler, line_breaks=True)
    while end >= 0 and tokens[end] == '}':
        before = _before_group(tokens, end, '{', '}')
        if before < 0:
            break
        if tokens[before] == 'try':
            return True
        if tokens[before] != ')':
            break
        catch = _before_group(tokens, before, '(', ')')
        if catch < 0 or tokens[catch] != 'catch':
            break
        end = _previous_code(tokens, catch, line_breaks=True)
    return False


def _continues_if_after_semicolon(tokens, index):
    following = _next_significant(tokens, index + 1)
    if following is None or tokens[following] != 'else':
        return False
    body = _next_significant(tokens, following + 1)
    return body is not None and tokens[body] != '->'


def _find_type_argument_end(tokens, comma, angles, required_close=None):
    # Check the arguments around a comma only when a preceding '<' could
    # be a comparison. Only angles opened before the comma can own it.
    depth = len(angles)
    groups = []
    previous = '<'
    index = _next_significant(tokens, angles[-1] + 1)
    while index is not None:
        token = tokens[index]
        if token == '@':
            index = _after_annotation(tokens, index)
            continue
        if token == '(':
            if previous not in _TYPE_GROUP_PREFIXES:
                break  # A name followed by '(' is a call.
            groups.append((depth, previous))
        elif token == ')':
            if not groups or groups[-1][0] != depth:
                break  # This closes the caller's parentheses.
            _, prefix = groups.pop()
            if prefix in ('context', 'suspend'):
                following = _next_significant(tokens, index + 1)
                next_token = tokens[following] if following is not None else ''
                if (next_token in ('', ',', '>', ')')
                        or prefix == 'suspend' and next_token != '->'):
                    break
                if prefix == 'context':
                    token = prefix
        elif token == '<':
            depth += 1
        elif token == '>':
            if groups and groups[-1][0] == depth:
                break
            depth -= 1
            if index > comma and depth < len(angles) and not groups:
                if (index == required_close or required_close is None
                        and _has_type_argument_suffix(tokens, index, angles[depth])):
                    return index
            if not depth:
                break
        elif _is_type_name(token):
            if _is_type_name(previous) and previous not in _TYPE_MODIFIERS:
                break
        elif token not in _TYPE_SYNTAX and not (token.startswith('<') and token.endswith('>')):
            break  # Indexing and expression operators cannot appear in a type.
        previous = token
        index = _next_significant(tokens, index + 1)
    return -1


def _has_type_argument_suffix(tokens, closing, opening):
    name = _previous_code(tokens, opening, line_breaks=True)
    if _follows_type_operator(tokens, _before_completed_cast_type(tokens, name)):
        return False
    suffix = _next_significant(tokens, closing + 1)
    if suffix is not None and (
            tokens[suffix] in ('(', '{', '.', '?', '::', '@')
            or _is_type_name(tokens[suffix]) and tokens[suffix + 1:suffix + 2] == ['@']):
        return True
    # A cast or type check can end with the type, `value as Map<K, V>`.
    return _follows_type_operator(tokens, _before_qualified_name(tokens, name))


def _before_completed_cast_type(tokens, end):
    # '<' after a grouped, generic or nullable cast type compares values.
    index = end
    while index >= 0 and tokens[index] in _NULLABLE_MARKERS:
        index = _previous_code(tokens, index, line_breaks=True)
    if index < 0:
        return -1
    if tokens[index] == ')':
        return _before_group(tokens, index, '(', ')')
    name = _before_type_arguments(tokens, index)
    if name >= 0 and _is_type_name(tokens[name]) and (name != end or tokens[name].endswith('?')):
        return _before_qualified_name(tokens, name)
    return -1


def _follows_cast_target(tokens, index):
    # Expressions in type annotations can interrupt the type tail tracker.
    end = _previous_code(tokens, index, line_breaks=True)
    before = _before_type_annotations(tokens, _before_cast_type_atom(tokens, end))
    # Kotlin uses a single '&' in types, including before a parenthesized bound.
    if before >= 0 and tokens[before] == '&':
        parameter = _previous_code(tokens, before, line_breaks=True)
        before = _before_type_annotations(tokens, _before_cast_type_atom(tokens, parameter))
    while before >= 0 and tokens[before] == '->':
        parameters = _previous_code(tokens, before, line_breaks=True)
        if parameters < 0 or tokens[parameters] != ')':
            return False
        before = _before_group(tokens, parameters, '(', ')')
        if before >= 0 and tokens[before] == '.':
            receiver = _previous_code(tokens, before, line_breaks=True)
            before = _before_cast_type_atom(tokens, receiver)
        before = _before_type_annotations(tokens, before)
        if before >= 0 and tokens[before] == 'suspend':
            before = _before_type_annotations(tokens, _previous_code(tokens, before, line_breaks=True))
    return before >= 0 and tokens[before] in _TYPE_OPERATORS


def _before_cast_type_atom(tokens, end):
    while end >= 0 and tokens[end] in _NULLABLE_MARKERS:
        end = _previous_code(tokens, end, line_breaks=True)
    if end < 0:
        return -1
    if tokens[end] == ')':
        return _before_group(tokens, end, '(', ')')
    if tokens[end] == '>':
        opening = _matching_delimiter(tokens, end, '>', '<', -1)
        if opening is None:
            return -1
        name = _previous_code(tokens, opening, line_breaks=True)
        # A nullable type is complete before a following comparison.
        if (name < 0 or tokens[name].endswith('?')
                or _find_type_argument_end(tokens, opening, [opening], required_close=end) != end):
            return -1
    else:
        name = _before_type_arguments(tokens, end)
    return _before_qualified_name(tokens, name) if name >= 0 and _is_type_name(tokens[name]) else -1


def _follows_type_operator(tokens, index):
    before = _before_type_annotations(tokens, index)
    return before >= 0 and tokens[before] in _TYPE_OPERATORS


def _before_type_annotations(tokens, index):
    while index >= 0 and tokens[index] not in _TYPE_OPERATORS:
        annotation = _type_annotation_prefix(tokens, index)
        if annotation < 0 or tokens[annotation] != '@':
            break
        index = _previous_code(tokens, annotation, line_breaks=True)
    return index


def _type_annotation_prefix(tokens, index):
    # `@[A B]` groups annotations. A single annotation can have both kinds of arguments.
    if tokens[index] == ']':
        return _before_group(tokens, index, '[', ']')
    if tokens[index] == ')':
        index = _before_group(tokens, index, '(', ')')
    index = _before_type_arguments(tokens, index)
    if index >= 0 and is_identifier(tokens[index]):
        return _before_qualified_name(tokens, index)
    return -1


def _before_type_arguments(tokens, index):
    if index >= 0:
        if tokens[index] == '>':
            return _before_group(tokens, index, '<', '>')
        if is_grouped_type_argument_token(tokens[index]):
            return _previous_code(tokens, index, line_breaks=True)
    return index


def _before_qualified_name(tokens, index):
    before = _previous_code(tokens, index, line_breaks=True)
    while before > 0 and tokens[before] == '.':
        qualifier_end = _previous_code(tokens, before, line_breaks=True)
        index = _before_type_arguments(tokens, qualifier_end)
        before = _previous_code(tokens, index, line_breaks=True)
    return before


def _before_group(tokens, end, opening, closing):
    start = _matching_delimiter(tokens, end, closing, opening, -1)
    return _previous_code(tokens, start, line_breaks=True) if start is not None else -1


def _after_annotation(tokens, index):
    name = _next_significant(tokens, index + 1)
    if name is not None and is_identifier(tokens[name]):
        target = _next_significant(tokens, name + 1)
        if target is not None and tokens[target] == ':':
            name = _next_significant(tokens, target + 1)
    if name is not None and tokens[name] == '[':
        return _after_group(tokens, name, '[', ']')
    while name is not None and is_identifier(tokens[name]):
        index = _next_significant(tokens, name + 1)
        if index is None or tokens[index] != '.':
            break
        name = _next_significant(tokens, index + 1)
    else:
        return None
    if index is not None:
        if tokens[index] == '<':
            index = _after_group(tokens, index, '<', '>')
        elif is_grouped_type_argument_token(tokens[index]):
            index = _next_significant(tokens, index + 1)
    if index is not None and tokens[index] == '(':
        return _after_group(tokens, index, '(', ')')
    return index


def _after_group(tokens, start, opening, closing):
    end = _matching_delimiter(tokens, start, opening, closing, 1)
    return _next_significant(tokens, end + 1) if end is not None else None


def _matching_delimiter(tokens, start, near, far, step):
    depth = 1
    index = start + step
    angle_group = near in ('<', '>')
    entry_paren, exit_paren = ('(', ')') if step > 0 else (')', '(')
    while 0 <= index < len(tokens):
        token = tokens[index]
        if angle_group and token == entry_paren:
            # Annotation arguments can compare values inside a type argument list.
            index = _matching_delimiter(tokens, index, entry_paren, exit_paren, step)
            if index is None:
                return None
        elif token == near:
            depth += 1
        elif token == far:
            depth -= 1
            if not depth:
                return index
        index += step
    return None


def _is_type_name(token):
    name = token.rstrip('?')
    return is_identifier(name) and name not in _NON_TYPE_NAMES
