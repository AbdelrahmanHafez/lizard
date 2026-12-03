import unittest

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
