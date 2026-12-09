"""
Internal Apache Guacamole REST API client.

Replaces the external ``guacamole-api-wrapper`` package with a pooled,
configurable HTTP client that avoids mutating global socket timeouts.
"""

from __future__ import annotations

import json
from typing import Any
import requests
from requests.adapters import HTTPAdapter
import urllib3
from urllib3.util.retry import Retry


DEFAULT_TIMEOUT: float = 30.0
DEFAULT_MAX_RETRIES: int = 3
DEFAULT_BACKOFF_FACTOR: float = 0.5

_VALID_OPERATIONS = ("add", "remove")

_USER_CREATE_ATTRS = (
    "disabled",
    "expired",
    "access-window-start",
    "access-window-end",
    "valid-from",
    "valid-until",
    "timezone",
    "guac-full-name",
    "guac-organization",
    "guac-organizational-role",
)

_USER_UPDATE_ATTRS: dict[str, Any] = {
    "guac-email-address": None,
    "guac-organizational-role": None,
    "guac-full-name": None,
    "expired": "",
    "timezone": None,
    "access-window-start": "",
    "guac-organization": None,
    "access-window-end": "",
    "disabled": "",
    "valid-until": "",
    "valid-from": "",
}

_SYSTEM_PERMISSIONS = (
    "ADMINISTER",
    "CREATE_USER",
    "CREATE_USER_GROUP",
    "CREATE_CONNECTION",
    "CREATE_CONNECTION_GROUP",
    "CREATE_SHARING_PROFILE",
)

_USER_CONNECTION_PERMISSION_PATHS = {
    "connection": "/connectionPermissions/",
    "group": "/connectionGroupPermissions/",
    "sharing profile": "/sharingProfilePermissions/",
    "active connection": "/activeConnectionPermissions/",
}

_GROUP_CONNECTION_PERMISSION_PATHS = {
    "connection": "/connectionPermissions/",
    "group": "/connectionGroupPermissions/",
    "sharing profile": "/sharingProfilePermissions/",
}

_CONNECTION_ATTRIBUTES = (
    "max-connections",
    "max-connections-per-user",
    "weight",
    "failover-only",
    "guacd-port",
    "guacd-encryption",
    "guacd-hostname",
)

_CONNECTION_GROUP_ATTRIBUTES = (
    "max-connections",
    "max-connections-per-user",
    "enable-session-affinity",
)

_COMMON_CONNECTION_PARAMS = (
    "port",
    "read-only",
    "swap-red-blue",
    "cursor",
    "color-depth",
    "clipboard-encoding",
    "disable-copy",
    "disable-paste",
    "dest-port",
    "recording-exclude-output",
    "recording-exclude-mouse",
    "recording-include-keys",
    "create-recording-path",
    "enable-sftp",
    "sftp-port",
    "sftp-server-alive-interval",
    "enable-audio",
)

