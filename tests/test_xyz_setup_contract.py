"""Checks the setup protocol examples independently of the firmware code.

tests/setup_service_test.cpp makes sure that the firmware sends exactly these replies. This test
checks what a program may rely on: docs/xyz-setup-protocol.md.
"""

import json
import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "tests/fixtures/xyz_setup_v1.json").read_text(encoding="utf-8")
EXAMPLES = {entry["name"]: entry for entry in json.loads(TEXT)["examples"]}
ERRORS = {"badRequest", "wrongDevice", "unknownOperation", "notSupported", "replyTooLong",
          "staleRevision", "requestIdReused", "notSaved"}
# Errors of a frame in the shell's machine mode. The frame was dropped before it was read.
FRAME_ERRORS = {"incomplete", "tooLong", "badChecksum"}
LINE_LIMIT = 224  # line buffer of the shell
FRAME_LIMIT = 2048  # longest request in a frame
# Errors of the preview and acquisition requests. busy and notOwner name the owner and the next action,
# unavailable the reason.
PREVIEW_ERRORS = {"busy", "unavailable", "notOwner"}
OWNERS = {"classic", "autonomous", "preview", "gsvmulti"}
PROFILES = {"full", "monitoring"}
# Errors of one setting. These replies also name the field and what it allows.
VALUE_ERRORS = {"wrongType", "outOfRange", "notAllowed", "conflict"}
FIELD_ERRORS = VALUE_ERRORS | {"unknownField", "duplicateField", "readOnly", "blocked", "busy"}
TYPES = {"boolean", "integer", "number", "choice"}
EFFECTS = {"now", "nextWindow", "nextCapture", "fixed"}


def is_preview(entry):
    return entry["request"].get("op", "").startswith("preview.")


def is_capture(entry):
    """A request that starts or stops a capture."""
    return is_preview(entry) or entry["request"].get("op", "").startswith("acquisition.")


def setting_error(entry):
    """An error of one setting: it names the field and what it allows."""
    return entry["reply"].get("error") in FIELD_ERRORS and not is_capture(entry)


# Why connection.apply is busy. Without a reason the capture itself stands in the way.
CONNECTION_BUSY = {"capture", "dataPortOpen", "queueFull"}


def reason_fits(request, error, reason):
    """Only a blocked setting names a reason, and a connection that cannot change now."""
    if error == "busy" and request["op"] == "connection.apply":
        return reason is None or reason in CONNECTION_BUSY
    return (reason is not None) == (error == "blocked")


def replies(operation):
    return [entry for entry in EXAMPLES.values()
            if entry["reply"]["ok"] and entry["reply"]["op"] == operation]


def allowed(field, value):
    """True if the value fits the description of its field."""
    if field["type"] == "boolean":
        return isinstance(value, bool)
    if field["type"] == "choice":
        return value in field["options"]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return (math.isfinite(value) and (field["type"] == "number" or value == int(value))
            and (field.get("min") is None or value >= field["min"])
            and (field.get("max") is None or value <= field["max"]))


