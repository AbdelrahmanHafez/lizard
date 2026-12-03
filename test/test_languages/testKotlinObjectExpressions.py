import unittest

from .kotlin_helpers import get_kotlin_function_list


class TestKotlinObjectExpressions(unittest.TestCase):

    def test_returned_object_members_own_their_decisions(self):
        source = '''\
open class Base(val offset: Int)
interface Handler { fun accepts(input: Int): Boolean }

fun makeHandler(): Handler = object : Base(1), Handler
{
    override fun accepts(input: Int) = if (input > offset) true else false
}
private fun after() = false
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('accepts', 6, 6, 2), ('makeHandler', 4, 7, 1), ('after', 8, 8, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_object_argument_members_own_their_decisions(self):
        source = '''\
interface Handler { fun accepts(input: Int): Boolean }
fun keep(handler: Handler): Handler = handler
fun nestedFactory() = keep(object : Handler {
    fun nonnegative(input: Int) = input >= 0
    override fun accepts(input: Int): Boolean {
        return if (nonnegative(input)) true else false
    }
})
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('keep', 2, 2, 1), ('nonnegative', 4, 4, 1), ('accepts', 5, 7, 2),
                          ('nestedFactory', 3, 8, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_anonymous_function_keeps_both_object_supertypes(self):
        source = '''\
interface Handler { fun accepts(input: Int): Boolean }
open class Container(val delegate: Handler)
fun callback(): () -> Handler = fun(): Handler = object : Container(
    object : Handler {
        override fun accepts(input: Int) = input >= 0
    }
), Handler {
    override fun accepts(input: Int) = delegate.accepts(input)
}
fun after() = false
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('accepts', 5, 5), ('accepts', 8, 8), ('', 3, 9), ('callback', 3, 9), ('after', 10, 10)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_initializer_does_not_extend_previous_object_method(self):
        source = '''\
interface Value { fun value(): Int }
fun factory(flag: Boolean): Value = object : Value {
    override fun value() = 0
    init {
        check(if (flag) value() == 0 else true)
    }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('value', 3, 3, 1), ('factory', 2, 7, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_if_delegate_keeps_object_methods_in_the_object(self):
        source = '''\
interface Value { fun value(): Int }
fun choose(simple: Value, other: Value, flag: Boolean): Value = object : Value by if (flag) {
    simple
} else {
    other
} {
    override fun value() = if (flag) 2 else 1
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('value', 7, 7, 2), ('choose', 2, 8, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_try_delegate_keeps_object_methods_in_the_object(self):
        source = '''\
interface Value { fun value(): Int }
fun wrap(make: () -> Value, backup: Value, flag: Boolean): Value = object : Value by try {
    make()
} catch (error: IllegalArgumentException) {
    backup
} catch (error: RuntimeException) {
    backup
} finally {
    check(true)
} {
    override fun value() = if (flag) 2 else 1
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('value', 11, 11, 2), ('wrap', 2, 12, 3)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_object_ends_before_next_named_object(self):
        source = '''\
interface Value { fun value(): Int }
fun factory(flag: Boolean): Value = object : Value {
    override fun value() = if (flag) 0 else 1
}
private object Other {
    fun value(flag: Boolean) = if (flag) 2 else 3
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('value', 3, 3, 2), ('factory', 2, 4, 1), ('value', 6, 6, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_delegate_names_do_not_take_the_object_body(self):
        source = '''\
interface Value { fun value(flag: Boolean): Int }
private fun Value.catch(): Value = this
fun viaCatch(value: Value): Value = object : Value by value.catch() {
    override fun value(flag: Boolean) = if (flag) 2 else 1
}
fun viaFinally(finally: Value): Value = object : Value by finally {
    override fun value(flag: Boolean) = if (flag) 4 else 3
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('catch', 2, 2, 1), ('value', 4, 4, 2), ('viaCatch', 3, 5, 1),
                          ('value', 7, 7, 2), ('viaFinally', 6, 8, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])
