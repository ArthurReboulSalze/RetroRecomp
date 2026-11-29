"""Hover hints: one dismiss binding per window, whatever the number of hints (the Linux slowness of 1.7.4)."""

import tkinter as tk
import unittest

from retrorecomp.tooltips import Tooltip
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def _unmap_handlers(top) -> int:
    script = top.bind('<Unmap>') or ''
    return sum(1 for line in script.splitlines() if line.strip())


class OneBindingPerWindow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f'no display: {error}')
        self.root.withdraw()

    def tearDown(self):
        Tooltip.active.clear()
        self.root.destroy()

    def test_hints_add_no_window_binding_after_the_first(self):
        # 1.7.4 bound <Unmap> and <FocusOut> on the window once per hint and never removed them: the options panel
        # added 105 handlers at each opening, and each unmapped widget ran all of them (several seconds on Linux).
        first = tk.Label(self.root, text='first')
        Tooltip(first, lambda: 'hint')
        once = _unmap_handlers(self.root)
        for opening in range(3):
            frame = tk.Frame(self.root)
            for index in range(50):
                Tooltip(tk.Label(frame, text=str(index)), lambda: 'hint')
            frame.destroy()
        self.assertEqual(_unmap_handlers(self.root), once)
        self.assertEqual(once, 1)

    def test_an_unmap_hides_only_the_waiting_and_shown_hints(self):
        labels = [tk.Label(self.root, text=str(index)) for index in range(3)]
        tips = [Tooltip(label, lambda: 'hint') for label in labels]
        tips[1].schedule()
        self.assertEqual(Tooltip.active, {tips[1]})
        self.assertIsNotNone(tips[1].timer)
        Tooltip.dismiss_all()
        self.assertEqual(Tooltip.active, set())
        self.assertIsNone(tips[1].timer)

    def test_a_hidden_hint_leaves_the_active_set(self):
        tip = Tooltip(tk.Label(self.root, text='x'), lambda: 'hint')
        tip.schedule()
        tip.hide()
        self.assertNotIn(tip, Tooltip.active)


if __name__ == '__main__':
    unittest.main()


class OnePaint(unittest.TestCase):
    """The hint is built, laid out and sized while withdrawn, then mapped once with its final geometry: no box mapped before its
    label is laid out (the gold block with the text arriving on it, XWayland, 28 Nov 2026)."""

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f'no display: {error}')
        self.root.withdraw()

    def tearDown(self):
        Tooltip.active.clear()
        self.root.destroy()

    def test_the_label_is_laid_out_before_the_one_map(self):
        from unittest.mock import patch
        owner = tk.Label(self.root, text='owner')
        tip = Tooltip(owner, lambda: 'A hint that is long enough to wrap onto a second line of the box ' * 3)
        seen = []
        original, order, placed = tk.Toplevel.deiconify, [], []
        place = tk.Toplevel.geometry

        def geometry_spy(window, value=None):
            if value is not None:
                placed.append(value)
                order.append('geometry')
            return place(window, value)

        def spy(window):
            order.append('map')
            label = window.winfo_children()[0]
            seen.append((window.wm_state(), window.geometry(), label.winfo_reqwidth(), label.winfo_reqheight(),
                         window.winfo_reqwidth(), window.winfo_reqheight()))
            return original(window)
        with patch.object(owner, 'winfo_ismapped', return_value=True), patch.object(tk.Toplevel, 'deiconify', spy), \
                patch.object(tk.Toplevel, 'geometry', geometry_spy):
            tip.show()
        self.assertEqual(len(seen), 1)
        state, geometry, label_w, label_h, width, tall = seen[0]
        self.assertEqual(state, 'withdrawn')
        self.assertEqual(order, ['geometry', 'map'])
        self.assertEqual(len(placed), 1)
        self.assertRegex(placed[0], rf'^{width}x{tall}[+]')                    # the final size is given with the place
        self.assertGreater(label_w, 100)
        self.assertGreaterEqual(width, label_w)

    def test_the_box_is_the_hints_colour_with_a_gold_edge(self):
        from retrorecomp.branding import COLORS
        from unittest.mock import patch
        owner = tk.Label(self.root, text='owner')
        tip = Tooltip(owner, lambda: 'hint')
        with patch.object(owner, 'winfo_ismapped', return_value=True):
            tip.show()
        self.assertEqual(tip.window.cget('bg'), COLORS['field'])
        self.assertEqual(str(tip.window.cget('highlightbackground')), COLORS['gold'])