_PROTOCOL_PARAM_KEYS: dict[str, tuple[str, ...]] = {
    "vnc": _COMMON_CONNECTION_PARAMS + (
        "audio-servername",
        "sftp-directory",
        "sftp-root-directory",
        "sftp-passphrase",
        "sftp-private-key",
        "sftp-username",
        "sftp-password",
        "sftp-host-key",
        "sftp-hostname",
        "recording-name",
        "recording-path",
        "dest-host",
        "password",
        "username",
        "hostname",
    ),
    "ssh": _COMMON_CONNECTION_PARAMS + (
        "color-scheme",
        "font-size",
        "scrollback",
        "timezone",
        "server-alive-interval",
        "backspace",
        "terminal-type",
        "create-typescript-path",
        "hostname",
        "host-key",
        "private-key",
        "username",
        "password",
        "passphrase",
        "font-name",
        "command",
        "locale",
        "typescript-path",
        "typescript-name",
        "recording-path",
        "recording-name",
        "sftp-root-directory",
    ),
    "rdp": _COMMON_CONNECTION_PARAMS + (
        "security",
        "disable-auth",
        "ignore-cert",
        "gateway-port",
        "gateway-hostname",
        "gateway-username",
        "gateway-password",
        "gateway-domain",
        "server-layout",
        "timezone",
        "console",
        "width",
        "height",
        "dpi",
        "resize-method",
        "console-audio",
        "disable-audio",
        "enable-audio-input",
        "enable-printing",
        "enable-drive",
        "create-drive-path",
        "enable-wallpaper",
        "enable-theming",
        "enable-font-smoothing",
        "enable-full-window-drag",
        "enable-desktop-composition",
        "enable-menu-animations",
        "disable-bitmap-caching",
        "disable-offscreen-caching",
        "disable-glyph-caching",
        "preconnection-id",
        "hostname",
        "username",
        "password",
        "domain",
        "initial-program",
        "client-name",
        "printer-name",
        "drive-name",
        "drive-path",
        "static-channels",
        "remote-app",
        "remote-app-dir",
        "remote-app-args",
        "preconnection-blob",
        "load-balance-info",
        "recording-path",
        "recording-name",
        "sftp-hostname",
        "sftp-host-key",
        "sftp-username",
        "sftp-password",
        "sftp-private-key",
        "sftp-passphrase",
        "sftp-root-directory",
        "sftp-directory",
    ),
    "telnet": _COMMON_CONNECTION_PARAMS + (
        "color-scheme",
        "font-size",
        "scrollback",
        "backspace",
        "terminal-type",
        "create-typescript-path",
        "hostname",
        "username",
        "password",
        "username-regex",
        "password-regex",
        "login-success-regex",
        "login-failure-regex",
        "font-name",
        "typescript-path",
        "typescript-name",
        "recording-path",
        "recording-name",
    ),
    "kubernetes": _COMMON_CONNECTION_PARAMS + (
        "use-ssl",
        "ignore-cert",
        "color-scheme",
        "font-size",
        "scrollback",
        "backspace",
        "create-typescript-path",
        "hostname",
        "ca-cert",
        "namespace",
        "pod",
        "container",
        "client-cert",
        "client-key",
        "font-name",
        "typescript-path",
        "typescript-name",
        "recording-path",
        "recording-name",
    ),
    "sftp": (
        "hostname",
        "port",
        "username",
        "password",
        "private-key",
        "passphrase",
        "host-key",
        "root-directory",
        "server-alive-interval",
    ),
}

_PROTOCOL_PARAM_DEFAULTS: dict[tuple[str, str], Any] = {
    ("vnc", "enable-sftp"): "true",
    ("ssh", "timezone"): None,
}


