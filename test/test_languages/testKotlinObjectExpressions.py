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
