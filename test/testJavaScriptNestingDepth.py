import unittest
from itertools import permutations
from lizard import FileAnalyzer, get_extensions
from lizard_ext.lizardnd import LizardExtension as NestDepth


class TestJavaScriptNestingDepth(unittest.TestCase):

    def test_generic_call_adds_no_logical_argument_depth_in_property(self):
        cases = ('', '<number, string>', '<number, Box<string>>')
        for type_arguments in cases:
            with self.subTest(type_arguments=type_arguments):
                source = f"""
                function pack(a: string, b: string) {{
                  return {{ a: a || format{type_arguments}(0, b || "b") }};
                }}
                """
                analyzer = FileAnalyzer(get_extensions([NestDepth()]))
                functions = analyzer.analyze_source_code("a.ts", source).function_list

                self.assertEqual([('pack', 0)], [(f.name, f.max_nesting_depth) for f in functions])

    def test_type_argument_commas_keep_the_runtime_fallback_sequence(self):
        source = """
        function choose(a: string, b: string, c: string) {
          return { value: a || fmt<TYPES>(0, b || "b") || fmt<TYPES>(0, c || "c") };
        }
        """
        for extension_order in (["nd", "cognitive"], ["cognitive", "nd"]):
            with self.subTest(extension_order=extension_order):
                analyzer = FileAnalyzer(get_extensions(extension_order))
                plain = analyzer.analyze_source_code("a.ts", source.replace("<TYPES>", "")).function_list
                typed = analyzer.analyze_source_code(
                    "a.ts", source.replace("TYPES", "number, string")).function_list

                self.assertEqual([('choose', 3)], [(f.name, f.cognitive_complexity) for f in plain])
                self.assertEqual([('choose', 3)], [(f.name, f.cognitive_complexity) for f in typed])

    def test_conditional_type_arguments_do_not_add_runtime_depth(self):
        source = """
        function choose(a: string, b: string) {
          return { value: a || fmt<TYPES>(0, b || "b") };
        }
        """
        for extension_order in (["nd", "cognitive"], ["cognitive", "nd"]):
            with self.subTest(extension_order=extension_order):
                analyzer = FileAnalyzer(get_extensions(extension_order))
                plain = analyzer.analyze_source_code("a.ts", source.replace("<TYPES>", "")).function_list
                typed = analyzer.analyze_source_code(
                    "a.ts", source.replace("TYPES", "number extends string ? boolean : number, string")
                ).function_list

                for functions in (plain, typed):
                    self.assertEqual(
                        [('choose', 0, 2, 3)],
                        [(f.name, f.max_nesting_depth, f.cognitive_complexity,
                          f.cyclomatic_complexity) for f in functions],
                    )

    def test_template_type_arguments_preserve_following_functions(self):
        source = """
        function pass<A, B>(_first: A, second: B) {
            return second;
        }

        function render(a: string, b: string) {
            return {value: a || pass<`x${number extends string ? boolean : number}`, string>('x1', b || 'b')};
        }

        function after(flag: boolean) {
            if (flag) return 1;
            return 0;
        }

        if (render('', '').value !== 'b' || after(true) !== 1) throw Error('Unexpected result');
        """
        for filename in ("a.ts", "a.tsx"):
            with self.subTest(filename=filename):
                analyzer = FileAnalyzer(get_extensions([]))
                functions = analyzer.analyze_source_code(filename, source).function_list

                self.assertEqual(
                    [('pass', 1), ('render', 3), ('after', 2)],
                    [(f.name, f.cyclomatic_complexity) for f in functions],
                )
                self.assertLess(functions[1].end_line, functions[2].start_line)

    def test_type_member_keywords_do_not_open_nested_structures(self):
        source = """
        function pass<A, B>(_first: A, second: B) {
            return second;
        }

        function render(a: string, b: string) {
            return {value: a || pass<{if: number; for: boolean}, string>({if: 0, for: true}, b || 'b')};
        }

        if (render('', '').value !== 'b') throw Error('Unexpected result');
        """
        extensions = ('nd', 'ns', 'cognitive')
        for filename in ("a.ts", "a.tsx"):
            for size in range(1, len(extensions) + 1):
                for order in permutations(extensions, size):
                    if 'ns' not in order:
                        continue
                    with self.subTest(filename=filename, order=order):
                        analyzer = FileAnalyzer(get_extensions(list(order)))
                        functions = analyzer.analyze_source_code(filename, source).function_list

                        self.assertEqual(
                            [('pass', 0), ('render', 0)],
                            [(f.name, f.max_nested_structures) for f in functions],
                        )

    def test_comparison_before_a_sibling_property_with_greater_than(self):
        source = """
        function compare(a: number, b: number, c: number, d: number) {
          return { lower: a < b, higher: c > (d || 0) };
        }
        """
        analyzer = FileAnalyzer(get_extensions([NestDepth()]))
        functions = analyzer.analyze_source_code("a.ts", source).function_list

        self.assertEqual([('compare', 0)], [(f.name, f.max_nesting_depth) for f in functions])

    def test_sibling_braceless_ifs_do_not_nest(self):
        """Issue #573: consecutive braceless ifs are siblings, not nested"""
        result = FileAnalyzer(get_extensions([NestDepth()])).analyze_source_code(
            "a.js", """
        function braceless(a, b, c, d) {
          if (a) console.log(1);
          if (b) console.log(2);
          if (c) console.log(3);
          if (d) console.log(4);
          return 0;
        }
        """).function_list
        self.assertEqual(1, result[0].max_nesting_depth)

    def test_sibling_if_after_a_braceless_function_declaration(self):
        for separator in ('\n', ' ', ';\n'):
            with self.subTest(separator=separator):
                code = f"""
                function configure(useDefault, ready, jobs) {{
                  if (useDefault) function run() {{}}{separator}if (ready) jobs.run()
                }}
                """
                analyzer = FileAnalyzer(get_extensions([NestDepth()]))
                items = analyzer.analyze_source_code("scheduler.cjs", code).function_list

                depth = next(item.max_nesting_depth for item in items if item.name == 'configure')
                self.assertEqual(1, depth)

    def test_keyword_after_a_dot_names_a_member(self):
        code = """
        function on(event, callback) {
          if (event === 'error') {
            this.$initialConnection.catch(() => {});
          }
          return EventEmitter.prototype.on.call(this, event, callback);
        }
        function drain(cursor, list, options) {
          if (cursor) {
            list?.finally(done).catch(fail);
            options.if = options.for + options.while + options.case;
            Promise.try(options.try);
          }
        }
        """
        for filename, source in (('a.js', code), ('a.ts', code),
                                 ('a.jsx', code), ('a.tsx', code),
                                 ('a.vue', '<script>' + code + '</script>')):
            with self.subTest(filename=filename):
                functions = FileAnalyzer(get_extensions(
                    [NestDepth()])).analyze_source_code(
                        filename, source).function_list
                self.assertEqual(
                    [('(anonymous)', 0), ('on', 1), ('drain', 1)],
                    [(f.name, f.max_nesting_depth) for f in functions])

    def test_keyword_after_a_dot_and_a_comment_names_a_member(self):
        code = """
        function load(p) {
          if (p) p./* retry */catch(fail);
        }
        function pick(o) {
          if (o.else) if (o.ready) run(o);
        }
        """
        functions = FileAnalyzer(get_extensions(
            [NestDepth()])).analyze_source_code("a.js", code).function_list
        self.assertEqual([('load', 1), ('pick', 2)],
                         [(f.name, f.max_nesting_depth) for f in functions])

    def test_braceless_ifs_after_a_nested_function(self):
        self.assertEqual(1, self.nesting_depth("""
        function render(items, empty) {
          function label(item) { return item.name; }
          if (empty) return '';
          if (!items.length) return '';
          return items.map(label).join(', ');
        }
        """, "render"))

    def test_braceless_ifs_after_an_arrow_function(self):
        self.assertEqual(1, self.nesting_depth("""
        function total(orders, strict) {
          const amount = (order) => { return order.amount; };
          if (strict) check(orders);
          if (!orders.length) return 0;
          return orders.map(amount).reduce(add);
        }
        """, "total"))

    def test_braceless_ifs_after_an_expression_in_parentheses(self):
        self.assertEqual(1, self.nesting_depth("""
        function limit(value, max) {
          const over = (value > max);
          if (over) warn(value);
          if (value < 0) return 0;
          return over ? max : value;
        }
        """, "limit"))

    def test_braceless_ifs_after_an_arrow_function_argument(self):
        self.assertEqual(1, self.nesting_depth("""
        function names(users, strict) {
          const ids = users.map(user => user.id);
          if (strict) check(ids);
          if (!ids.length) return [];
          return ids;
        }
        """, "names"))

    def test_braceless_ifs_after_an_arrow_function_argument_with_an_object(self):
        self.assertEqual(1, self.nesting_depth("""
        function rows(users, strict) {
          const entries = users.map(user => ({ id: user.id }));
          if (strict) check(entries);
          if (!entries.length) return [];
          return entries;
        }
        """, "rows"))

    def test_grouped_object_operand_keeps_enclosing_if_open(self):
        code = '''function selectNested(enabled, value, fallback) {
          if (enabled) {
            const selected = (value || {value: fallback});
            if (selected) return selected;
          }
          return null;
        }'''
        for extension in ('js', 'ts'):
            with self.subTest(extension=extension):
                analyzer = FileAnalyzer(get_extensions([NestDepth()]))

                functions = analyzer.analyze_source_code('select.' + extension, code).function_list

                self.assertEqual([('selectNested', 2)], [
                    (f.name, f.max_nesting_depth) for f in functions
                ])

    def test_grouped_object_operand_stays_in_unbraced_if_body(self):
        code = '''function chooseStatus(enabled, cached, fallback) {
          let label = "disabled";
          if (enabled)
            label = (cached || { host: fallback }.host) ? "ready" : "unavailable";
          return label;
        }'''

        self.assert_grouped_assignment_depth(code, 'chooseStatus')

    def test_grouped_object_with_template_fallback_keeps_enclosing_if_open(self):
        code = '''function selectEndpoint(enabled, cached, fallback, port) {
          if (enabled) {
            const endpoint = (cached || { host: fallback }.host || `localhost:${port}`);
            if (endpoint) return endpoint;
          }
          return null;
        }'''

        self.assert_grouped_assignment_depth(code, 'selectEndpoint')

    def test_grouped_object_ends_its_ternary_before_a_sibling_decision(self):
        code = '''function endpointWithPort(enabled = true, cached = '', secure = true, port = 443) {
          let endpoint = '';
          if (enabled)
            endpoint = (cached || { host: secure ? 'https' : 'http' }.host)
              + (port ? ':' + port : '');
          return endpoint;
        }'''
        control = '''function endpointWithPort(enabled = true, cached = '', secure = true, port = 443) {
          let endpoint = '';
          if (enabled) {
            const protocol = cached || (secure ? 'https' : 'http');
            const suffix = port ? ':' + port : '';
            endpoint = protocol + suffix;
          }
          return endpoint;
        }'''

        self.assert_grouped_assignment_depth(code, 'endpointWithPort', control)

    def test_logical_operators_in_parentheses_after_a_member(self):
        self.assertEqual(0, self.nesting_depth("""
        function ready(config, user, flag) {
          const enabled = (config.on && user && flag);
          return enabled;
        }
        """, "ready"))

    def test_arrow_body_with_an_expression_in_parentheses(self):
        result = FileAnalyzer(get_extensions([NestDepth()])).analyze_source_code(
            "a.js", """
        function bind(model, ready) {
          const set = value => model.value = (value) ? ready(value) : null;
          return set;
        }
        """).function_list
        self.assertEqual([('set', 1), ('bind', 0)],
                         [(f.name, f.max_nesting_depth) for f in result])

    def assert_grouped_assignment_depth(self, code, name, scalar_control=None):
        if scalar_control is None:
            scalar_control = code.replace('{ host: fallback }.host', 'fallback')
        for extension in ('js', 'ts'):
            for extensions in (['ND'], ['cognitive', 'ND', 'NS'], ['NS', 'ND', 'cognitive']):
                with self.subTest(extension=extension, extensions=extensions):
                    analyzer = FileAnalyzer(get_extensions(extensions))

                    functions = analyzer.analyze_source_code(name + '.' + extension, code).function_list
                    control = analyzer.analyze_source_code(
                        name + '.' + extension, scalar_control).function_list

                    self.assertEqual([(name, 2)], [(f.name, f.max_nesting_depth) for f in control])
                    self.assertEqual([(name, 2)], [(f.name, f.max_nesting_depth) for f in functions])

    def nesting_depth(self, code, name):
        result = FileAnalyzer(get_extensions([NestDepth()])).analyze_source_code(
            "a.js", code).function_list
        return next(f.max_nesting_depth for f in result if f.name == name)
