# SPDX-FileCopyrightText: 2026 Jan Maarten van Doorn <laelaps@vandoorn.cloud>
#
# SPDX-License-Identifier: MPL-2.0

import asyncio
import ssl
import unittest
from unittest import mock

from pydantic import SecretStr

from laelaps.imap_repository import IMAPRepository


@mock.patch("laelaps.imap_repository.aioimaplib.IMAP4_SSL")
class TestImapSSLClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        return super().setUp()

    async def test_context_manager(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client

        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            pass

            # Assert
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_wait_for_new_email_message(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client

        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            await imap_client.wait_for_new_email_message()

            # Assert
            self.assertEqual(imap_client.mailbox, "MAILBOX")

        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.idle_done.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_get_uids_new_messages(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client
        initialized_mock_client.uid_search.return_value = [
            "OK",
            ["a b".encode("utf-8")],
        ]
        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            result = await imap_client.get_uids_new_messages()

            # Assert
            self.assertListEqual(result, ["a", "b"])
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.uid_search.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_get_uids_new_messages_no_result(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client
        initialized_mock_client.uid_search.return_value = [""]
        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            result = await imap_client.get_uids_new_messages()

            # Assert
            self.assertIsNone(result)
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.uid_search.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_get_raw_new_email_headers_from_server(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client
        initialized_mock_client.uid.return_value = ["OK"]
        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            result = await imap_client.get_raw_new_email_headers_from_server("TEST")

            # Assert
            self.assertListEqual(result, ["OK"])
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.uid.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_get_raw_new_email_headers_from_server_no_result(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client
        initialized_mock_client.uid.return_value = [""]
        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            result = await imap_client.get_raw_new_email_headers_from_server("TEST")

            # Assert
            self.assertIsNone(result)
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.uid.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()

    async def test_move_email_to_folder(self, mock_client):
        # Arrange
        initialized_mock_client = mock.AsyncMock()
        mock_client.return_value = initialized_mock_client

        username = "USER"
        password = SecretStr("PASSWORD")
        mailbox = "MAILBOX"
        host = "HOST"
        ssl_context = ssl.create_default_context()

        # Act
        async with IMAPRepository(
            host=host,
            username=username,
            password=password,
            mailbox=mailbox,
            ssl_context=ssl_context,
        ) as imap_client:
            await imap_client.move_email_to_folder("TEST", "TEST_FOLDER")

            # Assert
            self.assertEqual(imap_client.mailbox, "MAILBOX")
        mock_client.assert_called_once_with(
            host=host, timeout=30, ssl_context=ssl_context
        )
        initialized_mock_client.uid.assert_called_once()
        initialized_mock_client.wait_hello_from_server.assert_called_once()
        initialized_mock_client.login.assert_awaited_once_with(
            username, password.get_secret_value()
        )
        initialized_mock_client.select.assert_called_once_with(mailbox=mailbox)
        initialized_mock_client.logout.assert_called_once()


@mock.patch("laelaps.imap_repository.aioimaplib.IMAP4_SSL")
class TestLostConnection(unittest.IsolatedAsyncioTestCase):
    def _repository(self, mock_client, **kwargs):
        self.task = mock.MagicMock()
        self.client = mock_client.return_value = mock.AsyncMock()
        self.client.tasks = {self.task}
        self.client.protocol = mock.MagicMock()
        return IMAPRepository("USER", SecretStr("PASSWORD"), "MAILBOX", **kwargs)

    def _assert_dropped(self):
        self.client.protocol.transport.abort.assert_called_once()
        self.task.cancel.assert_called_once()

    async def test_original_error_is_kept(self, mock_client):
        with self.assertRaisesRegex(ConnectionResetError, "original"):
            async with self._repository(mock_client):
                raise ConnectionResetError("original")
        self.client.logout.assert_not_called()
        self._assert_dropped()

    async def test_other_error_still_logs_out(self, mock_client):
        with self.assertRaises(KeyError):
            async with self._repository(mock_client):
                raise KeyError("bug")
        self.client.logout.assert_awaited_once()

    async def test_failed_logout_is_not_raised(self, mock_client):
        async with self._repository(mock_client):
            self.client.logout.side_effect = TimeoutError
        self._assert_dropped()

    async def test_failed_login_drops_connection(self, mock_client):
        repository = self._repository(mock_client)
        self.client.login.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            await repository.__aenter__()
        self._assert_dropped()

    async def test_failed_connect_without_transport(self, mock_client):
        repository = self._repository(mock_client)
        self.client.protocol.transport = None
        self.client.wait_hello_from_server.side_effect = OSError("no route")
        with self.assertRaisesRegex(OSError, "no route"):
            await repository.__aenter__()

    async def test_idle_without_answer_times_out(self, mock_client):
        async def never_answers(timeout):
            await asyncio.Event().wait()

        repository = self._repository(mock_client, timeout=0.01)
        self.client.idle_start.side_effect = never_answers
        with self.assertRaises(TimeoutError):
            await repository.wait_for_new_email_message()