class XyzSetupContract(unittest.TestCase):
    def test_every_operation_has_examples(self):
        for operation in ("describe", "read", "status", "validate", "preview.start"):
            self.assertGreaterEqual(len(replies(operation)), 2, operation)
        for operation in ("preview.stop", "acquisition.start", "acquisition.stop",
                          "connection.apply"):
            self.assertGreaterEqual(len(replies(operation)), 1, operation)
        self.assertEqual({entry["reply"]["error"] for entry in EXAMPLES.values()
                          if not entry["reply"]["ok"]},
                         # A parsed request cannot show a duplicate member. A failed save and
                         # an oversized reply need a broken node. This firmware supports every
                         # operation of the protocol.
                         (ERRORS | FIELD_ERRORS | PREVIEW_ERRORS)
                         - {"replyTooLong", "duplicateField", "notSaved", "notSupported"})
        self.assertGreaterEqual(len(replies("apply")), 3)

    def test_envelope(self):
        for name, entry in EXAMPLES.items():
            with self.subTest(name):
                request, reply = entry["request"], entry["reply"]
                self.assertEqual(list(reply)[:4], ["protocol", "requestId", "op", "ok"])
                self.assertEqual(reply["protocol"], 1)
                self.assertRegex(reply["deviceId"], r"^esp-[0-9a-f]{12}$")
                self.assertRegex(reply["bootId"], r"^[0-9a-f]{8}$")
                if reply.get("error") == "badRequest":
                    self.assertIsNone(reply["requestId"])
                else:
                    self.assertEqual(reply["requestId"], request["requestId"])
                    self.assertEqual(reply["op"], request["op"])
                if not reply["ok"]:
                    self.assertIn(reply["error"], ERRORS | FIELD_ERRORS | PREVIEW_ERRORS)
                    members = {"protocol", "requestId", "op", "ok", "error", "deviceId", "bootId"}
                    if is_capture(entry) and reply["error"] == "unavailable":
                        members |= {"reason"}
                    elif is_capture(entry) and reply["error"] in PREVIEW_ERRORS:
                        members |= {"owner", "next"} | ({"profile"} & set(reply))
                    elif reply["error"] in FIELD_ERRORS:
                        members |= {"field", "reason", "allowed", "problems"}
                    if reply["error"] == "staleRevision":
                        members |= {"configRev"}
                    if reply["error"] == "notSaved":
                        members |= {"configRev", "reason"}
                    self.assertEqual(set(reply), members)

    def test_validate_names_changes_and_effect(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        order = ["now", "nextWindow", "nextCapture"]
        for entry in replies("validate"):
            request, reply = entry["request"], entry["reply"]
            with self.subTest(entry["name"]):
                self.assertIsInstance(reply["configRev"], int)
                self.assertGreaterEqual(reply["configRev"], 0)
                self.assertLessEqual(set(reply["invalidates"]), {"baseline", "rhythm"})
                if "preset" not in request:
                    self.assertLessEqual(set(reply["changed"]), set(request["changes"]))
                effects = [fields[key]["effect"] for key in reply["changed"]]
                self.assertEqual(reply["effect"], max(effects, key=order.index, default=None))

    def test_refused_settings_say_what_is_allowed(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        for name, entry in EXAMPLES.items():
            request, reply = entry["request"], entry["reply"]
            if not setting_error(entry):
                continue
            with self.subTest(name):
                self.assertTrue(reason_fits(request, reply["error"], reply["reason"]))
                self.assertEqual(reply["allowed"] is not None, reply["error"] in VALUE_ERRORS)
                if reply["allowed"] is None:
                    continue
                key = reply["field"]
                value = request["preset"] if key == "preset" else request["changes"][key]
                self.assertFalse(allowed(reply["allowed"], value))
                if key in fields and reply["error"] != "conflict":
                    for member, expected in reply["allowed"].items():
                        self.assertEqual(expected, fields[key][member], member)

    def test_long_requests_need_a_frame(self):
        framed = set()
        for name, entry in EXAMPLES.items():
            request = json.dumps(entry["request"], separators=(",", ":"))
            self.assertLessEqual(len(request), FRAME_LIMIT, name)
            if len("setup " + request) > LINE_LIMIT:
                framed.add(name)
        # A complete profile does not fit a shell line.
        self.assertEqual(framed, {"apply-profile"})

    def test_every_problem_is_listed(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        for name, entry in EXAMPLES.items():
            request, reply = entry["request"], entry["reply"]
            if not setting_error(entry):
                continue
            with self.subTest(name):
                problems = reply["problems"]
                self.assertGreaterEqual(len(problems), 1)
                self.assertEqual(problems[0], {"field": reply["field"], "error": reply["error"],
                                               "reason": reply["reason"], "allowed": reply["allowed"]})
                for problem in problems:
                    self.assertEqual(list(problem), ["field", "error", "reason", "allowed"])
                    self.assertIn(problem["error"], FIELD_ERRORS)
                    self.assertTrue(reason_fits(entry["request"], problem["error"], problem["reason"]))
                    self.assertEqual(problem["allowed"] is not None,
                                     problem["error"] in VALUE_ERRORS)
                    key = problem["field"]
                    if key in fields and problem["error"] in VALUE_ERRORS - {"conflict"}:
                        self.assertFalse(allowed(problem["allowed"], request["changes"][key]))
        self.assertGreaterEqual(len(EXAMPLES["validate-problems"]["reply"]["problems"]), 2)
        self.assertGreaterEqual(len(EXAMPLES["apply-refused"]["reply"]["problems"]), 2)

    def test_apply_names_its_revision(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        order = ["now", "nextWindow", "nextCapture"]
        for name, entry in EXAMPLES.items():
            request, reply = entry["request"], entry["reply"]
            if request["op"] != "apply":
                continue
            with self.subTest(name):
                # apply names the node and the revision the change was prepared for.
                self.assertRegex(request["deviceId"], r"^esp-[0-9a-f]{12}$")
                self.assertIsInstance(request["baseRev"], int)
                if not reply["ok"]:
                    continue
                self.assertIsInstance(reply["configRev"], int)
                self.assertIn(reply["activeRev"], (None, reply["configRev"]))
                changed = [fields[key]["effect"] for key in request.get("changes", {})]
                self.assertIn(reply["effect"], order + [None])
                if "preset" not in request and reply["effect"] is not None:
                    self.assertEqual(reply["effect"], max(changed, key=order.index))
        # A repeated request gets the same answer.
        self.assertEqual(EXAMPLES["apply-repeated"]["request"], EXAMPLES["apply"]["request"])
        self.assertEqual(EXAMPLES["apply-repeated"]["reply"], EXAMPLES["apply"]["reply"])
        self.assertEqual(EXAMPLES["apply-stale"]["reply"]["configRev"],
                         EXAMPLES["read-monitoring"]["reply"]["configRev"])

    def test_presets_list_their_values(self):
        for entry in replies("describe"):
            fields = entry["reply"]["fields"]
            for name, preset in entry["reply"]["presets"].items():
                with self.subTest(entry["name"], preset=name):
                    self.assertEqual(list(preset), ["summary", "warning", "values"])
                    self.assertIn("range_g", preset["values"])
                    for key, value in preset["values"].items():
                        self.assertTrue(fields[key]["transferable"], key)
                        self.assertTrue(allowed({**fields[key], "type": fields[key]["type"]}, value),
                                        key)

    def test_field_descriptions_are_complete(self):
        for entry in replies("describe"):
            reply = entry["reply"]
            for key, field in reply["fields"].items():
                with self.subTest(entry["name"], key=key):
                    self.assertIn(field["type"], TYPES)
                    self.assertIn(field["effect"], EFFECTS)
                    self.assertIn("unit", field)
                    self.assertIsInstance(field["transferable"], bool)
                    changeable = field["effect"] != "fixed"
                    self.assertEqual(field["writable"], changeable and "blocked" not in field)
                    self.assertEqual("options" in field,
                                     changeable and field["type"] == "choice")
                    self.assertEqual("min" in field and "max" in field,
                                     changeable and field["type"] in ("integer", "number"))
                    if not changeable:
                        self.assertFalse(field["transferable"])
            blocked = {field["blocked"] for field in reply["fields"].values() if "blocked" in field}
            available = reply["measurement"]["available"]
            self.assertEqual(available, reply["sensor"]["state"] == "ok")
            self.assertEqual(blocked, set() if available else {reply["measurement"]["reason"]})

    def test_connection_settings_are_not_transferable(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        for key in ("data.mode", "data.output", "sensor.spi_clock_hz", "sensor.spi_burst"):
            self.assertFalse(fields[key]["transferable"], key)

    def test_values_fit_their_description(self):
        fields = EXAMPLES["describe"]["reply"]["fields"]
        for entry in replies("read"):
            reply = entry["reply"]
            self.assertEqual(list(reply["fields"]), list(fields), entry["name"])
            for key, state in reply["fields"].items():
                with self.subTest(entry["name"], key=key):
                    if fields[key]["effect"] == "fixed":
                        self.assertNotIn("set", state)
                        self.assertEqual(state["origin"], "fixed")
                        continue
                    self.assertTrue(allowed(fields[key], state["set"]), state)
                    if state["active"] is not None:
                        self.assertTrue(allowed(fields[key], state["active"]), state)
                    differs = state["active"] not in (None, state["set"])
                    self.assertEqual(key in reply["pending"],
                                     differs and "suspended" not in state)

    def test_revisions_and_storage_agree(self):
        boots = {"none", "slots", "migrated", "unreadable", "newer", "unavailable"}
        bands = {"unreadable", "otherRange", "otherSettings", "rangeChanged"}
        for entry in replies("read"):
            reply = entry["reply"]
            stored = reply["stored"]
            with self.subTest(entry["name"]):
                revision = reply["configRev"]
                self.assertIsInstance(revision, int)
                self.assertGreaterEqual(revision, 0)
                # activeRev is configRev once all of it is in use, otherwise not known.
                self.assertIn(reply["activeRev"], (None, revision))
                self.assertEqual(stored["savedRev"] is None, not stored["settings"])
                if stored["savedRev"] is not None:
                    self.assertLessEqual(stored["savedRev"], revision)
                    self.assertEqual(stored["unsavedChanges"], stored["savedRev"] != revision)
                self.assertIn(stored["boot"], boots)
                self.assertIn(stored["bandProblem"], bands | {None})
                self.assertTrue(stored["problem"] is None or isinstance(stored["problem"], str))
                self.assertIsInstance(stored["legacyChanged"], bool)
                # What waits for the next window or capture, and why it may not be active.
                activation = reply["activation"]
                self.assertEqual(list(activation), ["waiting", "problem"])
                self.assertIn(activation["waiting"], (None, "nextWindow", "nextCapture"))
                self.assertIn(activation["problem"], (None, "sensorSetup"))
                if reply["pending"]:
                    self.assertIsNotNone(activation["waiting"])
                if reply["activeRev"] is not None:
                    self.assertIsNone(activation["waiting"])

    def test_measurements_carry_their_time(self):
        for entry in replies("status"):
            reply = entry["reply"]
            for part in (reply["learning"], reply["trigger"], reply["window"]):
                if part is not None and part["measuredAtUs"] is not None:
                    self.assertLessEqual(part["measuredAtUs"], reply["uptimeUs"], entry["name"])
        empty = EXAMPLES["status-first-start"]["reply"]
        self.assertIsNone(empty["trigger"])
        self.assertIsNone(empty["window"])
        self.assertIsNone(empty["learning"]["phase"])

    def test_previews_name_owner_and_next_action(self):
        for entry in EXAMPLES.values():
            reply = entry["reply"]
            if not is_preview(entry):
                continue
            with self.subTest(entry["name"]):
                if not reply["ok"]:
                    if reply["error"] == "unavailable":
                        self.assertIsInstance(reply["reason"], str)
                    elif reply["error"] in ("busy", "notOwner"):
                        self.assertIn(reply["owner"], OWNERS)
                        self.assertIn(reply["next"], ("wait", "preview.start"))
                        # A new preview.start is allowed with exactly this profile.
                        self.assertEqual("profile" in reply, reply["next"] == "preview.start")
                        self.assertIn(reply.get("profile", "full"), PROFILES)
                    continue
                self.assertEqual(list(reply)[-2:], ["preview", "acquisition"])
                preview = reply["preview"]
                if entry["request"]["op"] == "preview.stop":
                    self.assertIsNone(preview)
                else:
                    self.assertEqual(list(preview), ["state", "profile", "capture", "token"])
                    # The claim line of the data port is "PREVIEW <token>".
                    self.assertRegex(preview["token"], r"^[0-9a-f]{8}$")
                    self.assertIn(preview["state"], ("reserved", "streaming"))
                    self.assertIn(preview["profile"], PROFILES)
                    self.assertIn(preview["capture"], ("own", "shared"))
                    # A shared preview joins the capture of another owner.
                    self.assertEqual(preview["capture"] == "shared",
                                     reply["acquisition"]["owner"] not in (None, "preview"))
                self.assertIn(reply["acquisition"]["owner"], OWNERS | {None})
                self.assertIsInstance(reply["acquisition"]["epoch"], int)
        for entry in replies("status"):
            # Only the client that started the preview knows its token.
            self.assertNotIn("token", entry["reply"]["preview"] or {}, entry["name"])
            acquisition = entry["reply"]["acquisition"]
            self.assertIn(acquisition["owner"], OWNERS | {None}, entry["name"])
            self.assertIsInstance(acquisition["epoch"], int)
            # Without a capture since boot there is no owner and the epoch is 0.
            if acquisition["profile"] is None:
                self.assertEqual((acquisition["owner"], acquisition["epoch"]), (None, 0))
        for entry in replies("describe"):
            operations = entry["reply"]["operations"]
            self.assertTrue(operations["preview.start"] and operations["preview.stop"])

    def test_acquisition_requests_name_node_and_owner(self):
        for entry in EXAMPLES.values():
            if not is_capture(entry) or is_preview(entry):
                continue
            with self.subTest(entry["name"]):
                reply = entry["reply"]
                self.assertIn("deviceId", entry["request"])
                if reply["ok"]:
                    self.assertEqual(list(reply)[-1], "acquisition")
                    self.assertEqual(list(reply["acquisition"]), ["owner", "epoch"])
                elif reply["error"] == "busy":
                    self.assertIn(reply["owner"], OWNERS)
                    self.assertEqual(reply["next"], "wait")
                else:
                    self.assertIsInstance(reply["reason"], str)
        for entry in replies("describe"):
            operations = entry["reply"]["operations"]
            self.assertTrue(operations["acquisition.start"] and operations["acquisition.stop"])

    def test_no_access_data(self):
        self.assertIsNone(re.search(r"ssid|password|passwd|secret|wifi|ipv4|hostname", TEXT, re.I))


if __name__ == "__main__":
    unittest.main()
