import unittest

from .kotlin_helpers import get_kotlin_function_list


class Test_parser_for_Kotlin_expression_body(unittest.TestCase):

    def test_braced_and_expression_body_functions_are_both_reported(self):
        result = get_kotlin_function_list('''
            fun braced(x: Int): Int {
                if (x > 0) {
                    return x
                }
                return -x
            }
            fun exprBody(x: Int) = if (x > 0) x else -x
            fun exprBodyTyped(x: Int): Int = x + 1
        ''')
        self.assertEqual(["braced", "exprBody", "exprBodyTyped"],
                         [f.name for f in result])
        self.assertEqual([1, 1, 1], [f.parameter_count for f in result])
        self.assertEqual([2, 2, 1],
                         [f.cyclomatic_complexity for f in result])

    def test_expression_body_then_braced_function(self):
        result = get_kotlin_function_list('''
            fun exprBody(x: Int) = x + 1
            fun braced() { }
        ''')
        self.assertEqual(["exprBody", "braced"], [f.name for f in result])

    def test_expression_body_when_complexity(self):
        result = get_kotlin_function_list('''
            fun exprBody(x: Int) = when (x) {
                0, 1 -> 1
                else -> 2
            }
        ''')
        self.assertEqual(1, len(result))
        self.assertEqual("exprBody", result[0].name)
        self.assertEqual(2, result[0].cyclomatic_complexity)

    def test_expression_body_class_reference_is_not_a_new_function(self):
        result = get_kotlin_function_list('''
            fun exprBody() = Foo::class
            fun after() { }
        ''')
        self.assertEqual(["exprBody", "after"], [f.name for f in result])

    def test_local_infix_and_type_boundaries(self):
        result = get_kotlin_function_list('''\
infix fun Int.`^`(other: Int): Int = xor(other)
infix fun List<*>.combine(other: Int): Int = size + other

fun genericInfix(input: Any, ready: Boolean): Int {
    fun local() = input as List<*> combine
        if (ready) 2 else 3
    if (ready) return local() else return 0
}

fun postfixInfix(input: List<Int?>, ready: Boolean): Int {
    fun local() = input[0]!! `^`
        if (ready) 2 else 3
    if (ready) return local() else return 0
}

fun typedTail(input: Any, ready: Boolean): Boolean {
    fun local() = input is List<*>
    if (ready) return false
    return local()
}
        ''')

        rows = [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[2:]]

        self.assertEqual(
            [('local', 5, 6, 2), ('genericInfix', 4, 8, 2),
             ('local', 11, 12, 2), ('postfixInfix', 10, 14, 2),
             ('local', 17, 17, 1), ('typedTail', 16, 20, 2)],
            rows,
        )

    def test_local_prefix_and_comparison_keep_their_branches(self):
        result = get_kotlin_function_list('''\
infix fun Boolean.matches(other: Boolean): Boolean = this == other

fun prefixInfix(ready: Boolean): Boolean {
    fun prefixLocal() = true matches !!
        if (ready) true else false
    if (ready) return prefixLocal()
    return false
}

fun comparisonAfterCast(input: Any, n: Int, ready: Boolean): Boolean {
    fun comparisonLocal() = input as (Int) < 0 == n >
        if (ready) 8 else 9
    if (ready) return comparisonLocal()
    return false
}
        ''')

        rows = [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result]

        self.assertEqual(
            [('matches', 1, 1, 1), ('prefixLocal', 4, 5, 2), ('prefixInfix', 3, 8, 2),
             ('comparisonLocal', 11, 12, 2), ('comparisonAfterCast', 10, 15, 2)],
            rows,
        )