class GuacamoleAPIError(RuntimeError):
    """Raised when the Guacamole REST API returns an error or invalid response."""

    def __init__(self, message: str, status_code: int | None = None, response_text: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text


def _validate_operation(operation: str) -> None:
    if operation not in _VALID_OPERATIONS:
        raise ValueError(f"Invalid operation '{operation}'. Use 'add' or 'remove'")


def _ensure_list(value: str | list[str]) -> list[str]:
    return [value] if isinstance(value, str) else list(value)


def _build_fields(data: dict | None, keys: tuple[str, ...]) -> dict[str, Any]:
    if not data:
        return {}
    return {key: data.get(key, "") for key in keys}


def _build_fields_with_defaults(data: dict | None, defaults: dict[str, Any]) -> dict[str, Any]:
    if not data:
        return {}
    return {key: data.get(key, default) for key, default in defaults.items()}


class GuacamoleSession:
    """
    Guacamole Session client used to interface with the Apache Guacamole REST API.

    Args:
        host: Base URL of the Guacamole server (e.g. ``https://guacamole.example.com``).
        data_source: Guacamole data source name (e.g. ``mysql`` or ``postgresql``).
        username: Guacamole username.
        password: Guacamole password.
        timeout: Request timeout in seconds (or ``(connect, read)`` tuple).
        verify: TLS certificate verification flag or CA bundle path.
        max_retries: Number of automatic retries for transient GET/HEAD/OPTIONS failures.
        backoff_factor: Exponential backoff factor between retries.
    """

    def __init__(
        self,
        host: str,
        data_source: str,
        username: str,
        password: str,
        timeout: float | tuple[float, float] = DEFAULT_TIMEOUT,
        verify: bool | str = False,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_factor: float = DEFAULT_BACKOFF_FACTOR,
    ) -> None:
        self.host = host.rstrip("/")
        self.username = username
        self.password = password
        self.data_source = data_source
        self.available_data_sources: list[str] = []
        self.token: str = ""
        self.timeout = timeout
        self.verify = verify
        self.session_url = f"{self.host}/api/session/data/{self.data_source}"
        self.tunnels_url = f"{self.host}/api/session/tunnels"

        if self.verify is False:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        self._http = requests.Session()
        retry = Retry(
            total=max_retries,
            connect=max_retries,
            read=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "HEAD", "OPTIONS"}),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self._http.mount("https://", adapter)
        self._http.mount("http://", adapter)

        self.token = self.generate_token()
        self.params = {"token": self.token}

    def __enter__(self) -> GuacamoleSession:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._http.close()

    def _request(
        self,
        method: str,
        url: str,
        *,
        json_data: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        include_token: bool = True,
        timeout: float | tuple[float, float] | None = None,
        _retry_auth: bool = True,
    ) -> Any:
        req_headers = dict(headers or {})
        if include_token and self.token and "Guacamole-Token" not in req_headers:
            req_headers["Guacamole-Token"] = self.token
        if json_data is not None and "Content-Type" not in req_headers:
            req_headers["Content-Type"] = "application/json"

        req_params = dict(self.params) if include_token else None
        effective_timeout = self.timeout if timeout is None else timeout

        response = self._http.request(
            method=method,
            url=url,
            params=req_params,
            json=json_data,
            data=data,
            headers=req_headers or None,
            verify=self.verify,
            timeout=effective_timeout,
        )

        if response.status_code == 401 and include_token and _retry_auth:
            self.token = self.generate_token()
            self.params = {"token": self.token}
            return self._request(
                method,
                url,
                json_data=json_data,
                data=data,
                headers=headers,
                include_token=include_token,
                timeout=timeout,
                _retry_auth=False,
            )

        if not response.ok:
            raise GuacamoleAPIError(
                f"Guacamole API {method} {url} failed with HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
                response_text=response.text,
            )

        if not response.text:
            return ""

        try:
            return json.loads(response.text)
        except json.JSONDecodeError:
            return response.text

    def generate_token(self) -> str:
        """Authenticate against ``/api/tokens`` and return the auth token."""
        payload = self._request(
            "POST",
            f"{self.host}/api/tokens",
            data={"username": self.username, "password": self.password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            include_token=False,
            _retry_auth=False,
        )
        if isinstance(payload, dict) and "authToken" in payload:
            sources = payload.get("availableDataSources")
            if isinstance(sources, list):
                self.available_data_sources = [str(s) for s in sources if s]
            return payload["authToken"]
        raise GuacamoleAPIError(
            f"Guacamole authentication response missing 'authToken': {payload}",
            response_text=str(payload),
        )

    def delete_token(self) -> Any:
        """Invalidate the current session token."""
        return self._request("DELETE", f"{self.host}/api/tokens/{self.token}")

    # ------------------------------------------------------------------
    # Schema & Metadata
    # ------------------------------------------------------------------

    def list_schema_users(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/userAttributes")

    def list_schema_groups(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/userGroupAttributes")

    def list_schema_connections(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/connectionAttributes")

    def list_schema_sharing_profiles(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/sharingProfileAttributes")

    def list_schema_connection_groups(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/connectionGroupAttributes")

    def list_schema_protocols(self) -> Any:
        return self._request("GET", f"{self.session_url}/schema/protocols")

    def list_patches(self) -> Any:
        return self._request("GET", f"{self.host}/api/patches")

    def list_languages(self) -> Any:
        return self._request("GET", f"{self.host}/api/languages")

    def detail_extensions(self) -> Any:
        return self._request("GET", f"{self.host}/api/ext")

    def list_history_users(self) -> Any:
        return self._request("GET", f"{self.session_url}/history/users")

    def list_history_connections(self) -> Any:
        return self._request("GET", f"{self.session_url}/history/connections")

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------

    def _data_url(self, data_source: str | None = None) -> str:
        """Return the base session data URL for ``data_source`` (defaults to primary)."""
        if data_source and data_source != self.data_source:
            return f"{self.host}/api/session/data/{data_source}"
        return self.session_url

    def list_users(self, data_source: str | None = None) -> Any:
        return self._request("GET", f"{self._data_url(data_source)}/users")

    def detail_user(self, username: str, data_source: str | None = None) -> Any:
        return self._request("GET", f"{self._data_url(data_source)}/users/{username}")

    def detail_user_permissions(self, username: str, data_source: str | None = None) -> Any:
        return self._request("GET", f"{self._data_url(data_source)}/users/{username}/permissions")

    def detail_user_effective_permissions(self, username: str) -> Any:
        return self._request("GET", f"{self.session_url}/users/{username}/effectivePermissions")

    def detail_user_groups(self, username: str) -> Any:
        return self._request("GET", f"{self.session_url}/users/{username}/userGroups")

    def detail_user_history(self, username: str) -> Any:
        return self._request("GET", f"{self.session_url}/users/{username}/history")

    def detail_self(self) -> Any:
        return self._request("GET", f"{self.session_url}/users/{self.username}")

    def create_user(
        self,
        username: str,
        password: str,
        attributes: dict | None = None,
    ) -> Any:
        return self._request(
            "POST",
            f"{self.session_url}/users",
            json_data={
                "username": username,
                "password": password,
                "attributes": _build_fields(attributes, _USER_CREATE_ATTRS),
            },
        )

    def update_user(
        self,
        username: str,
        attributes: dict | None = None,
    ) -> Any:
        return self._request(
            "PUT",
            f"{self.session_url}/users/{username}",
            json_data={
                "username": username,
                "attributes": _build_fields_with_defaults(attributes, _USER_UPDATE_ATTRS),
            },
        )

    def update_user_password(
        self,
        username: str,
        oldpassword: str,
        newpassword: str,
    ) -> Any:
        return self._request(
            "PUT",
            f"{self.session_url}/users/{username}/password",
            json_data={"oldPassword": oldpassword, "newPassword": newpassword},
        )

    def update_user_group(
        self,
        username: str,
        groupnames: str | list[str],
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        patch = [{"op": operation, "path": "/", "value": group} for group in _ensure_list(groupnames)]
        return self._request("PATCH", f"{self.session_url}/users/{username}/userGroups", json_data=patch)

    def update_connection_permissions(
        self,
        username: str,
        identifiers: str | list[str],
        operation: str = "add",
        permission: str = "connection",
    ) -> Any:
        _validate_operation(operation)
        path = _USER_CONNECTION_PERMISSION_PATHS.get(permission)
        if not path:
            raise ValueError(f"Invalid permission type '{permission}'")
        patch = [
            {"op": operation, "path": f"{path}{identifier}", "value": "READ"}
            for identifier in _ensure_list(identifiers)
        ]
        return self._request("PATCH", f"{self.session_url}/users/{username}/permissions", json_data=patch)

    def update_user_permissions(
        self,
        username: str,
        permissions: list[str] | str,
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        perm_list = _ensure_list(permissions)
        patch: list[dict[str, str]] = []
        if "UPDATE" in perm_list:
            patch.append({"op": operation, "path": f"/userPermissions/{username}", "value": "UPDATE"})
            perm_list = [p for p in perm_list if p != "UPDATE"]

        for perm in perm_list:
            if perm not in _SYSTEM_PERMISSIONS:
                raise ValueError(f"Invalid permission '{perm}'. Use {list(_SYSTEM_PERMISSIONS)}")
            patch.append({"op": operation, "path": "/systemPermissions", "value": perm})

        return self._request("PATCH", f"{self.session_url}/users/{username}/permissions", json_data=patch)

    def delete_user(self, username: str) -> Any:
        return self._request("DELETE", f"{self.session_url}/users/{username}")

    # ------------------------------------------------------------------
    # User Groups
    # ------------------------------------------------------------------

    def list_usergroups(self) -> Any:
        return self._request("GET", f"{self.session_url}/userGroups")

    def detail_usergroup(self, groupname: str) -> Any:
        return self._request("GET", f"{self.session_url}/userGroups/{groupname}")

    def detail_usergroup_permissions(self, groupname: str) -> Any:
        return self._request("GET", f"{self.session_url}/userGroups/{groupname}/permissions")

    def update_usergroup_member(
        self,
        groupname: str,
        usernames: str | list[str],
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        patch = [{"op": operation, "path": "/", "value": user} for user in _ensure_list(usernames)]
        return self._request("PATCH", f"{self.session_url}/userGroups/{groupname}/memberUsers", json_data=patch)

    def update_usergroup_membergroup(
        self,
        groupname: str,
        member_groups: str | list[str],
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        patch = [{"op": operation, "path": "/", "value": group} for group in _ensure_list(member_groups)]
        return self._request("PATCH", f"{self.session_url}/userGroups/{groupname}/memberUserGroups", json_data=patch)

    def update_usergroup_parentgroup(
        self,
        groupname: str,
        parent_groups: str | list[str],
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        patch = [{"op": operation, "path": "/", "value": group} for group in _ensure_list(parent_groups)]
        return self._request("PATCH", f"{self.session_url}/userGroups/{groupname}/userGroups", json_data=patch)

    def update_usergroup_permissions(
        self,
        groupname: str,
        permissions: list[str] | str,
        operation: str = "add",
    ) -> Any:
        _validate_operation(operation)
        perm_list = _ensure_list(permissions)
        patch: list[dict[str, str]] = []
        for perm in perm_list:
            if perm not in _SYSTEM_PERMISSIONS:
                raise ValueError(f"Invalid permission '{perm}'. Use {list(_SYSTEM_PERMISSIONS)}")
            patch.append({"op": operation, "path": "/systemPermissions", "value": perm})
        return self._request("PATCH", f"{self.session_url}/userGroups/{groupname}/permissions", json_data=patch)

    def update_usergroup_connections(
        self,
        groupname: str,
        identifiers: str | list[str],
        operation: str = "add",
        permission: str = "connection",
    ) -> Any:
        _validate_operation(operation)
        path = _GROUP_CONNECTION_PERMISSION_PATHS.get(permission)
        if not path:
            raise ValueError(f"Invalid permission type '{permission}'")
        patch = [
            {"op": operation, "path": f"{path}{identifier}", "value": "READ"}
            for identifier in _ensure_list(identifiers)
        ]
        return self._request("PATCH", f"{self.session_url}/userGroups/{groupname}/permissions", json_data=patch)

    def create_usergroup(
        self,
        groupname: str,
        disabled: bool = False,
    ) -> Any:
        return self._request(
            "POST",
            f"{self.session_url}/userGroups",
            json_data={
                "identifier": groupname,
                "attributes": {"disabled": "true" if disabled else ""},
            },
        )

    def update_usergroup(
        self,
        groupname: str,
        disabled: bool = False,
    ) -> Any:
        return self._request(
            "PUT",
            f"{self.session_url}/userGroups/{groupname}",
            json_data={
                "identifier": groupname,
                "attributes": {"disabled": "true" if disabled else ""},
            },
        )

    def delete_usergroup(self, groupname: str) -> Any:
        return self._request("DELETE", f"{self.session_url}/userGroups/{groupname}")

    # ------------------------------------------------------------------
    # Tunnels & Active Connections
    # ------------------------------------------------------------------

    def list_tunnels(self) -> Any:
        return self._request("GET", self.tunnels_url)

    def detail_tunnel(self, tunnel_id: str) -> Any:
        return self._request("GET", f"{self.tunnels_url}/{tunnel_id}/protocol")

    def list_active_connections(self) -> Any:
        return self._request("GET", f"{self.session_url}/activeConnections")

    def kill_active_connections(self, uuids: str | list[str]) -> Any:
        patch = [{"op": "remove", "path": f"/{uid}"} for uid in _ensure_list(uuids)]
        return self._request("PATCH", f"{self.session_url}/activeConnections", json_data=patch)

    # ------------------------------------------------------------------
    # Connections
    # ------------------------------------------------------------------

    def list_connections(self) -> Any:
        return self._request("GET", f"{self.session_url}/connections")

    def detail_connection(
        self,
        identifier: str,
        option: str | None = None,
    ) -> Any:
        option_paths = {
            None: f"{self.session_url}/connections/{identifier}",
            "": f"{self.session_url}/connections/{identifier}",
            "parameters": f"{self.session_url}/connections/{identifier}/parameters",
            "history": f"{self.session_url}/connections/{identifier}/history",
            "sharing profiles": f"{self.session_url}/connections/{identifier}/sharingProfiles",
        }
        url = option_paths.get(option)
        if not url:
            raise ValueError(f"Invalid option '{option}'")
        return self._request("GET", url)

    def manage_connection(
        self,
        protocol: str,
        name: str,
        parent_identifier: str = "ROOT",
        identifier: str | None = None,
        parameters: dict | None = None,
        attributes: dict | None = None,
    ) -> Any:
        if protocol not in _PROTOCOL_PARAM_KEYS:
            valid = ", ".join(f"'{p}'" for p in _PROTOCOL_PARAM_KEYS)
            raise ValueError(f"Invalid protocol '{protocol}'. Use {valid}")

        if parameters:
            normalized_params = {
                key: parameters.get(key, _PROTOCOL_PARAM_DEFAULTS.get((protocol, key), ""))
                for key in _PROTOCOL_PARAM_KEYS[protocol]
            }
        else:
            normalized_params = {}

        normalized_attrs = _build_fields(attributes, _CONNECTION_ATTRIBUTES)

        payload: dict[str, Any] = {
            "parentIdentifier": parent_identifier,
            "name": name,
            "protocol": protocol,
            "parameters": normalized_params,
            "attributes": normalized_attrs,
        }

        if identifier:
            payload["identifier"] = identifier
            payload["activeConnections"] = 0
            return self._request("PUT", f"{self.session_url}/connections/{identifier}", json_data=payload)

        return self._request("POST", f"{self.session_url}/connections", json_data=payload)

    def delete_connection(self, identifier: str) -> Any:
        return self._request("DELETE", f"{self.session_url}/connections/{identifier}")

    # ------------------------------------------------------------------
    # Connection Groups
    # ------------------------------------------------------------------

    def list_connection_groups(self) -> Any:
        return self._request("GET", f"{self.session_url}/connectionGroups")

    def list_connection_group_connections(self) -> Any:
        return self._request("GET", f"{self.session_url}/connectionGroups/ROOT/tree")

    def detail_connection_group_connections(self, identifier: str) -> Any:
        return self._request("GET", f"{self.session_url}/connectionGroups/{identifier}/tree")

    def create_connection_group(
        self,
        group_name: str,
        group_type: str = "ORGANIZATIONAL",
        parent_identifier: str = "ROOT",
        attributes: dict | None = None,
    ) -> Any:
        if group_type not in ("ORGANIZATIONAL", "BALANCING"):
            raise ValueError(f"Invalid option '{group_type}'. Use 'ORGANIZATIONAL' or 'BALANCING'.")
        return self._request(
            "POST",
            f"{self.session_url}/connectionGroups",
            json_data={
                "parentIdentifier": parent_identifier,
                "name": group_name,
                "type": group_type,
                "attributes": _build_fields(attributes, _CONNECTION_GROUP_ATTRIBUTES),
            },
        )

    def update_connection_group(
        self,
        identifier: str,
        group_name: str,
        group_type: str = "ORGANIZATIONAL",
        parent_identifier: str = "ROOT",
        attributes: dict | None = None,
    ) -> Any:
        return self._request(
            "PUT",
            f"{self.session_url}/connectionGroups/{identifier}",
            json_data={
                "parentIdentifier": parent_identifier,
                "identifier": identifier,
                "name": group_name,
                "type": group_type,
                "attributes": _build_fields(attributes, _CONNECTION_GROUP_ATTRIBUTES),
            },
        )

    def delete_connection_group(self, identifier: str) -> Any:
        return self._request("DELETE", f"{self.session_url}/connectionGroups/{identifier}")

    # ------------------------------------------------------------------
    # Sharing Profiles
    # ------------------------------------------------------------------

    def list_sharing_profiles(self) -> Any:
        return self._request("GET", f"{self.session_url}/sharingProfiles")

    def detail_sharing_profile(
        self,
        sharing_id: str,
        option: str = "",
    ) -> Any:
        if option not in ("", "parameters"):
            raise ValueError(f"Invalid option '{option}'. Use '' or 'parameters'.")
        url = f"{self.session_url}/sharingProfiles/{sharing_id}"
        if option == "parameters":
            url += "/parameters"
        return self._request("GET", url)

    def create_sharing_profile(
        self,
        primary_identifier: str,
        name: str,
        parameters: dict | None = None,
    ) -> Any:
        return self._request(
            "POST",
            f"{self.session_url}/sharingProfiles",
            json_data={
                "primaryConnectionIdentifier": primary_identifier,
                "name": name,
                "parameters": {"read-only": parameters.get("read-only", "")} if parameters else {},
                "attributes": {},
            },
        )

    def update_sharing_profile(
        self,
        primary_identifier: str,
        name: str,
        identifier: str,
        parameters: dict | None = None,
    ) -> Any:
        return self._request(
            "PUT",
            f"{self.session_url}/sharingProfiles/{identifier}",
            json_data={
                "primaryConnectionIdentifier": primary_identifier,
                "name": name,
                "identifier": identifier,
                "parameters": {"read-only": parameters.get("read-only", "")} if parameters else {},
                "attributes": {},
            },
        )

    def delete_sharing_profile(self, identifier: str) -> Any:
        return self._request("DELETE", f"{self.session_url}/sharingProfiles/{identifier}")


# Backwards-compatible alias matching guacamole-api-wrapper's ``guacamole.session``
session = GuacamoleSession
