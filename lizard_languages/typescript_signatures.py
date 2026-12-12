"""Distinguish possible signatures and return annotations from expressions."""

from .code_reader import MemberName
from .javascript_bindings import JavaScriptBindings
from .javascript_expression import ends_expression, starts_statement
from .javascript_templates import interpolation_code
from .typescript_type_annotation import TypeScriptTypeAnnotationStates


class ReturnTypeColon(str):
    """A colon confirmed to belong to an arrow's return annotation."""


class ConstructorTypeOpen(str):
    """The start of a constructor type argument list with a function type."""


def constructor_has_function_type(tokens):
    annotation = TypeScriptTypeAnnotationStates(None)
    function_type = False
    previous = None
    bare_void = False
    for token in tokens:
        if token.isspace() or token.startswith(('//', '/*')):
            continue
        # A nested arrow with a bare void result cannot be a value
        # expression. The runtime void operator requires an operand.
        if bare_void and token in (')', ']', '}', ',', ';', '>'):
            function_type = True
        if token == '=>' and annotation.accepts_function_type_arrow():
            function_type = True
        bare_void = previous == '=>' and token == 'void'
        previous = token
        if annotation(token):
            if token != ',':
                return token == '>' and function_type
            annotation = TypeScriptTypeAnnotationStates(None)
    return False


class ArrowParameterOpen(str):
    """The opening parenthesis of a confirmed arrow signature."""


class ArrowTypeParameter(MemberName):
    """Type parameter tokens cannot act as runtime keywords."""


def is_grouped_property_value(tokens):
    """Distinguish a grouped expression from the formals of a property arrow."""
    code = _signature_tokens(tokens)
    first = next(code, None)
    if first in ('(', 'async', 'function'):
        # The signature reader already recognizes these groups and keeps
        # the property name for a function created directly inside one.
        return False
    return _parenthesis_follower(first, code) not in (None, '=>', ':')


def is_arrow_parameter_group(tokens, has_annotations, ternary_depth):
    """Check the token after a possible arrow's parameters."""
    code = _signature_tokens(tokens)
    follower = _parenthesis_follower(next(code, None), code)
    return follower == '=>' or (
        follower == ':' and has_annotations
        and (not ternary_depth or return_type_colon(tokens, ternary_depth)))


def arrow_type_parameter_bounds(tokens, ternary_depth):
    """Find the type close and formal open of a confirmed generic arrow."""
    has_comma = False

    def type_tokens():
        nonlocal has_comma
        for offset, token in enumerate(tokens):
            if getattr(token, 'is_jsx_markup', False):
                return
            if not token.isspace() and not token.startswith(('//', '/*')):
                has_comma |= token == ','
                yield offset, token

    code = type_tokens()
    for offset, token in code:
        if token == '>':  # The closing bracket can follow a trailing comma.
            break
        if token == 'const':
            _, token = next(code, (0, ''))
        if not token.replace('$', '_').isidentifier():
            return None
        offset, token = next(code, (0, ''))
        if token == 'extends':
            offset, token = _type_parameter_annotation_end(code)
        if token == '=':
            offset, token = _type_parameter_annotation_end(code)
        if token == '>':
            break
        if token != ',':
            return None
    else:
        return None
    formal_open, opening = next(code, (0, ''))
    if has_comma and opening == '(' and is_arrow_parameter_group(tokens, True, ternary_depth):
        return offset, formal_open
    return None


def _type_parameter_annotation_end(code):
    annotation = TypeScriptTypeAnnotationStates(None)
    for offset, token in code:
        if annotation(token):
            if annotation._conditional_questions:
                # An unfinished branch cannot end at a type parameter separator.
                break
            return offset, token
    return 0, ''


def _signature_tokens(tokens):
    return (token for token in tokens
            if not (token.isspace() or token.startswith(('//', '/*'))
                    or getattr(token, 'is_jsx_markup', False)))


def _parenthesis_follower(first, code):
    if first == ')':
        return next(code, None)
    depth = 1 + (first == '(')
    for token in code:
        if token == '(':
            depth += 1
        elif token == ')':
            depth -= 1
            if not depth:
                return next(code, None)
    return None


def return_type_colon(tokens, depth):
    """Use the existing type reader; a conditional must keep its separator."""
    annotation = TypeScriptTypeAnnotationStates(None)
    for token in tokens:
        if token.isspace() or token.startswith(('//', '/*')):
            continue
        if annotation(token):
            token = annotation.saved_token
            if token != '=>':
                return False
            return not depth or _has_branch_separators(tokens, depth)
    return False


def _has_branch_separators(tokens, required):
    closing = JavaScriptBindings.BRACKETS
    stack = []
    questions = 0
    previous = ''
    line_start = False
    for token in tokens:
        if token.isspace() or token.startswith(('//', '/*')):
            line_start |= '\n' in token
            continue
        if not stack:
            if (line_start and ends_expression(previous)
                    and starts_statement(token)):
                return False
            if token in (';', ',', ')', ']', '}'):
                return False
            if token == '?':
                questions += 1
            elif token == ':':
                if not questions:
                    required -= 1
                    if not required:
                        return True
                else:
                    questions -= 1
        if token in closing:
            stack.append(closing[token])
        elif stack and token == stack[-1]:
            stack.pop()
        previous = token
        line_start = False
    return False


def template_call_type_arguments(tokens, tokenize):
    """Confirm template literal types before the opening '(' of a call."""
    annotation = TypeScriptTypeAnnotationStates(None)
    saw_template = in_interpolation = False
    count = 0
    for token in tokens:
        if token.isspace():
            continue
        count += 1
        if token.startswith(('//', '/*')):
            continue
        if in_interpolation:
            if not _interpolation_is_type(token, tokenize):
                return 0
            in_interpolation = False
        elif token == '${':
            saw_template = in_interpolation = True
        elif token.startswith('`') and '${' in token:
            if not all(_interpolation_is_type(token[start:end], tokenize)
                       for start, end in interpolation_code(token, False)):
                return 0
            saw_template = True
        if annotation(token):
            if not _complete_template_type(annotation):
                return 0
            if token == ',':
                annotation = TypeScriptTypeAnnotationStates(None)
            elif token == '>' and saw_template:
                following = next((part for part in tokens if not _type_whitespace(part)), None)
                return count if following == '(' else 0
            else:
                return 0
    return 0


def _interpolation_is_type(source, tokenize):
    annotation = TypeScriptTypeAnnotationStates(None)
    for token in tokenize(source):
        if not _type_whitespace(token) and annotation(token):
            return False
    return _complete_template_type(annotation)


def _complete_template_type(annotation):
    return not (annotation._brackets or annotation._expect_type
                or annotation._conditional_type or annotation._conditional_questions
                or annotation._qualified_type)


def _type_whitespace(token):
    return token.isspace() or token.startswith(('//', '/*'))
