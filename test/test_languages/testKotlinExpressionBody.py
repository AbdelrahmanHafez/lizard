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

    def test_expression_callbacks_leave_the_following_argument_in_the_caller(self):
        result = get_kotlin_function_list('''\
private const val LIMIT = 4
fun compare(flag: Boolean) {
    Pair(fun(n: Int) = n < LIMIT, if (flag) 1 else 0)
}

fun handlers(flag: Boolean) = Pair(
    fun() = emptyMap<String, (Int) -> Int>(),
    if (flag) 1 else 0,
)

fun after() { }
        ''')

        rows = [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result]

        self.assertEqual(
            [('', 3, 3, 1), ('compare', 2, 4, 2),
             ('', 7, 7, 1), ('handlers', 6, 9, 2), ('after', 11, 11, 1)],
            rows,
        )

    def test_callback_comma_before_call_or_index_comparisons(self):
        result = get_kotlin_function_list('''\
private const val LIMIT = 4
fun callArgument(n: Int, flag: Boolean) = Pair(
    fun(value: Int) = value < LIMIT,
    kotlin.math.abs(n) > (if (flag) 1 else 0),
)
fun indexArgument(limits: IntArray, flag: Boolean) {
    Pair(fun(value: Int) = value < LIMIT,
         limits[0] > (if (flag) 1 else 0))
}
fun after() { }
        ''')

        self.assertEqual(
            [('', 3, 3, 1), ('callArgument', 2, 5, 2),
             ('', 7, 7, 1), ('indexArgument', 6, 9, 2), ('after', 10, 10, 1)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_callbacks_keep_type_commas_and_return_closing_delimiters(self):
        result = get_kotlin_function_list('''\
@Target(AnnotationTarget.TYPE) private annotation class Marker
fun handlers(value: Any, flag: Boolean) = Triple(
    fun() = emptyMap<String,
        Map<Int, @Marker (Int, Int) -> Int>>(),
    (fun() = value as Map<String, (Int) -> Int>),
    if (flag) 1 else 0,
)
fun lookup(callbacks: Map<(Int) -> Boolean, Int>) =
    callbacks[fun(n: Int) = n < 4]
fun after() { }
        ''')

        self.assertEqual(
            [('', 3, 4, 1), ('', 5, 5, 1), ('handlers', 2, 7, 2),
             ('', 9, 9, 1), ('lookup', 8, 9, 1), ('after', 10, 10, 1)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_definitely_non_null_cast_keeps_the_correct_if_owner(self):
        source = '''\
infix fun List<*>.combine(other: Int): Int = size + other

fun <T> nonNullCast(input: Any, flag: Boolean): Int {
    fun local() = input as List<T & Any> combine
        if (flag) 2 else 3
    if (flag) return local()
    return 0
}

fun <T> nonNullCastFinished(input: Any, flag: Boolean): Int {
    fun local() = input as List<T & Any>
    if (flag) return local().size
    return 0
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('combine', 1, 1, 1), ('local', 4, 5, 2), ('nonNullCast', 3, 8, 2),
             ('local', 11, 11, 1), ('nonNullCastFinished', 10, 14, 2)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_callback_comparison_after_parenthesized_cast_ends_before_comma(self):
        source = '''\
private const val boundary = 8

fun castComparison(n: Int, flag: Boolean) = Pair(
    fun(value: Int) = value as (Int) < boundary,
    n > (if (flag) 1 else 2),
)
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('', 4, 4, 1), ('castComparison', 3, 6, 2)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_callback_comparison_after_annotated_cast_ends_before_comma(self):
        source = '''\
@Target(AnnotationTarget.TYPE) annotation class Mark
@Target(AnnotationTarget.TYPE) annotation class Label(val name: String)
@Target(AnnotationTarget.TYPE) annotation class Generic<T>
private const val boundary = 8

fun annotatedCast(n: Int, flag: Boolean) = Pair(
    fun(value: Any) = value as TYPE_ANNOTATION (Int) < boundary,
    n > (if (flag) 1 else 2),
)
        '''

        annotations = (
            '@Mark() @Label(("limit"))',
            '@[Mark Label("limit")]',
            '@Generic<List<String>>()',
            '@Generic<String?>()',
        )
        for annotation in annotations:
            with self.subTest(annotation=annotation):
                result = get_kotlin_function_list(source.replace('TYPE_ANNOTATION', annotation))

                self.assertEqual(
                    [('', 7, 7, 1), ('annotatedCast', 6, 9, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
                )

    def test_explicit_semicolon_ends_expression_body(self):
        result = get_kotlin_function_list('fun first() = 1; fun second() = 2')

        self.assertEqual([('first', 6), ('second', 6)], [(f.name, f.token_count) for f in result])
