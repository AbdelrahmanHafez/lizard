import unittest

from .kotlin_helpers import get_kotlin_function_list


class TestKotlinExpressionBoundaries(unittest.TestCase):

    def test_following_branch_is_outside_an_annotated_expression_body(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark(val value: Int)
fun select(flag: Boolean): Int = run {{
    fun local() = {expression}
    if (flag) local() else 0
}}
        '''
        expressions = (
            'if (flag)\n        @Mark(1) 1\n    else\n        @Mark(2) 2',
            '\n        @Mark(1)\n        if (flag) 1 else 2',
        )
        for expression, end in zip(expressions, (8, 7)):
            with self.subTest(expression=expression):
                result = get_kotlin_function_list(source.format(expression=expression))

                self.assertEqual([('local', 5, end, 2), ('select', 4, end + 2, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_accessor_expression_ends_before_bare_sibling_signature(self):
        source = '''\
fun read(block: () -> Int) = block()
fun write(block: () -> Unit) = block()
class Counter {
    var count = 0
        get() = read()
            readValue@ { if (field == 0) return@readValue 1 else field }
        set(value) { field = value }

    var other = 0
        set(value) = write()
            writeValue@ { if (value == 0) return@writeValue else field = value }
        get() = field
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('get', 5, 6, 2), ('set', 7, 7, 1), ('set', 10, 11, 2), ('get', 12, 12, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[2:]])

    def test_annotated_negation_keeps_its_if_operand(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark(val value: Int)
fun select(flag: Boolean): Boolean = run {
    fun local() = @Mark(1) ! !
        if (flag) true else false
    local()
}
fun asserted(flag: Boolean?): Int = run {
    fun local() = @Mark(1) (flag)!!
    if (local()) 1 else 0
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('local', 5, 6, 2), ('select', 4, 8, 1), ('local', 10, 10, 1), ('asserted', 9, 12, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_annotated_calls_remain_operands_of_the_enclosing_accessor(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark(val value: Int)
fun set(input: Int, block: () -> Int): Int = input + block()
fun get(block: () -> Int): Int = block()
class Counter(private val enabled: Boolean) {
    var count = 0
        get() = if (enabled)
            @Mark(1)
            set(10) { if (field == 0) 4 else 5 }
        else 6
        set(value) { field = value }
    var other = 0
        set(value) = if (enabled) @Mark(1) /* comment
        */ get() { if (value == 0) 4 else 5 }.let { field = it }
        else Unit
        get() = field
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('get', 8, 11, 3), ('set', 12, 12, 1), ('set', 14, 16, 3), ('get', 17, 17, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result[2:]])
