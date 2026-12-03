import unittest

from .kotlin_helpers import get_kotlin_function_list


class TestKotlinReturnedFunctionBoundaries(unittest.TestCase):

    def test_returned_value_stops_before_annotated_successor(self):
        source = '''\
@Target(AnnotationTarget.FUNCTION) annotation class Marker
fun factory() = fun() = 1
@Marker
private fun after() = 2
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2), ('factory', 2, 2), ('after', 4, 4)],
                         [(f.name, f.start_line, f.end_line) for f in result])

    def test_returned_value_stops_before_caller_while(self):
        source = '''\
fun caller(flag: Boolean): Int {
    fun local() = fun() = 3
    while (flag) return local()()
    return 2
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('local', 2, 2, 1), ('caller', 1, 5, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_keeps_do_while_condition(self):
        source = '''\
fun factory(flag: Boolean): () -> Unit = fun() = if (flag) do {
    println("ready")
}
while (false) else Unit
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 4, 3), ('factory', 4, 1)],
                         [(f.name, f.end_line, f.cyclomatic_complexity) for f in result])
