"""The compact toolbar and hotkeys must survive a withdrawn Tk window."""
from types import SimpleNamespace

import tkinter as tk
import unittest

import win32con
import win32gui

from dib import config
from dib.hotkeys import Hotkeys
from dib.panel import MainPanel

CALLBACKS = {'restart': 'restart', 'toggle_guide': 'guide', 'toggle_rank': 'rank',
             'leaderboard': 'leaderboard', 'toggle_felt': 'felt', 'check_updates': 'update',
             'donate': 'donate', 'quit': 'quit', 'open_credit': 'open_credit',
             'choose_team': 'team', 'key_balls': 'key_balls'}


class ToolbarTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)

    def test_only_exit_hotkey_is_enabled(self):
        hotkeys = Hotkeys()
        self.addCleanup(hotkeys.close)
        self.assertNotIn(config.HIDE_HOTKEY_ID, hotkeys.registered)
        self.assertIn(config.HOTKEY_ID, hotkeys.registered)
        self.root.withdraw()
        for identifier in (config.HIDE_HOTKEY_ID, config.HOTKEY_ID):
            win32gui.PostMessage(hotkeys.hwnd, win32con.WM_HOTKEY, identifier, 0)
        self.root.after(100, self.root.quit)
        self.root.mainloop()
        self.assertEqual(self.root.state(), 'withdrawn')
        self.assertEqual(hotkeys.pending.get_nowait(), config.HOTKEY_ID)
        self.assertTrue(hotkeys.pending.empty())

    def test_all_actions_are_visible_in_one_borderless_row(self):
        calls = []
        callbacks = {name: (lambda name=name: calls.append(name)) for name in CALLBACKS}
        panel = MainPanel(self.root, config.VERSION, callbacks, config.CREDIT)
        self.root.update()
        self.assertTrue(self.root.overrideredirect())
        # the credit is drawn as text on the row, not as a button
        self.assertEqual(set(panel.rects), set(CALLBACKS.values()) - {'open_credit'})
        box = {key: value[0] for key, value in panel.rects.items()}
        # reading order on the upper row, then the two actions that sit under it
        row = ('guide', 'felt', 'team', 'key_balls', 'rank', 'leaderboard', 'update', 'donate')
        lefts = [box[key][0] for key in row]
        self.assertEqual(lefts, sorted(lefts), row)
        self.assertTrue(all(box[key][1] == box['guide'][1] for key in row))
        self.assertLess(box['restart'][0], box['quit'][0])
        self.assertGreater(box['restart'][1], box['guide'][1])
        k = panel.SUPERSAMPLE
        width, height = (value * k for value in panel._layout)
        for key, (x0, y0, x1, y1) in box.items():
            self.assertTrue(0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height, key)
        # every button answers a click at its centre, mapped back from canvas pixels
        wanted = ('restart', 'toggle_guide', 'toggle_rank', 'leaderboard', 'toggle_felt',
                  'check_updates', 'donate', 'quit', 'choose_team')
        for name in wanted:
            x0, y0, x1, y1 = box[CALLBACKS[name]]
            event = SimpleNamespace(x=(x0 + x1) / 2 / k, y=(y0 + y1) / 2 / k, x_root=0, y_root=0)
            panel._press(event)
            panel._release(event)
        self.assertEqual(calls, list(wanted))


if __name__ == '__main__':
    unittest.main()