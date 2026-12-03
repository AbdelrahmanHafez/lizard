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

    def test_returned_value_stops_before_property_with_use_site_annotation(self):
        source = '''\
@Target(AnnotationTarget.PROPERTY_GETTER) annotation class Marker
fun factory() = fun() = 1
@get:Marker
val tag = 2
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2), ('factory', 2, 2)],
                         [(f.name, f.start_line, f.end_line) for f in result])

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

    def test_returned_value_keeps_while_in_loop_body(self):
        source = '''\
fun makeCallback(flag: Boolean): () -> Unit = fun() = if (flag) while (false)
    while (false) println("body")
else Unit
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 3, 4), ('makeCallback', 3, 1)],
                         [(f.name, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_keeps_annotated_calls_inside_loops(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark
fun set(value: Int) {{ println(value) }}
var callback: () -> Unit = {{}}
    get() = fun() = if (true) {loop_start}
        @Mark set(4)
    {loop_end} else Unit
    set(value) {{ field = value }}
        '''

        for loop_start, loop_end in [('while (false)', ''), ('do', 'while (false)')]:
            with self.subTest(loop=loop_start):
                result = get_kotlin_function_list(source.format(loop_start=loop_start, loop_end=loop_end))

                self.assertEqual([('', 6, 8, 3), ('get', 6, 8, 1), ('set', 9, 9, 1)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity)
                                  for f in result if f.start_line >= 6])

    def test_returned_value_stops_before_annotated_setter(self):
        source = '''\
@Target(AnnotationTarget.PROPERTY_SETTER) annotation class Access
var callback: () -> Int
    get() = fun() = 7
    @Access{separator}set(value) {{ println(value()) }}
        '''

        for separator, setter_line in [(' ', 4), ('\n    ', 5)]:
            with self.subTest(setter_line=setter_line):
                result = get_kotlin_function_list(source.format(separator=separator))

                self.assertEqual([('', 3, 3), ('get', 3, 3), ('set', setter_line, setter_line)],
                                 [(f.name, f.start_line, f.end_line) for f in result])

    def test_returned_value_keeps_loop_body_after_annotations(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark(val label: String)
fun set(value: Int) { println(value) }
var callback: () -> Unit = {}
    get() = fun() = if (true) while (false)
        @Mark("body")
        set(2)
    else Unit
    set(value) { field = value }
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 6, 9, 3), ('get', 6, 9, 1), ('set', 10, 10, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity)
                          for f in result if f.start_line >= 6])

    def test_returned_value_keeps_annotated_anonymous_loop_operand(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark
fun callback(flag: Boolean): () -> Unit = fun() = if (flag) while (false)
    @Mark fun() = 1
else Unit
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 6, 3), ('callback', 6, 1)],
                         [(f.name, f.end_line, f.cyclomatic_complexity)
                          for f in result if f.start_line == 4])

    def test_returned_value_stops_before_setter_after_do(self):
        source = '''\
@Target(AnnotationTarget.PROPERTY_SETTER) annotation class Access
var callback: () -> Unit
    get() = fun() = if (false) Unit else do {{
        println("body")
    }} while (false)
    {annotation}set(value) {{ value() }}
        '''

        for annotation in ('', '@Access '):
            with self.subTest(annotation=annotation):
                result = get_kotlin_function_list(source.format(annotation=annotation))

                self.assertEqual([('', 3, 5, 3), ('get', 3, 5, 1), ('set', 6, 6, 1)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_stops_before_declaration_after_do(self):
        source = '''\
fun factory() = fun() = if (false) Unit else {loop}
fun successor() = 7
        '''

        loops = [
            ('do { println("body") } while (false)', 3),
            ('do println("body") while (false)', 3),
            ('do while (false)', 3),
            ('do do {} while (false) while (false)', 4),
        ]

        for loop, complexity in loops:
            with self.subTest(loop=loop):
                result = get_kotlin_function_list(source.format(loop=loop))

                self.assertEqual([('', 1, 1, complexity), ('factory', 1, 1, 1), ('successor', 2, 2, 1)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_stops_before_caller_while_after_completed_operand(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION) @Retention(AnnotationRetention.SOURCE) annotation class Mark
fun caller(flag: Boolean): Int {{
    fun local() = fun() = {operand}
    while (flag) {{
        local()()
        return 8
    }}
    return 9
}}
        '''

        operands = [('if (flag) do {} while (false) else Unit', 3), ('run @Mark { 10 }', 1)]
        for operand, complexity in operands:
            with self.subTest(operand=operand):
                result = get_kotlin_function_list(source.format(operand=operand))

                self.assertEqual([('', 3, 3, complexity), ('local', 3, 3, 1), ('caller', 2, 9, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_keeps_unbraced_if_as_do_body(self):
        source = '''\
fun factory(flag: Boolean): () -> Unit = fun() = if (flag) do
    if (flag) while (false) println("body") else Unit
while (false) else Unit
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 1, 3, 5), ('factory', 1, 3, 1)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_returned_value_keeps_labeled_while_as_do_body(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark
fun set(value: Int) {{ println(value) }}
var callback: () -> Unit
    get() = fun() = if (true) do
        {label}@ while (false)
            {annotation}set(1)
    while (false) else Unit
    set(value) {{ value() }}
        '''

        calls = [('loop', ''), ('loop', '@Mark '), ('`loop with spaces`', '@Mark ')]
        for label, annotation in calls:
            with self.subTest(label=label, annotation=annotation):
                result = get_kotlin_function_list(source.format(label=label, annotation=annotation))

                self.assertEqual([('', 6, 9, 4), ('get', 6, 9, 1), ('set', 10, 10, 1)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity)
                                  for f in result if f.start_line >= 6])
