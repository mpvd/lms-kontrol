# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Qt-free parts of "this computer's sound on the player"."""
import array
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from lms_kontrol import speaker
except ImportError:                                     # pragma: no cover - PyQt6 missing
    speaker = None


@unittest.skipIf(speaker is None, "PyQt6 not installed")
class SpeakerLogic(unittest.TestCase):
    def test_urls(self):
        url = speaker.stream_url("192.168.1.5", 9300, "ab12")
        self.assertEqual(url, "http://192.168.1.5:9300/lms-kontrol/ab12.mp3")
        self.assertTrue(speaker.is_own_stream(url, "192.168.1.5"))
        self.assertFalse(speaker.is_own_stream(url, "192.168.1.6"))         # another computer's stream
        self.assertFalse(speaker.is_own_stream("http://192.168.1.5:9300/radio.mp3", "192.168.1.5"))
        self.assertFalse(speaker.is_own_stream(url, None))
        v6 = speaker.stream_url("fd00::5", 9300, "ab12")
        self.assertEqual(v6, "http://[fd00::5]:9300/lms-kontrol/ab12.mp3")
        self.assertTrue(speaker.is_own_stream(v6, "fd00::5"))
        self.assertTrue(speaker.is_own_stream("http://192.168.1.5:9300/lms-kontrol/ab12.m3u", "192.168.1.5"))

    def test_configured_sink(self):
        output = ('Found "default" metadata 41\nupdate: id:0 key:\'default.configured.audio.sink\' '
                  'value:\'{"name": "lms_kontrol.000420abcdef"}\' type:\'Spa:String:JSON\'\n')
        self.assertEqual(speaker.configured_sink(output), "lms_kontrol.000420abcdef")
        self.assertIsNone(speaker.configured_sink('Found "default" metadata 41\n'))

    def test_node_name(self):
        self.assertEqual(speaker.node_name("00:04:20:AB:CD:EF"), "lms_kontrol.000420abcdef")

    def test_volume_scale(self):
        for percent in range(101):
            self.assertEqual(speaker.percent_of([speaker.linear_of(percent)] * 2), percent)
        self.assertAlmostEqual(speaker.linear_of(50), 0.125)
        self.assertEqual(speaker.percent_of([]), 100)

    def test_undo_gain(self):
        original = array.array("f", [0.5, -0.25, 0.125, 0.0])
        attenuated = array.array("f", [value * 0.125 for value in original]).tobytes()
        restored = array.array("f")
        restored.frombytes(speaker.undo_gain(attenuated, 0.125))
        for got, want in zip(restored, original):
            self.assertAlmostEqual(got, want, places=6)
        self.assertEqual(speaker.undo_gain(attenuated, 0.0), bytes(len(attenuated)))
        self.assertIs(speaker.undo_gain(attenuated, 1.0), attenuated)

    def test_json_stream(self):
        stream = speaker.JsonStream()
        text = json.dumps([{"id": 1}]) + "\n" + json.dumps([{"id": 2, "info": None}])
        self.assertEqual(stream.feed(text[:7]), [])
        self.assertEqual(stream.feed(text[7:]), [[{"id": 1}], [{"id": 2, "info": None}]])
        self.assertEqual(stream.feed("  \n"), [])

    def test_request_path(self):
        self.assertIsNone(speaker.request_path(b"GET /x HTTP/1.0\r\n"))
        self.assertEqual(speaker.request_path(b"GET /lms-kontrol/a.mp3 HTTP/1.0\r\nHost: x\r\n\r\n"),
                         "/lms-kontrol/a.mp3")
        self.assertEqual(speaker.request_path(b"POST / HTTP/1.0\r\n\r\n"), "")

    def test_icy(self):
        request = b"GET /a.mp3 HTTP/1.0\r\nHost: x\r\nicy-metadata: 1\r\n\r\n"
        self.assertEqual(speaker.request_header(request, "Icy-MetaData"), "1")
        self.assertEqual(speaker.request_header(request, "Range"), "")
        block = speaker.icy_block("Sound of Bob's PC", "http://h:1/lms-kontrol/a.png")
        self.assertEqual(len(block), 1 + block[0] * 16)
        self.assertIn("StreamTitle='Sound of Bob\u2019s PC';", block.decode())
        self.assertIn("StreamUrl='http://h:1/lms-kontrol/a.png';", block.decode())
        sound = bytes(range(256)) * 40                       # 10240 bytes: one block after 8192
        out, position, used = speaker.with_metadata(sound, 0, block)
        self.assertTrue(used)
        self.assertEqual(position, len(sound) - speaker.ICY_METAINT)
        self.assertEqual(out, sound[:speaker.ICY_METAINT] + block + sound[speaker.ICY_METAINT:])
        out, position, used = speaker.with_metadata(sound, position, block)    # next block after 6144 more
        self.assertEqual(out[6144:6144 + len(block)], block)
        self.assertEqual(out[6144 + len(block):], sound[6144:])
        self.assertEqual(speaker.with_metadata(b"x" * 10, 0, block), (b"x" * 10, 10, False))

    def test_m3u(self):
        body = speaker.m3u("http://h:1/lms-kontrol/a.mp3", "Sound of <Bob>\n", "mpvd", "lms-kontrol").decode()
        self.assertEqual(body.splitlines(), ["#EXTM3U", "#EXTINF:-1,<mpvd> - <lms-kontrol> - <Sound of Bob>",
                                             "http://h:1/lms-kontrol/a.mp3"])
        # the pattern LMS's M3U reader uses
        found = re.match(r"^#EXTINF\:(.*?),<(.*?)> - <(.*?)> - <(.*?)>", body.splitlines()[1])
        self.assertEqual(found.groups(), ("-1", "mpvd", "lms-kontrol", "Sound of Bob"))

    def test_left_by_others(self):
        own = "http://h:1/lms-kontrol/a.mp3"
        self.assertFalse(speaker.left_by_others(own, "play", True, own))
        self.assertTrue(speaker.left_by_others("file:///music/a.flac", "play", True, own))    # a favorite
        self.assertTrue(speaker.left_by_others(own, "pause", True, own))
        self.assertTrue(speaker.left_by_others(own, "play", False, own))

    def test_apply_dump(self):
        name = "lms_kontrol.aa"
        snap = speaker.Snapshot()
        metadata = {"id": 40, "type": "PipeWire:Interface:Metadata", "props": {"metadata.name": "default"},
                    "info": None, "metadata": [{"subject": 0, "key": "default.configured.audio.sink",
                                              "value": {"name": "speakers"}}]}
        node = {"id": 83, "type": "PipeWire:Interface:Node", "info": {
            "props": {"node.name": name},
            "params": {"Props": [{"volume": 1.0, "channelVolumes": [0.125, 0.125], "mute": False}]}}}
        self.assertEqual(speaker.apply_dump(snap, [metadata, node], name), (False, False))
        self.assertEqual((snap.node_id, snap.configured, snap.volumes), (83, "speakers", [0.125, 0.125]))
        partial = dict(metadata, metadata=[{"subject": 0, "key": "default.audio.sink", "value": {"name": "x"}}])
        self.assertEqual(speaker.apply_dump(snap, [partial], name), (False, False))     # only other keys changed
        self.assertEqual(snap.configured, "speakers")
        metadata["metadata"][0]["value"] = {"name": "headphones"}
        self.assertEqual(speaker.apply_dump(snap, [metadata], name), (False, True))
        self.assertEqual(speaker.apply_dump(snap, [{"id": 99, "info": None}], name), (False, False))
        self.assertEqual(speaker.apply_dump(snap, [{"id": 83, "info": None}], name), (True, False))
        self.assertIsNone(snap.node_id)

    def test_local_address(self):
        self.assertEqual(speaker.local_address("127.0.0.1", 9000), "127.0.0.1")
        self.assertIsNone(speaker.local_address("name.invalid", 9000))


if __name__ == "__main__":
    unittest.main()
