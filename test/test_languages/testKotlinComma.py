import unittest

from .kotlin_helpers import get_kotlin_function_list


class Test_parser_for_Kotlin_token_after_comma(unittest.TestCase):

    def test_lambda_argument_after_a_comma(self):
        result = get_kotlin_function_list('''
fun f() {
    listOf(1, { println(1) })
    if (true) println(1)
}
fun g() {}
        ''')
        self.assertEqual(["f", "g"], [f.name for f in result])
        self.assertEqual([2, 6], [f.start_line for f in result])
        self.assertEqual([5, 6], [f.end_line for f in result])
        self.assertEqual([2, 1], [f.cyclomatic_complexity for f in result])

    def test_when_argument_after_a_comma(self):
        result = get_kotlin_function_list('''
fun label(x: Int) {
    listOf("label", when (x) {
        1 -> "one"
        2 -> "two"
        else -> "many"
    })
}
        ''')
        self.assertEqual(["label"], [f.name for f in result])
        self.assertEqual([3], [f.cyclomatic_complexity for f in result])

    def test_trailing_comma_in_a_when_branch(self):
        result = get_kotlin_function_list('''
fun color(x: Int): Int {
    return when (x) {
        1, 2, -> 1
        else -> 2
    }
}
        ''')
        self.assertEqual(["color"], [f.name for f in result])
        self.assertEqual([2], [f.cyclomatic_complexity for f in result])

    def test_function_after_an_enum_with_a_trailing_comma(self):
        result = get_kotlin_function_list('''
class Counter {
    var first = 0
        private set
    enum class Mode {
        ON,
    }
    var second = 0
        private set
    fun reset() { second = 0 }
}
        ''')
        self.assertIn("reset", [f.name for f in result])

    def test_object_argument_after_a_comma(self):
        result = get_kotlin_function_list('''
fun outer() {
    listOf(0, object {
        val n = listOf(1).get(0)
        fun read() {}
    })
}
        ''')
        self.assertEqual(["read", "outer"], [f.name for f in result])

    def test_anonymous_function_argument_after_a_comma(self):
        result = get_kotlin_function_list('''
fun outer() {
    listOf(0, fun(x: Int) = x)
}
fun after() {}
        ''')
        self.assertEqual([("", 3, 3), ("outer", 2, 4), ("after", 5, 5)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_trailing_comma_in_lambda_parameters(self):
        result = get_kotlin_function_list('''
fun outer() {
    var Sink = {}
    listOf(1).forEach { x, -> Sink = { println(x) } }
    Sink()
}
        ''')
        self.assertEqual([("outer", 33)],
                         [(f.name, f.token_count) for f in result])

    def test_accessor_name_in_a_parameter_list(self):
        result = get_kotlin_function_list('''
class Toggle(name: String, set: Boolean) : Flag(name, set) {
    fun flip(): Boolean {
        return !isSet
    }
}

class Entry(val key: String, val set: Boolean) {
    fun label(): String {
        return key
    }
}
        ''')
        self.assertEqual(["flip", "label"], [f.name for f in result])

    def test_annotated_type_argument_keeps_callback_open(self):
        source = '''\
@Target(AnnotationTarget.TYPE) annotation class Mark
@Target(AnnotationTarget.TYPE) annotation class Generic<T>
fun <K, V> entry(key: K, value: V) = Pair(key, value)

fun annotatedCallback(flag: Boolean) = Pair(
    fun() = entry<ANNOTATED_TYPE,
        Int>("x", if (flag) 3 else 4),
    if (flag) 1 else 2,
)
        '''
        types = (
            '@[Mark] String',
            '@Generic<List<String>>() String',
            '@Generic<String?>() String',
            '@Generic<String?>() (String)??',
        )

        for annotated_type in types:
            with self.subTest(annotated_type=annotated_type):
                result = get_kotlin_function_list(source.replace('ANNOTATED_TYPE', annotated_type))

                self.assertEqual(
                    [('entry', 3, 3, 1), ('', 6, 7, 2), ('annotatedCallback', 5, 9, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result],
                )

    def test_comparison_after_nullable_cast_ends_before_comma(self):
        source = '''\
@Target(AnnotationTarget.TYPE) annotation class Generic<T>
class Box(val value: Int)
operator fun Box?.compareTo(other: Box) = (this?.value ?: 0).compareTo(other.value)
private val boundary = Box(8)

fun nullableCast(n: Int, flag: Boolean) = Pair(
    fun(value: Any?) = value as @Generic<String?>() CAST_TYPE < boundary,
    n > (if (flag) 1 else 2),
)
        '''

        for cast_type in ('(Box)?', '(Box)??', '((Box)?)?', 'Box?'):
            with self.subTest(cast_type=cast_type):
                result = get_kotlin_function_list(source.replace('CAST_TYPE', cast_type))

                self.assertEqual(
                    [('', 7, 7, 1), ('nullableCast', 6, 9, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[-2:]],
                )

    def test_comparison_after_generic_cast_ends_before_comma(self):
        source = '''\
class Box<T>(val value: Int)
operator fun Box<Int>?.compareTo(other: Box<Int>) = (this?.value ?: 0).compareTo(other.value)
private val boundary = Box<Int>(8)

fun genericCast(n: Int, flag: Boolean) = Pair(
    fun(value: Any?) = value as CAST_TYPE < boundary,
    n > (if (flag) 1 else 2),
)
        '''

        for cast_type in ('Box<Int>', 'Box<Int>?'):
            with self.subTest(cast_type=cast_type):
                result = get_kotlin_function_list(source.replace('CAST_TYPE', cast_type))

                self.assertEqual(
                    [('', 6, 6, 1), ('genericCast', 5, 8, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[-2:]],
                )

    def test_comparison_after_qualified_generic_cast_ends_before_comma(self):
        source = '''\
@Target(AnnotationTarget.TYPE) annotation class Mark<T>
@Target(AnnotationTarget.TYPE) annotation class Guard(val enabled: Boolean)
class Outer<T> {
    inner class Inner<U>(val value: Int)
}
private val boundary = Outer<Int>().Inner<String>(8)
operator fun Outer<Int>.Inner<String>?.compareTo(other: Outer<Int>.Inner<String>) =
    (this?.value ?: 0).compareTo(other.value)

fun qualifiedCast(n: Int, flag: Boolean) = Pair(
    fun(value: Any?) = value as CAST_TYPE < boundary,
    n > (if (flag) 1 else 2),
)
        '''
        cast_types = (
            'Outer<Int>.Inner<String>',
            'Outer<Int>.Inner<String>?',
            '@Mark<Int>() Outer<Int>.Inner<String>?',
            'Outer<@Guard(1 > 0) Int>.Inner<String>?',
            'Outer<@Guard((1 < 2)) Int>.Inner<String>?',
        )

        for cast_type in cast_types:
            with self.subTest(cast_type=cast_type):
                result = get_kotlin_function_list(source.replace('CAST_TYPE', cast_type))

                self.assertEqual(
                    [('', 11, 11, 1), ('qualifiedCast', 10, 13, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[-2:]],
                )

    def test_comparison_in_nested_annotation_does_not_close_callback(self):
        source = '''\
@Target(AnnotationTarget.TYPE) annotation class Guard(val enabled: Boolean)
@Target(AnnotationTarget.TYPE) annotation class Wrapper<T>
class Duo<T, U> { inner class Inner<V>(val value: Int) }
private val duo = Duo<String, Int>()
private val large = duo.Inner<String>(8)
private val small = duo.Inner<String>(1)
operator fun Duo<String, Int>.Inner<String>?.compareTo(other: Duo<String, Int>.Inner<String>) =
    (this?.value ?: 0).compareTo(other.value)

fun comparison(flag: Boolean) = Pair(
    fun(value: Any?) = value as Duo<String,
        @Wrapper<@Guard(CONDITION) String>() Int>.Inner<String>? < (if (flag) large else small),
    if (flag) 1 else 2,
)
        '''

        for condition in ('1 > 0', '(1 < 2)'):
            with self.subTest(condition=condition):
                result = get_kotlin_function_list(source.replace('CONDITION', condition))

                self.assertEqual(
                    [('', 11, 12, 2), ('comparison', 10, 14, 2)],
                    [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[-2:]],
                )
