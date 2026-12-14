# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the Qt-free protocol helpers, with replies shaped like real LMS 9 answers."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lms_kontrol import protocol  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class Discovery(unittest.TestCase):
    def test_reply(self):
        data = b"ENAME\x05MyLMSJSON\x049000VERS\x059.1.1UUID\x03abc"
        self.assertEqual(protocol.parse_discovery_reply(data),
                         {"NAME": "MyLMS", "JSON": "9000", "VERS": "9.1.1", "UUID": "abc"})

    def test_garbage(self):
        self.assertIsNone(protocol.parse_discovery_reply(b""))
        self.assertIsNone(protocol.parse_discovery_reply(b"eIPAD\0"))
        self.assertEqual(protocol.parse_discovery_reply(b"ENAME\x09short"), {})

    def test_request_asks_for_json_port(self):
        self.assertIn(b"JSON\0", protocol.DISCOVERY_REQUEST)


class Cli(unittest.TestCase):
    def test_player_event(self):
        self.assertEqual(protocol.parse_cli_line("00%3A04%3A20%3Aab%3Acd%3Aef mixer volume %2B3\n"),
                         ("00:04:20:ab:cd:ef", ["mixer", "volume", "+3"]))

    def test_server_event(self):
        self.assertEqual(protocol.parse_cli_line("favorites changed"), ("", ["favorites", "changed"]))

    def test_quote(self):
        self.assertEqual(protocol.cli_quote("a b:c"), "a%20b%3Ac")


class Menus(unittest.TestCase):
    def setUp(self):
        self.albums = fixture("albums.json")
        self.favorites = fixture("favorites_menu.json")
        self.stations = fixture("radiobrowser_search.json")

    def test_base_action_takes_item_params(self):
        item = self.albums["item_loop"][0]
        action = protocol.resolve_action(item, self.albums["base"], "go")
        self.assertEqual(action["cmd"], ["browselibrary", "items"])
        self.assertEqual(action["params"]["mode"], "tracks")
        self.assertEqual(action["params"]["album_id"], "1580")
        command = protocol.build_command(action, 0, 100)
        self.assertEqual(command[:4], ["browselibrary", "items", 0, 100])
        self.assertIn("album_id:1580", command)

    def test_play_is_a_command(self):
        item = self.albums["item_loop"][0]
        action = protocol.resolve_action(item, self.albums["base"], "play")
        self.assertFalse(protocol.is_listing(action))
        self.assertEqual(protocol.build_command(action)[:2], ["playlistcontrol", "cmd:load"])

    def test_go_action_play_for_favorites(self):
        item = self.favorites["item_loop"][0]
        action = protocol.click_action(item, self.favorites["base"])
        self.assertEqual(action["cmd"], ["favorites", "playlist", "play"])
        self.assertIn("item_id:683b2851.0", protocol.build_command(action))
        self.assertFalse(protocol.is_listing(action))

    def test_item_without_params_has_no_base_action(self):
        item = {"text": "x"}
        self.assertIsNone(protocol.resolve_action(item, self.albums["base"], "go"))

    def test_disabled_action(self):
        item = {"text": "x", "actions": {"go": "__disabled__"}}
        self.assertIsNone(protocol.resolve_action(item, None, "go"))

    def test_search_input(self):
        search = {"text": "Search", "type": "search", "input": {"title": "Search"},
                  "actions": {"go": {"cmd": ["radiostationlist", "items"],
                                     "params": {"menu": "radiostationlist", "item_id": "0",
                                                "search": "__TAGGEDINPUT__", "cachesearch": 1}}}}
        self.assertTrue(protocol.needs_input(search))
        action = protocol.click_action(search, None)
        command = protocol.build_command(action, 0, 100, "jazz #swing")
        self.assertIn("search:jazz #swing", command)
        self.assertNotIn("search:__TAGGEDINPUT__", command)

    def test_station_directory(self):
        item = self.stations["item_loop"][0]
        action = protocol.click_action(item, self.stations["base"])
        self.assertTrue(protocol.is_listing(action))
        self.assertIn("item_id:0_jazz.2", protocol.build_command(action, 0, 100))

    def test_favorite_candidates(self):
        album = protocol.favorite_candidate(self.albums["item_loop"][0])
        self.assertEqual(album["url"], "db:album.title=*****&contributor.name=Triangle%20Sun")
        station = {"text": "The Jazz", "icon": "/imageproxy/x/image.png",
                   "actions": {"more": {"cmd": ["radiostationlistinfo", "items"],
                                        "params": {"url": "https://stream.example.org/jazz", "title": "The Jazz"}}}}
        self.assertEqual(protocol.favorite_candidate(station)["url"], "https://stream.example.org/jazz")
        self.assertIsNone(protocol.favorite_candidate({"text": "nothing"}))


