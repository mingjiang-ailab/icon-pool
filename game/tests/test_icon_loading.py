"""The break always fields 7 desktop icons, 7 roster balls and the black 8."""
import unittest
from unittest.mock import patch

from PIL import Image, ImageFont

from dib import teams
from dib.overlay import BilliardsOverlay


class IconLoadingTests(unittest.TestCase):
    def overlay(self, count):
        overlay = object.__new__(BilliardsOverlay)
        overlay.items = [{'id': f'icon-{i}', 'name': ''} for i in range(count)]
        overlay.rects = [((0, 0, 32, 32), (0, 32, 32, 48))] * count
        overlay.fonts = [None] * count
        overlay.desktop_total = count
        overlay.skipped = 0
        overlay.primary_bounds = (0, 0, 1920, 1080)
        return overlay

    @patch('dib.overlay.diag.log')
    def test_failed_and_empty_images_are_skipped_before_the_roster(self, log):
        overlay = self.overlay(48)
        original_items = overlay.items.copy()

        def load(identity, size):
            index = int(identity.split('-')[1])
            if index < 45:
                raise OSError('cannot read icon')
            if index == 45:
                return Image.new('RGBA', (32, 32))
            return Image.new('RGBA', (32, 32), (index, 0, 0, 255))

        with patch('dib.overlay.artwork', side_effect=load), \
                patch('dib.teams.pick_team', return_value='anime'):
            overlay.load_icon_sources()

        self.assertEqual(len(overlay.sources), 15)
        self.assertEqual(overlay.real_count, 15)
        self.assertEqual(overlay.skipped, 46)
        self.assertEqual(overlay.team_key, 'anime')
        self.assertEqual(sum(1 for item in overlay.items if item['id'].startswith('icon-')), 7)
        self.assertEqual(sum(1 for item in overlay.items if item['id'].startswith('roster://')), 7)
        self.assertEqual(overlay.items[teams.EIGHT_SLOT]['id'], 'black-eight')
        roster_names = {item['name'] for item in overlay.items if item['id'].startswith('roster://')}
        self.assertEqual(roster_names, set(teams.ROSTER['anime']))
        self.assertEqual(len(original_items), 48)

    @patch('dib.overlay.diag.log')
    def test_few_desktop_icons_are_reused_to_fill_seven_slots(self, log):
        overlay = self.overlay(3)
        with patch('dib.overlay.artwork', side_effect=lambda identity, size: Image.new('RGBA', (32, 32), 'red')), \
                patch('dib.teams.pick_team', return_value='sports'):
            overlay.load_icon_sources()
        desktop = [item for item in overlay.items if item['id'].startswith('icon-')]
        self.assertEqual(len(desktop), 7)
        self.assertEqual({item['id'] for item in desktop}, {'icon-0', 'icon-1', 'icon-2'})

    @patch('dib.overlay.diag.log')
    def test_no_usable_images_reports_no_icons(self, log):
        overlay = self.overlay(2)
        with patch('dib.overlay.artwork', side_effect=lambda identity, size: Image.new('RGBA', (size, size))):
            with self.assertRaisesRegex(RuntimeError, '没有获取到图标'):
                overlay.load_icon_sources()

    @patch('dib.overlay.diag.log')
    def test_high_resolution_source_is_loaded_once_and_bounded(self, log):
        overlay = self.overlay(1)
        overlay.font = ImageFont.load_default()
        with patch('dib.overlay.artwork', return_value=Image.new('RGBA', (128, 128), 'red')) as load, \
                patch('dib.teams.pick_team', return_value='anime'):
            overlay.load_icon_sources()
        load.assert_called_once_with('icon-0', 128)
        self.assertTrue(any(source.size == (128, 128) for source in overlay.sources))
        overlay.templates, overlay.anchors, overlay.drawn = [], [], []
        with patch('dib.teams.pick_team', return_value='anime'):
            overlay.build_templates()
        self.assertEqual(len(overlay.poses), 15)
        self.assertLessEqual(max(overlay.sources[0].size), 64)

    @patch("dib.overlay.diag.log")
    def test_switching_team_reracks_with_the_new_roster_and_keeps_desktop_icons(self, log):
        overlay = self.overlay(12)
        red = lambda identity, size: Image.new("RGBA", (32, 32), (200, 30, 30, 255))
        with patch("dib.overlay.artwork", side_effect=red):
            with patch("dib.teams.pick_team", return_value="sports"):
                overlay.load_icon_sources()
            self.assertEqual(overlay.team_key, "sports")
            with patch("dib.teams.pick_team", return_value="anime"):
                overlay.load_icon_sources()
        roster = {item["name"] for item in overlay.items if item["id"].startswith("roster://")}
        self.assertEqual(roster, set(teams.ROSTER["anime"]))
        self.assertEqual(overlay.team_key, "anime")
        self.assertEqual(sum(1 for item in overlay.items if item["id"].startswith("icon-")), 7)
        self.assertEqual(overlay.items[teams.EIGHT_SLOT]["id"], "black-eight")

    def test_reload_roster_rebuilds_only_when_the_choice_changed(self):
        import types
        overlay = self.overlay(5)
        overlay.transition = None
        overlay.team_key = "sports"
        overlay.table = types.SimpleNamespace(snapshot_sink="sink")
        calls = []
        overlay.load_icon_sources = lambda: calls.append("load")
        overlay.build_templates = lambda: calls.append("build")
        with patch("dib.teams.read_team_choice", return_value="sports"):
            self.assertFalse(overlay.reload_roster())
        self.assertEqual(calls, [])
        with patch("dib.teams.read_team_choice", return_value="anime"):
            self.assertTrue(overlay.reload_roster())
        self.assertEqual(calls, ["load", "build"])
        self.assertEqual(overlay.table.snapshot_sink, "sink")
