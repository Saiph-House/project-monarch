#!/usr/bin/env python3
"""Offline verification suite for Starship Protocol schema & validator."""

import unittest

from workers import starship_protocol_validator as spv


class TestStarshipProtocolSchema(unittest.TestCase):
    def test_valid_socratic_dialogue_with_cassie_interrupt(self) -> None:
        manifest = spv.build_validated_audio_stem_manifest(
            inert_body="Track 02 verified body.",
            objective="Starship Protocol Audit",
            work_item_id="wi-starship-001",
            tts_engine="xtts_v2",
            loudness_target_lufs=-23,
            turns=[
                {
                    "turn_index": 0,
                    "speaker_tag": "ue_admin",
                    "host_slot": "host_1_sovereign_pilot",
                    "utterance_text": "Bare-metal Hopper queue layout.",
                    "interrupt_authority_invoked": False,
                },
                {
                    "turn_index": 1,
                    "speaker_tag": "cd_cassie",
                    "host_slot": "host_2_cassie_duck",
                    "utterance_text": "Where is the 300s lease failure receipt?",
                    "interrupt_authority_invoked": True,
                    "interrupt_target_turn": 0,
                },
            ],
        )
        self.assertEqual(manifest["spec"], "TS-WAKEMUX-2026-V1")
        self.assertEqual(len(manifest["turns"]), 2)

    def test_rejects_unauthorized_interrupt_by_ue_admin(self) -> None:
        with self.assertRaisesRegex(ValueError, "OPCODE_ORING_STOP"):
            spv.build_validated_audio_stem_manifest(
                inert_body="Invalid interrupt test.",
                objective="Interrupt Authority Gate",
                work_item_id="wi-starship-002",
                turns=[
                    {
                        "turn_index": 0,
                        "speaker_tag": "ue_admin",
                        "host_slot": "host_1_sovereign_pilot",
                        "utterance_text": "Opening statement.",
                        "interrupt_authority_invoked": False,
                    },
                    {
                        "turn_index": 1,
                        "speaker_tag": "ue_admin",
                        "host_slot": "host_1_sovereign_pilot",
                        "utterance_text": "Unauthorized interrupt.",
                        "interrupt_authority_invoked": True,
                        "interrupt_target_turn": 0,
                    },
                ],
            )

    def test_rejects_non_sequential_turn_index_and_bad_lufs(self) -> None:
        with self.assertRaisesRegex(ValueError, "TURN_SEQUENCE_ERROR"):
            spv.build_validated_audio_stem_manifest(
                inert_body="Sequence test",
                objective="Sequence Check",
                work_item_id="wi-starship-003",
                turns=[
                    {
                        "turn_index": 2,
                        "speaker_tag": "ue_prime",
                        "host_slot": "tripartite_persona",
                        "utterance_text": "Skipped 0 and 1.",
                        "interrupt_authority_invoked": False,
                    }
                ],
            )
        with self.assertRaisesRegex(ValueError, "OPCODE_ORING_STOP"):
            spv.build_validated_audio_stem_manifest(
                inert_body="LUFS test",
                objective="LUFS Check",
                work_item_id="wi-starship-004",
                loudness_target_lufs=-10,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
