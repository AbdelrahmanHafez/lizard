import unittest

from lizard import FileAnalyzer, get_extensions
from .kotlin_helpers import get_kotlin_function_list


class TestKotlinExpressionScopes(unittest.TestCase):

    def test_trailing_lambda_keeps_its_local_function(self):
        source = '''\
fun sum(flag: Boolean): Int = run<Int>
{
    fun pick() = if (flag) 1 else 2
    pick()
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('pick', 3, 3, 2), ('sum', 1, 5, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_braced_if_branches_keep_separate_anonymous_functions(self):
        source = '''\
fun select(flag: Boolean): () -> Int =
    if (flag) {
        fun() = 3
    } else {
        fun() = 4
    }
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 3, 3, 1), ('', 5, 5, 1), ('select', 1, 6, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_following_lambda_stays_outside_completed_local_function(self):
        source = '''\
fun select(flag: Boolean, value: Any): () -> Int = run {{
    fun read() = {expression}
    {{ if (flag) 1 else 0 }}
}}
        '''

        for expression in ('value as List<String?>', 'value as (() -> Int)', '4'):
            with self.subTest(expression=expression):
                result = get_kotlin_function_list(source.format(expression=expression))

                self.assertEqual([('read', 2, 2, 1), ('select', 1, 4, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_trailing_lambda_stays_in_local_generic_call(self):
        source = '''\
fun select(flag: Boolean): Int = run {
    fun read() = run<Int>
        { if (flag) 1 else 0 }
    read()
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('read', 2, 3, 2), ('select', 1, 5, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_succeeding_call_or_loop_stays_in_enclosing_function(self):
        source = '''\
fun <T> pass(value: T): T = value
fun select(flag: Boolean): Int = run {{
    fun local() = 1
    {statement}
    local()
}}
        '''

        statements = (
            'pass<Int>(if (flag) local() else 2)',
            'run { if (flag) local() else 2 }',
            'kotlin.run { if (flag) local() else 2 }',
            'next@ { if (flag) return@next local() else 2 }',
            'while (flag) break',
        )
        for statement in statements:
            with self.subTest(statement=statement):
                result = get_kotlin_function_list(source.format(statement=statement))

                self.assertEqual([('pass', 1, 1, 1), ('local', 3, 3, 1), ('select', 2, 6, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_nested_block_keeps_succeeding_call_in_enclosing_function(self):
        source = '''\
fun pass(value: Int): Int = value
fun select(flag: Boolean): Int = run {
    if (flag) {
        fun local() = if (flag) 1 else 2
        pass(if (flag) local() else 0)
    } else {
        3
    }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('pass', 1, 1, 1), ('local', 4, 4, 2), ('select', 2, 9, 3)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_local_function_keeps_call_with_its_annotation(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark
fun select(): Int = run {
    fun local() =
        @Mark
        run { 1 }
    local()
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('local', 5, 7, 1), ('select', 4, 9, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_cast_in_ordinary_block_ends_before_next_lambda(self):
        source = '''\
fun register(value: Any) {
    fun snapshot() = value as List<String?>
    { if (snapshot().isEmpty()) println(value) }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('snapshot', 2, 2, 1), ('register', 1, 4, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_expression_ends_before_next_annotated_function(self):
        source = '''\
fun sum(values: List<Int>) = values.fold(0)
    @Suppress("UNUSED_PARAMETER") { total, value -> total + value }

@Deprecated("Use sum")
fun prior(values: List<Int>) = values.sum()
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('sum', 1, 2), ('prior', 5, 5)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_expression_members_end_before_modifiers_and_companion_object(self):
        source = '''\
open class Counter(private val value: Int?) {
    open val count: Int get() = value!!
    open fun twice() = count * 2
    companion object {
        fun empty() = Counter(0)
    }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('get', 2, 2), ('twice', 3, 3), ('empty', 5, 5)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_expression_body_does_not_carry_depth_into_next_function(self):
        source = '''\
fun first(flag: Boolean) = if (flag) 1 else 2
fun second(flag: Boolean) = if (flag) 3 else 4
fun third(flag: Boolean) = if (flag) 5 else 6
        '''

        for extensions in (['NS', 'ND'], ['ND', 'NS']):
            with self.subTest(extensions=extensions):
                result = FileAnalyzer(get_extensions(extensions)).analyze_source_code('scopes.kt', source)

                self.assertEqual([('first', 1, 1), ('second', 1, 1), ('third', 1, 1)],
                                 [(f.name, f.max_nested_structures, f.max_nesting_depth) for f in result.function_list])

    def test_this_call_keeps_its_trailing_lambda_in_local_function(self):
        source = '''\
class Callable {
    operator fun invoke(block: () -> Int) = block()
    fun select(flag: Boolean): Int {
        fun local() = this()
            { if (flag) 1 else 2 }
        return local()
    }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('invoke', 2, 2, 1), ('local', 4, 5, 2), ('select', 3, 7, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_annotated_cast_ends_before_next_statement(self):
        source = '''\
@Target(AnnotationTarget.TYPE)
annotation class Mark(val value: Int)
fun select(flag: Boolean, value: Any): Int = run {{
    fun local() = value as
        @Mark(1)
        {target}
    if (flag) local().hashCode() else 0
}}
        '''

        for target in ('List<String>', 'List<String?>', 'List<@Mark(2) String>', 'String?'):
            with self.subTest(target=target):
                result = get_kotlin_function_list(source.format(target=target))

                self.assertEqual([('local', 4, 6, 1), ('select', 3, 8, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_expression_body_ends_before_type_alias(self):
        source = '''\
fun count() = 0
private typealias Count = Int
fun next(): Count = count() + 1
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('count', 1, 1), ('next', 3, 3)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_getter_ends_before_annotated_setter(self):
        source = '''\
@Target(AnnotationTarget.PROPERTY_SETTER)
annotation class Traced
class Counter {
    var count = 0
        get() = field
        @Traced
        set(value) { field = value }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('get', 5, 5), ('set', 7, 7)],
                         [(f.name, f.start_line, f.end_line) for f in result])
