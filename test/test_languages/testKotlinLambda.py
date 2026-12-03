import unittest

from .kotlin_helpers import get_kotlin_function_list


class Test_parser_for_Kotlin_lambda(unittest.TestCase):

    def test_lambda_with_named_parameter_is_part_of_its_function(self):
        result = get_kotlin_function_list('''
fun f(xs: List<Int>): Int {
    return xs.map { x -> x + 1 }.size
}

fun g(): Int {
    return 1
}
        ''')
        self.assertEqual(["f", "g"], [f.name for f in result])
        self.assertEqual([2, 6], [f.start_line for f in result])
        self.assertEqual([4, 8], [f.end_line for f in result])

    def test_multiline_lambda_with_named_parameter(self):
        result = get_kotlin_function_list('''
fun f(xs: List<Int>): Int {
    val ys = xs.map { x -> x + 1 }
    return ys.size
}

fun g(xs: List<Int>): Int {
    xs.forEach { x ->
        if (x > 0) println(x)
    }
    return 1
}
        ''')
        self.assertEqual(["f", "g"], [f.name for f in result])
        self.assertEqual([1, 2], [f.cyclomatic_complexity for f in result])

    def test_lambda_parameter_forms(self):
        result = get_kotlin_function_list('''
fun pairs(m: Map<String, Int>) = m.forEach { (k, v) -> println(k + v) }
fun sum(xs: List<Int>): Int {
    return xs.fold(0) { acc, x -> acc + x }
}
fun typed(xs: List<Int>) {
    xs.forEach { x: Int -> println(x) }
}
fun ignored(xs: List<Int>) {
    xs.forEachIndexed { _, x -> println(x) }
}
fun nested(xss: List<List<Int>>) {
    xss.forEach { xs -> xs.forEach { x -> if (x > 0) println(x) } }
}
        ''')
        self.assertEqual(["pairs", "sum", "typed", "ignored", "nested"],
                         [f.name for f in result])
        self.assertEqual([1, 1, 1, 1, 2],
                         [f.cyclomatic_complexity for f in result])

    def test_when_inside_lambda_counts_in_its_function(self):
        result = get_kotlin_function_list('''
fun describe(xs: List<Any>): List<String> {
    return xs.map { x ->
        when (x) {
            1 -> "one"
            is String -> "text"
            else -> "other"
        }
    }
}
fun after() { }
        ''')
        self.assertEqual(["describe", "after"], [f.name for f in result])
        self.assertEqual(3, result[0].cyclomatic_complexity)

    def test_property_lambda_with_parameter_is_not_a_function(self):
        result = get_kotlin_function_list('''
val inc = { x: Int -> x + 1 }

fun g(): Int {
    return 1
}
        ''')
        self.assertEqual(["g"], [f.name for f in result])

    def test_typed_lambda_property_in_a_function_is_anonymous(self):
        result = get_kotlin_function_list('''
fun f(): Int {
    val handler: (Int) -> Unit = { x -> println(x) }
    return 1
}
        ''')
        self.assertEqual(["(anonymous)", "f"], [f.name for f in result])

    def test_function_type_without_lambda_does_not_start_a_function(self):
        result = get_kotlin_function_list('''
typealias Listener = (Int) -> Unit
data class Item(val onClick: () -> Unit)
fun register(): Int {
    val listeners: Map<String, (Int) -> Unit> = mutableMapOf()
    return listeners.size
}
fun g() { }
        ''')
        self.assertEqual(["register", "g"], [f.name for f in result])

    def test_semicolon_ends_callback_before_when_else(self):
        source = '''\
fun chooseCallbacks(flag: Boolean): () -> Int = when (flag) {
    true -> fun() = 1;
    else -> fun() = 2
}

fun mixedCallbacks(flag: Boolean): () -> Int = when (flag) {
    true -> fun() = if (flag) 1; else 2;
    else /* branch arrow */ -> fun() = 3
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('', 2, 2, 1, 5), ('', 3, 3, 1, 5), ('chooseCallbacks', 1, 4, 2, 26),
             ('', 7, 7, 2, 12), ('', 8, 8, 1, 5), ('mixedCallbacks', 6, 9, 2, 26)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity, f.token_count) for f in result],
        )

    def test_expression_body_returning_anonymous_function(self):
        source = '''\
fun expression(flag: Boolean): () -> Int = fun() =
    if (flag) 1 else 2
fun braced(flag: Boolean): () -> Int = fun(): Int {
    return if (flag) 1 else 2
}
fun after() = 3
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('', 1, 2, 2), ('expression', 1, 2, 1), ('', 3, 5, 2),
             ('braced', 3, 5, 1), ('after', 6, 6, 1)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_returned_anonymous_functions_at_end_of_file(self):
        result = get_kotlin_function_list('fun factory() = fun() = fun() = 1')

        self.assertEqual([('', 1, 1), ('', 1, 1), ('factory', 1, 1)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_returned_anonymous_function_ends_before_caller_if(self):
        source = '''\
fun caller(flag: Boolean): Int {
    fun factory() = fun() = 1
    if (flag) return factory()()
    return 2
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('', 2, 2, 1), ('factory', 2, 2, 1), ('caller', 1, 5, 2)],
            [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
        )

    def test_returned_anonymous_function_ends_before_modified_declaration(self):
        result = get_kotlin_function_list('fun factory() = fun() = 1\nprivate fun after() = 2')

        self.assertEqual([('', 1, 1), ('factory', 1, 1), ('after', 2, 2)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_getter_returning_anonymous_function_ends_before_setter(self):
        source = '''\
var handler: () -> Int
    get() = fun() = 1
    set(value) { value() }
fun after() = 3
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2), ('get', 2, 2), ('set', 3, 3), ('after', 4, 4)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_returned_anonymous_function_keeps_continued_set_call(self):
        source = '''\
class Registry { fun set(value: Int) = value }
private val registry = Registry()

var handler: () -> Int
    get() = fun() = registry.
        set(1)
    set(value) { value() }
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('set', 1, 1), ('', 5, 6), ('get', 5, 6), ('set', 7, 7)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_returned_anonymous_function_keeps_set_call_in_if_branch(self):
        source = '''\
private fun set(value: Int) = value
val handler: (Boolean) -> Int
    get() = fun(flag: Boolean) = if (flag)
        set(1)
    else 0
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('set', 1, 1, 1), ('', 3, 5, 2), ('get', 3, 5, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_anonymous_function_keeps_set_as_cast_type(self):
        source = '''\
class set(val value: Int)
private val item: Any = set(1)
val handler: () -> set
    get() = fun() = item as
        set
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 4, 5), ('get', 4, 5)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_completed_anonymous_function_keeps_getter_before_setter(self):
        source = '''\
private val item: Any = listOf(1)
private fun itemOrNull(): Int? = 1
var cast: () -> List<*>
    get() = fun() = item as List<*>
    set(value) { value() }
var assertion: () -> Int
    get() = fun() = itemOrNull()!!
    set(value) { value() }
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual(
            [('itemOrNull', 2, 2), ('', 4, 4), ('get', 4, 4), ('set', 5, 5),
             ('', 7, 7), ('get', 7, 7), ('set', 8, 8)],
            [(f.name, f.start_line, f.end_line) for f in result],
        )
