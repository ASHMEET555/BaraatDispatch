"""Unit tests for C5 DynamoDB Streams consumer (recipient deduplication, obsolete revision, partial batch)."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

os.environ.setdefault("AWS_DEFAULT_REGION", "ap-southeast-2")

NOTIFIER_DIR = Path(__file__).resolve().parents[1] / "src" / "notifier"
sys.path.insert(0, str(NOTIFIER_DIR))

import app as notifier_app  # noqa: E402


def _stream_record(seq: str = "1", rev: int = 2, recipient: str = "G2", kind: str = "REASSIGNMENT") -> dict:
    return {
        "eventName": "INSERT",
        "dynamodb": {
            "SequenceNumber": seq,
            "NewImage": {
                "PK": {"S": "WED#101"},
                "SK": {"S": f"OUTBOX#{rev:06d}#{recipient}#{kind}"},
                "recipientScope": {"S": recipient},
                "revision": {"N": str(rev)},
                "changeKind": {"S": kind},
                "messageKey": {"S": f"101:{rev}:{recipient}:{kind}"},
            },
        },
    }


class TestC5Notifier(unittest.TestCase):
    def test_duplicate_stream_delivery_is_idempotent(self) -> None:
        mock_table = MagicMock()
        mock_table.get_item.return_value = {"Item": {"PK": "WED#101", "SK": "PLAN", "revision": 2}}
        # Simulate ConditionalCheckFailedException on second delivery
        err = ClientError({"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}}, "PutItem")
        mock_table.put_item.side_effect = [None, err]

        notifier_app.process_outbox_record(mock_table, _stream_record("1", 2, "G2", "REASSIGNMENT"))
        notifier_app.process_outbox_record(mock_table, _stream_record("1", 2, "G2", "REASSIGNMENT"))
        self.assertEqual(mock_table.put_item.call_count, 2)
        self.assertEqual(mock_table.update_item.call_count, 2)

    def test_obsolete_revision_ignored(self) -> None:
        mock_table = MagicMock()
        mock_table.get_item.return_value = {"Item": {"PK": "WED#101", "SK": "PLAN", "revision": 5}}

        notifier_app.process_outbox_record(mock_table, _stream_record("2", 2, "G2", "REASSIGNMENT"))
        mock_table.put_item.assert_not_called()
        mock_table.update_item.assert_called_once()
        self.assertEqual(
            mock_table.update_item.call_args.kwargs["ExpressionAttributeValues"][":st"],
            "OBSOLETE_IGNORED",
        )

    def test_partial_batch_failure_reports_only_failed_sequence(self) -> None:
        mock_table = MagicMock()
        mock_table.get_item.side_effect = [
            {"Item": {"PK": "WED#101", "SK": "PLAN", "revision": 2}},
            RuntimeError("transient ddb error"),
        ]
        notifier_app._dynamodb = MagicMock()
        notifier_app._dynamodb.Table.return_value = mock_table

        import os
        os.environ["TABLE_NAME"] = "baraat-dispatch-staging"
        res = notifier_app.lambda_handler({"Records": [_stream_record("seq-ok"), _stream_record("seq-fail")]}, None)
        self.assertEqual(res, {"batchItemFailures": [{"itemIdentifier": "seq-fail"}]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
