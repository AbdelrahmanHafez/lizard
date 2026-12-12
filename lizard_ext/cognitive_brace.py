"""Brace, parenthesis, and semicolon nesting for cognitive complexity."""

from .cognitive_actions import _BraceActions
from .cognitive_counter import (
    BODY, BODY_PENDING, BRACE_HEAD, PAREN_HEAD, _Counter, _Frame, _IF_LIKE,
    _ROUTED_ATTRIBUTE_END)
from .cognitive_heads import _BraceHeads
from .cognitive_profile import _EXPRESSION_BREAKERS, _LAMBDA_TRIGGERS, _is_word


class _BraceCounter(_BraceActions, _BraceHeads, _Counter):  # pylint: disable=R0904
    """Nesting from braces, parentheses and semicolons (C-like languages).

    A structure is a frame: its *head* (``if (...)``) is followed by a body
    that is either braced or a single statement.  A finished body waits one
    token before its frame is popped, so that ``else``, ``catch``,
    ``finally`` and the ``while`` of a ``do`` bind to the right structure.
    """

    def __init__(self, reader, profile, gated):
        super(_BraceCounter, self).__init__(reader, profile, gated)
        self.lambda_triggers = _LAMBDA_TRIGGERS[profile.lambda_style]
        self.actions = self._keyword_actions(profile)
        self.track_ternary_arms = reader.language_names[0] in ('cpp', 'objectivec')
        self.cpp_operator_names = self.track_ternary_arms and reader.cpp_operator_names
        self.operator_comma_followers = ()
        if self.track_ternary_arms and reader.context.fileinfo.filename.lower().endswith('.h'):
            self.operator_comma_followers = reader.operator_comma_followers
        if not profile.nesting:
            self._process = self._process_flat

    def _process(self, token):  # pylint: disable=E0202
        if token is _ROUTED_ATTRIBUTE_END:
            top = self._top_structure()
            if top is not None and top.phase in (PAREN_HEAD, BRACE_HEAD):
                self._in_head_expression(top, token)
            return
        if token == '?' and getattr(token, 'is_optional', False):
            return
        state = self.state
        line = self.line
        if line != state.line:
            self._new_line(line)
        if state.pending:
            if state.pending_operator_comma:
                state.pending_operator_comma = False
                state.pending -= 1
                if token not in self.operator_comma_followers:
                    state.logical.pop(state.pdepth, None)
                    self._pop_expression_frames(peer_separator=True, same_brace=True)
            self._resolve_pending(token)
        bracket = token
        if _is_word(token):
            self._arm_word(token)
        elif self.track_ternary_arms and (token in self.reader.bracket_digraphs or '\n' in token):
            # Keep the original spelling for the lambda scan.
            bracket = self.reader.bracket_digraph_spelling(token) or token
        if state.pending_logical is not None:
            if self._resolve_pending_logical(token):
                return
        if state.pending_ternary:
            self._resolve_pending_ternary(token)
        frames = state.frames
        if frames and frames[-1].closing:
            if self._resolve_closing(token):
                return
        if token == ':' and not self.track_ternary_arms and (
                getattr(token, 'is_conditional_colon', False) or
                not self.profile.tagged_colons and state.prev != '?'):
            self._conditional_alternate()
        if token in self.logical_ops:
            if token == '&&' and self.profile.rvalue_refs:
                label_operand = state.prev in ('?', ':') or (state.prev == '=' and state.prev2 != 'operator')
                if self.track_ternary_arms and label_operand:
                    return  # GNU label address at the start of an operand.
                if state.lambda_scan != 'params':   # ``[](T&& t)``: a type
                    state.pending_logical = token
                    state.pending_logical_word = False
                return
            self._logical_operator(token)
        elif token in _EXPRESSION_BREAKERS:
            if self.track_ternary_arms and token in (',', '=') and state.prev == 'operator':
                if self.cpp_operator_names or state.prev2 == '::':
                    return  # The punctuation belongs to the C++ operator name.
                if token == ',' and self.operator_comma_followers:
                    # The next token can distinguish an operator name in a shared header.
                    state.pending_operator_comma = True
                    state.pending += 1
                    return
            state.logical.pop(state.pdepth, None)
        if bracket in {'(', '['}:
            self._open_bracket()
        elif bracket in {')', ']'}:
            self._close_bracket()
            if frames:
                self._pop_expression_frames()
        if state.lambda_scan is not None or token in self.lambda_triggers:
            if self._scan_lambda(token):
                return
        if token == ':' and self.track_ternary_arms and state.prev != '?':
            self._conditional_alternate()
        if frames:
            top = frames[-1]
            if top.kind == 'ternary':
                top = self._top_structure()
            if top is not None and top.phase != BODY and \
                    self._in_head(top, bracket):
                return
            if token == ',':
                self._pop_expression_frames(peer_separator=True, same_brace=self.track_ternary_arms)
        action = self.actions.get(token)
        if action is not None and \
                not getattr(token, 'is_member_name', False):
            action()

    # -- statement boundaries ---------------------------------------------------

    def _new_line(self, line):
        state = self.state
        state.line = line
        if not self.profile.newline_ends_statement or state.pdepth or \
                state.prev == ',':
            return
        if state.frames and not state.frames[-1].closing:
            top = state.frames[-1]
            if top.phase == BODY and not top.braced:
                if top.kind == 'ternary' and self._head_phase(BRACE_HEAD):
                    return
                self._statement_end()

    def _top_structure(self):
        for frame in reversed(self.state.frames):
            if frame.kind != 'ternary':
                return frame
        return None

    def _head_phase(self, *phases):
        top = self._top_structure()
        return top is not None and top.phase in phases

    def _start_ternary(self):
        if self._head_phase(PAREN_HEAD, BRACE_HEAD):
            # The header's structure only adds to nesting once its body begins.
            self._add(len(self.state.frames))
        else:
            self._structural()
        self._push('ternary', BODY)

    def _pop_expression_frames(self, peer_separator=False, same_brace=False):
        """End ternaries at a closing bracket or a separator at their depth."""
        state = self.state
        frames = state.frames
        preserve_middle = peer_separator and self.track_ternary_arms
        while frames and frames[-1].kind == 'ternary':
            frame = frames[-1]
            if same_brace and frame.depth != state.depth:
                break
            if frame.pdepth > state.pdepth or (
                    peer_separator and frame.pdepth == state.pdepth
                    and (not preserve_middle or frame.conditional_alternate)):
                frames.pop()
            else:
                break

    def _pop_ternaries(self, same_statement=False):
        frames = self.state.frames
        while frames and frames[-1].kind == 'ternary':
            if same_statement and not self._at_statement_depth(frames[-1]):
                break
            frames.pop()

    def _at_statement_depth(self, frame):
        state = self.state
        return frame.depth == state.depth and (
            not self.track_ternary_arms or frame.pdepth == state.pdepth)

    def _statement_end(self):
        """Finish the braceless bodies around a statement boundary."""
        self._pop_ternaries(same_statement=self.track_ternary_arms)
        frames = self.state.frames
        for frame in reversed(frames):
            if frame.braced or not self._at_statement_depth(frame) or \
                    frame.phase not in (BODY_PENDING, BODY):
                break
            frame.phase = BODY
            frame.closing = True

    def _block_closed(self):
        """A '}' has just brought the brace depth down to state.depth."""
        state = self.state
        frames = state.frames
        closed_control_body = False
        while frames and frames[-1].depth > state.depth:
            frame = frames[-1]
            if frame.braced and frame.depth == state.depth + 1 and \
                    frame.kind != 'lambda':
                frame.closing = True   # this '}' ends its body
                closed_control_body = True
                break
            frames.pop()               # lived inside the closed block
        if state.pdepth and not (self.track_ternary_arms and closed_control_body):
            return
        index = len(frames) - 1
        while index >= 0 and frames[index].closing:
            index -= 1
        while index >= 0:              # braceless bodies made of this block
            frame = frames[index]
            if (frame.braced or not self._at_statement_depth(frame) or frame.phase != BODY
                    or (self.track_ternary_arms and frame.kind == 'ternary')):
                break
            frame.closing = True
            index -= 1

    def _resolve_closing(self, token):
        """Now that the token after a finished body is known, decide whether
        it continues that structure.  Returns True if the token is consumed."""
        state = self.state
        frames = state.frames
        bound = False
        if getattr(token, 'is_member_name', False):
            pass                        # `o.else`: no continuation
        elif token == 'else':
            bound = self._bind(_IF_LIKE)
        elif token in self.profile.catches or token == 'finally':
            self._bind(('catch',))
            bound = True                # continues the enclosing try statement
        elif token == 'while' and self._bind(('do',)):
            state.do_tail = True
            bound = True
        if bound:
            for frame in frames:
                frame.closing = False
        else:
            while frames and frames[-1].closing:
                frames.pop()
        if bound and token == 'else':
            self._hybrid()
            self._push('else', BODY_PENDING)
            return True
        return False

    def _conditional_alternate(self):
        """Close complete conditionals in the current true arm."""
        state = self.state
        frames = state.frames
        keep = len(frames)
        while keep:
            frame = frames[keep - 1]
            if (frame.kind != 'ternary' or frame.pdepth != state.pdepth
                    or frame.depth != state.depth):
                break
            if not frame.conditional_alternate:
                frame.conditional_alternate = True
                del frames[keep:]
                return
            keep -= 1
        if self.track_ternary_arms:
            # A case label or Objective-C selector can end a false arm.
            del frames[keep:]

    def _bind(self, kinds):
        """Pop the innermost finished frame of the given kinds, and the
        finished frames above it.  Returns False if there is none."""
        frames = self.state.frames
        for index in range(len(frames) - 1, -1, -1):
            if not frames[index].closing:
                return False
            if frames[index].kind in kinds:
                del frames[index:]
                return True
        return False

    def _in_switch_body(self):
        top = self._top_structure()
        return (top is not None and top.kind == 'switch' and
                top.phase == BODY and top.depth == self.state.depth)

    def _push(self, kind, phase):
        state = self.state
        frame = _Frame(kind, phase, depth=state.depth, pdepth=state.pdepth)
        state.frames.append(frame)
        return frame

    def _open_block(self):
        self.state.depth += 1

    def _close_block(self):
        self.state.depth = max(0, self.state.depth - 1)
        self._block_closed()

    def _semicolon(self):
        if self.state.frames and (not self.state.pdepth or self.track_ternary_arms):
            self._statement_end()
