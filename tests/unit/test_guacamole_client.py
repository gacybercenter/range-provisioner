"""Unit tests for the internal Guacamole REST API client."""

import json
import os
import socket
import unittest
from unittest.mock import MagicMock, patch

from src.utils.connections import build_guacamole_config, guacamole_connection
from src.utils.guacamole import DEFAULT_TIMEOUT, GuacamoleAPIError, GuacamoleSession, session


def _mock_response(status_code: int = 200, payload=None, text: str | None = None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    if text is not None:
        resp.text = text
    elif payload is not None:
        resp.text = json.dumps(payload)
    else:
        resp.text = ""
    return resp


class TestGuacamoleSession(unittest.TestCase):
    def test_alias_and_no_global_socket_timeout_mutation(self):
        self.assertIs(session, GuacamoleSession)
        # Ensure importing/using GuacamoleSession does not set socket default timeout to 0.5
        self.assertNotEqual(socket.getdefaulttimeout(), 0.5)

    @patch("src.utils.guacamole.requests.Session")
    def test_configurable_timeout_and_verify(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1"}),
            _mock_response(200, {"alice": {"username": "alice"}}),
        ]

        client = GuacamoleSession(
            "https://guac.example.com/",
            "mysql",
            "guacadmin",
            "secret",
            timeout=45.0,
            verify=True,
        )
        users = client.list_users()

        self.assertEqual(client.host, "https://guac.example.com")
        self.assertEqual(client.timeout, 45.0)
        self.assertEqual(users, {"alice": {"username": "alice"}})

        _, kwargs = mock_http.request.call_args_list[1]
        self.assertEqual(kwargs["timeout"], 45.0)
        self.assertTrue(kwargs["verify"])
        self.assertEqual(kwargs["params"], {"token": "tok-1"})
        self.assertEqual(kwargs["headers"]["Guacamole-Token"], "tok-1")

    @patch("src.utils.guacamole.requests.Session")
    def test_401_triggers_reauth_and_retry(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1"}),
            _mock_response(401, text="Unauthorized"),
            _mock_response(200, {"authToken": "tok-2"}),
            _mock_response(200, {"1": {"name": "conn1"}}),
        ]

        client = GuacamoleSession("https://guac.example.com", "mysql", "admin", "pw")
        self.assertEqual(client.timeout, DEFAULT_TIMEOUT)

        conns = client.list_connections()
        self.assertEqual(conns, {"1": {"name": "conn1"}})
        self.assertEqual(client.token, "tok-2")

    @patch("src.utils.guacamole.requests.Session")
    def test_http_error_raises_guacamole_api_error(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1"}),
            _mock_response(404, text='{"message": "Not Found"}'),
        ]

        client = GuacamoleSession("https://guac.example.com", "mysql", "admin", "pw")
        with self.assertRaises(GuacamoleAPIError) as ctx:
            client.detail_user("missing")
        self.assertEqual(ctx.exception.status_code, 404)

    @patch("src.utils.guacamole.requests.Session")
    def test_update_user_permissions_does_not_mutate_caller_list(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1"}),
            _mock_response(204, text=""),
        ]

        client = GuacamoleSession("https://guac.example.com", "mysql", "admin", "pw")
        perms = ["UPDATE", "CREATE_CONNECTION"]
        client.update_user_permissions("alice", perms, "add")

        self.assertEqual(perms, ["UPDATE", "CREATE_CONNECTION"])
        _, kwargs = mock_http.request.call_args_list[1]
        self.assertEqual(
            kwargs["json"],
            [
                {"op": "add", "path": "/userPermissions/alice", "value": "UPDATE"},
                {"op": "add", "path": "/systemPermissions", "value": "CREATE_CONNECTION"},
            ],
        )

    @patch("src.utils.guacamole.requests.Session")
    def test_manage_connection_rdp_and_sftp_protocols(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1"}),
            _mock_response(200, {"identifier": "10"}),
            _mock_response(200, {"identifier": "11"}),
        ]

        client = GuacamoleSession("https://guac.example.com", "mysql", "admin", "pw")
        client.manage_connection(
            "rdp",
            "win-box",
            parameters={"hostname": "10.0.0.5", "disable-paste": "true", "recording-exclude-output": "true"},
        )
        _, rdp_kwargs = mock_http.request.call_args_list[1]
        self.assertEqual(rdp_kwargs["json"]["parameters"]["disable-paste"], "true")
        self.assertEqual(rdp_kwargs["json"]["parameters"]["recording-exclude-output"], "true")

        client.manage_connection("sftp", "files", parameters={"hostname": "10.0.0.6", "port": "22"})
        _, sftp_kwargs = mock_http.request.call_args_list[2]
        self.assertEqual(sftp_kwargs["json"]["parameters"]["hostname"], "10.0.0.6")
        self.assertEqual(sftp_kwargs["json"]["parameters"]["port"], "22")

    @patch.dict(
        os.environ,
        {
            "GUAC_HOST": "https://guac.env.local",
            "GUAC_USERNAME": "guacadmin",
            "GUAC_PASSWORD": "secret",
            "GUAC_TIMEOUT": "60",
            "GUAC_VERIFY": "true",
        },
        clear=False,
    )
    @patch("src.utils.connections.session")
    def test_guacamole_connection_passes_env_timeout_and_verify(self, mock_session):
        cfg = build_guacamole_config({})
        self.assertEqual(cfg["timeout"], 60.0)
        self.assertTrue(cfg["verify"])

        guacamole_connection("guacamole", {})
        mock_session.assert_called_once_with(
            "https://guac.env.local",
            "mysql",
            "guacadmin",
            "secret",
            timeout=60.0,
            verify=True,
        )

    @patch("src.utils.guacamole.requests.Session")
    def test_available_data_sources_and_secondary_list_users(self, mock_session_cls):
        mock_http = mock_session_cls.return_value
        mock_http.request.side_effect = [
            _mock_response(200, {"authToken": "tok-1", "availableDataSources": ["postgresql", "ldap"]}),
            _mock_response(200, {"jdoe": {"username": "jdoe", "attributes": {}}}),
        ]

        client = GuacamoleSession("https://guac.example.com", "postgresql", "admin", "pw")
        self.assertEqual(client.available_data_sources, ["postgresql", "ldap"])

        ldap_users = client.list_users(data_source="ldap")
        self.assertIn("jdoe", ldap_users)
        _, kwargs = mock_http.request.call_args_list[1]
        self.assertEqual(kwargs["url"], "https://guac.example.com/api/session/data/ldap/users")


if __name__ == "__main__":
    unittest.main()
