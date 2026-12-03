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

    def test_anonymous_when_arm_keeps_elvis_cast_continuation(self):
        source = '''\
fun select(choice: Int, callback: ((Int) -> Int)?, fallback: Any): () -> (Int) -> Int = when (choice) {
    0 -> fun() = callback
        ?: fallback as (Int) -> Int
    else -> fun() = { value: Int -> value - 1 }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 3, 2), ('', 4, 4, 1), ('select', 1, 5, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_keeps_its_else_cast_continuation(self):
        source = '''\
fun select(flag: Boolean, callback: (Int) -> Int, fallback: Any): () -> (Int) -> Int =
    when (flag) {
        true -> fun() = if (flag) callback
                        else fallback as (Int) -> Int
        else -> fun() = { value: Int -> value - 1 }
    }
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 3, 4, 2), ('', 5, 5, 1), ('select', 1, 6, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_when_multiline_condition_keeps_its_branch_point(self):
        source = '''\
fun select(choice: Int): () -> Int = when {
    choice == 0 -> fun() = 50
    choice > 0 &&
        choice < 3 -> fun() = 51
    else -> fun() = 52
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 4, 4, 1), ('', 5, 5, 1), ('select', 1, 6, 4)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_when_condition_can_keep_arrow_on_next_line(self):
        source = '''\
fun select(choice: Int): () -> Int = when (choice) {
    0 -> fun() = 40
    1,
    2
        -> fun() = 41
    else -> fun() = 42
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 5, 5, 1), ('', 6, 6, 1), ('select', 1, 7, 3)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_keeps_trailing_lambda_and_cast(self):
        source = '''\
fun build(block: () -> Any): Any { return block() }
fun select(choice: Int, callback: (Int) -> Int): () -> (Int) -> Int = when (choice) {
    0 -> fun() = build()
        { if (choice == 0) callback else error("unexpected") }
        .let { it } as (Int) -> Int
    else -> fun() = { value: Int -> value - 1 }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('build', 1, 1, 1), ('', 3, 5, 2), ('', 6, 6, 1), ('select', 2, 7, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_when_arm_condition_can_be_multiline_if(self):
        source = '''\
fun select(flag: Boolean): () -> Int = when {
    !flag -> fun() = 60
    if (flag)
        true
    else false -> fun() = 61
    else -> fun() = 62
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('', 2, 2, 1), ('', 5, 5, 1), ('', 6, 6, 1), ('select', 1, 7, 4)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_keeps_annotated_labeled_trailing_lambda(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark
fun <T> build(block: () -> T): T { return block() }
fun select(choice: Int, callback: (Int) -> Int): () -> (Int) -> Int = when (choice) {
    0 -> fun() = build<Any>()
        @Mark block@ { if (choice == 0) callback else error("unexpected") }
        .let { it } as (Int) -> Int
    else -> fun() = { value: Int -> value - 1 }
}
        '''

        result = get_kotlin_function_list(source)

        self.assertEqual([('build', 4, 4, 1), ('', 6, 8, 2), ('', 9, 9, 1), ('select', 5, 10, 2)],
                         [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_anonymous_when_arm_keeps_trailing_lambda_after_asserted_call(self):
        source = '''\
fun select(choice: Int, builder: ((() -> Any) -> Any)?,
           builders: List<((() -> Any) -> Any)?>, callback: (Int) -> Int): () -> (Int) -> Int = when (choice) {{
    0 -> fun() = {callee}!!()
        {{ if (choice == 0) callback else error("unexpected") }}
        .let {{ it }} as (Int) -> Int
    else -> fun() = {{ value: Int -> value - 1 }}
}}
        '''

        for callee in ('builder', 'builders[0]'):
            with self.subTest(callee=callee):
                result = get_kotlin_function_list(source.format(callee=callee))

                self.assertEqual([('', 3, 5, 2), ('', 6, 6, 1), ('select', 1, 7, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_set_label_keeps_lambda_in_getter(self):
        source = '''\
@Target(AnnotationTarget.EXPRESSION, AnnotationTarget.PROPERTY_SETTER)
@Retention(AnnotationRetention.SOURCE)
annotation class Mark(val enabled: Boolean)
fun take(block: () -> Int) = block()
class Counter {{
    var count = 0
        get() = take()
            {annotation}set@ {{ if (field == 0) return@set 1 else 2 }}
        @Mark(false)
        set(value) {{ field = value }}
}}
        '''
        for annotation in ('@Mark(true) ', ''):
            with self.subTest(annotation=annotation):
                result = get_kotlin_function_list(source.format(annotation=annotation))

                self.assertEqual([('take', 4, 4, 1), ('get', 7, 8, 2), ('set', 10, 10, 1)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])

    def test_annotated_grouped_and_function_casts_end_before_caller_branch(self):
        source = '''\
@Target(AnnotationTarget.TYPE)
annotation class Mark
fun <T> select(flag: Boolean, value: Any): Int = run {{
    fun local() = value {cast}
    if (flag) local().hashCode() else 0
}}
        '''
        casts = ('as @Mark() (String)', 'as @Mark() () -> Int', 'as? @Mark() (() -> Int)?',
                 'as @Mark() () -> () -> Int', 'as @Mark() String.() -> Int',
                 'as @Mark() suspend () -> Int', 'as @Mark() () -> List<Int>',
                 'as @Mark() () -> @Mark() Int', 'as @Mark() (count: Int) -> @Mark() () -> Int',
                 'as () -> suspend @Mark() () -> Int', 'as () -> @Mark() suspend () -> Int',
                 'as @Mark() () -> T & Any', 'as @Mark() () -> @Mark() T & @Mark() Any',
                 'as @Mark() () -> T & (Any)', 'as @Mark() () -> T & ((@Mark() kotlin.Any))')
        for cast in casts:
            with self.subTest(cast=cast):
                result = get_kotlin_function_list(source.format(cast=cast))

                self.assertEqual([('local', 4, 4, 1), ('select', 3, 6, 2)],
                                 [(f.name, f.start_line, f.end_line, f.cyclomatic_complexity) for f in result])