class Artwork(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(protocol.artwork_path("music/5968c01c/cover", 80), "/music/5968c01c/cover_80x80_o")
        self.assertEqual(protocol.artwork_path("5968c01c", 80), "/music/5968c01c/cover_80x80_o")
        self.assertEqual(protocol.artwork_path("-93962997154656", 80), "/music/-93962997154656/cover_80x80_o")
        self.assertEqual(protocol.artwork_path("/imageproxy/https%3A%2F%2Fa.b%2Fc.jpg/image.jpg", 80),
                         "/imageproxy/https%3A%2F%2Fa.b%2Fc.jpg/image_80x80_o")
        self.assertEqual(protocol.artwork_path("https://a.b/c.png", 80),
                         "/imageproxy/https%3A%2F%2Fa.b%2Fc.png/image_80x80_o")
        self.assertEqual(protocol.artwork_path("html/images/favorites.png", 80), "/html/images/favorites.png")
        self.assertIsNone(protocol.artwork_path(None, 80))


FAVS = [
    {"name": "Jazz Radio", "url": "http://a.example/jazz", "isaudio": 1},
    {"name": "Folder", "url": "", "isaudio": 0, "hasitems": 1},
    {"name": "Classic", "url": "http://b.example/classic/", "isaudio": 1},
    {"name": "An album", "url": "db:album.title=X", "isaudio": 1},
]


class SmartSkip(unittest.TestCase):
    def test_next_favorite_skips_folders(self):
        self.assertEqual(protocol.skip_target(FAVS, "http://a.example/jazz", "", True, 1, 1), ("favorite", 2))

    def test_wraps_around(self):
        self.assertEqual(protocol.skip_target(FAVS, "db:album.title=X", "", False, 1, 1), ("favorite", 0))
        self.assertEqual(protocol.skip_target(FAVS, "http://a.example/jazz", "", True, 1, -1), ("favorite", 3))

    def test_url_normalised(self):
        self.assertEqual(protocol.skip_target(FAVS, "HTTP://b.example/classic", "", True, 1, -1), ("favorite", 0))

    def test_match_by_station_name(self):
        self.assertEqual(protocol.skip_target(FAVS, "http://redirected/x", "Classic", True, 1, 1), ("favorite", 3))

    def test_unknown_radio_starts_at_first_favorite(self):
        self.assertEqual(protocol.skip_target(FAVS, "http://other/radio", "Other", True, 1, 1), ("favorite", 0))
        self.assertEqual(protocol.skip_target(FAVS, "http://other/radio", "Other", True, 1, -1), ("favorite", 3))

    def test_playlist_skips_tracks(self):
        self.assertEqual(protocol.skip_target(FAVS, "file:///music/a.flac", "", False, 12, 1), ("track", 1))
        self.assertEqual(protocol.skip_target(FAVS, "file:///music/a.flac", "", False, 12, -1), ("track", -1))

    def test_no_favorites(self):
        self.assertIsNone(protocol.skip_target([], "http://x", "", True, 1, 1))
        self.assertEqual(protocol.skip_target([], "http://x", "", True, 3, 1), ("track", 1))


class Active(unittest.TestCase):
    def other(self, status, since=0.0, last=0.0):
        return {"status": status, "since": since, "last": last}

    def test_lms_alone_playing(self):
        self.assertTrue(protocol.decide_active("Playing", 5, 5, [self.other("Paused", 1, 2)]))

    def test_other_playing(self):
        self.assertFalse(protocol.decide_active("Paused", 5, 5, [self.other("Playing", 6, 6)]))

    def test_both_playing_latest_wins(self):
        self.assertTrue(protocol.decide_active("Playing", 9, 9, [self.other("Playing", 3, 9)]))
        self.assertFalse(protocol.decide_active("Playing", 3, 9, [self.other("Playing", 9, 9)]))

    def test_nobody_playing_last_one_wins(self):
        self.assertTrue(protocol.decide_active("Paused", 1, 8, [self.other("Paused", 1, 4)]))
        self.assertFalse(protocol.decide_active("Paused", 1, 4, [self.other("Stopped", 1, 8)]))

    def test_never_played(self):
        self.assertFalse(protocol.decide_active("Stopped", 0, 0, []))


if __name__ == "__main__":
    unittest.main()
