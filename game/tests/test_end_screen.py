"""The desktop end screen: two buttons plus the round's valid global ranking."""
import unittest

from dib import art

TABLE = type('Table', (), {
    'bounds': (0, 0, 1600, 900), 'width': 1600, 'height': 900, 'pockets': (),
    'pocket_radius': 20, 'desktop': True, 'manual': False, 'work_area': (0, 0, 1920, 1032),
    'state': 'finished', 'round_serial': 7,
})


class EndScreenTests(unittest.TestCase):
    def test_the_buttons_come_back_without_a_ranking_line(self):
        frame, ox, oy = art.round_actions_art(TABLE)
        self.assertEqual((ox, oy), art.round_actions_layout(TABLE)[1][0][2][:2])
        self.assertEqual(frame.height, art.round_actions_layout(TABLE)[1][0][2][3]
                         - art.round_actions_layout(TABLE)[1][0][2][1])

    def test_the_ranking_is_printed_under_the_buttons(self):
        plain, _, _ = art.round_actions_art(TABLE)
        ranked, ox, oy = art.round_actions_art(TABLE, None, None, '本局全球第 843 名 · 超过 89.55% 的玩家')
        self.assertGreater(ranked.height, plain.height)
        self.assertLess(ranked.width, 600)  # it stays on the buttons' span, not the whole table
        below = ranked.crop((0, plain.height, ranked.width, ranked.height))
        self.assertGreater(below.getchannel('A').getextrema()[1], 0)

    def test_a_rejected_round_still_says_why(self):
        frame, _, _ = art.round_actions_art(TABLE, None, None, '成绩校验未通过，本局不计入排名')
        self.assertGreater(frame.height, art.round_actions_art(TABLE)[0].height)

    def test_a_line_that_cannot_fit_is_dropped(self):
        title = '很长的说明' * 40
        frame, _, _ = art.round_actions_art(TABLE, None, None, title)
        plain, _, _ = art.round_actions_art(TABLE)
        self.assertLessEqual(frame.width, plain.width + 12)


if __name__ == '__main__':
    unittest.main()