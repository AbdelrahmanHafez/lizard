import unittest

from .kotlin_helpers import get_kotlin_function_list


class TestKotlinAnonymousBranches(unittest.TestCase):

    def test_anonymous_if_branch_ends_before_enclosing_else(self):
        source = '''\
fun select(strict: Boolean): (Int) -> Boolean =
    if (strict) fun(n: Int) = n > 0 else
        fun(n: Int) = n >= 0
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 3, 3, 1), ('select', 1, 3, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_if_branch_keeps_its_own_else(self):
        source = '''\
fun pick(strict: Boolean, reverse: Boolean): (Int) -> Int =
    if (strict) fun(n: Int) = if (reverse) -n else n
    else fun(n: Int) = n + 1
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 2), ('', 3, 3, 1), ('pick', 1, 3, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_conditional_in_block_keeps_branch_functions_separate(self):
        source = '''\
fun returned(flag: Boolean): () -> Int {
    return if (flag) fun() = 1 else fun() =
        2
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 2, 3, 1), ('returned', 1, 4, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_ends_before_next_arm(self):
        source = '''\
fun select(flag: Boolean) = when (flag) {
    true -> fun() = 1
    else -> fun() = 2
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 3, 3, 1), ('select', 1, 4, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_ends_before_next_condition_list(self):
        source = '''\
fun select(choice: Int, flag: Boolean): () -> Int = when (choice) {
    1 -> if (flag) fun() = 3
         else fun() = 4
    2,
    3 -> fun() = 5
    else -> fun() = 6
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 3, 3, 1), ('', 5, 5, 1), ('', 6, 6, 1),
                          ('select', 1, 7, 4)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])
