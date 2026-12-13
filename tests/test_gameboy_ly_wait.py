"""The "wait for a scanline" shortcut of the generated code keeps only a jump it can compile (player report: use of undeclared label)."""
import unittest

from retrorecomp.gameboy_runtime import drop_ly_wait_without_target

SHORTCUT = ('    if (!ctx->single_step_mode && gbrt_fast_forward_visible_ly_wait(ctx, ctx->b, 28, 24)) {\n'
            '        ctx->pc = 0x15f4;\n'
            '        if (gbrt_generated_safepoint(ctx)) return;\n'
            '        goto %s;\n'
            '    }\n')
LOOP = '    gb_tick(ctx, 11);\n'


def body(name: str, label: str, defined: bool) -> str:
    return (f'static void {name}(GBContext* ctx) {{\nloc_15ef:\n' + SHORTCUT % label + LOOP
            + (f'{label}:\n    return;\n' if defined else '    return;\n') + '}\n\n')


class LyWaitShortcutTests(unittest.TestCase):
    def test_a_jump_to_a_label_the_function_has_is_kept(self):
        source = body('body_0200', 'pc_15f4', True)
        self.assertEqual(drop_ly_wait_without_target(source), source)

    def test_a_jump_to_a_label_the_function_lacks_is_dropped_and_the_loop_stays(self):
        out = drop_ly_wait_without_target(body('body_0200', 'pc_15f4', False))
        self.assertNotIn('gbrt_fast_forward_visible_ly_wait', out)
        self.assertNotIn('goto pc_15f4;', out)
        self.assertIn(LOOP, out)

    def test_the_label_of_another_function_does_not_count(self):
        source = body('body_0200', 'pc_15f4', False) + body('body_0300', 'pc_15f4', True) + body('body_0400', 'pc_15f4', False)
        out = drop_ly_wait_without_target(source)
        self.assertEqual(out.count('gbrt_fast_forward_visible_ly_wait'), 1)
        self.assertEqual(out.count('goto pc_15f4;'), 1)
        self.assertEqual(out.count(LOOP), 3)


if __name__ == '__main__':
    unittest.main()
