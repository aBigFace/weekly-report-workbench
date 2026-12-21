import base64
import json
import unittest
from unittest.mock import MagicMock, patch

from report_workbench.integrations import protocol_login


class ProtocolLoginTest(unittest.TestCase):
    def test_success(self):
        info = base64.b64encode(json.dumps({"AgencyID": 3, "DepartmentID": 6,
            "Realname": "测试", "UserGuid": "user"}).encode("utf-16-le")).decode()
        cookies = [MagicMock(name="cookie") for _ in range(2)]
        for c, name, value in zip(cookies, ("ASP.NET_SessionId", "UserInfo"), ("session", info)):
            c.name, c.value, c.domain = name, value, "bee.ai-paas.com"
        with patch("report_workbench.integrations.protocol_login.requests.Session") as factory:
            session = factory.return_value.__enter__.return_value
            session.cookies = cookies
            session.post.return_value.status_code = 200
            session.post.return_value.json.return_value = {"IsSuccess": True}
            cookie = protocol_login.login("test", "password")
            self.assertIn("UserInfo=", cookie)
            self.assertEqual(session.post.call_args.kwargs["data"]["SubSystemCode"], "System-CRM")

    def test_rejected(self):
        with patch("report_workbench.integrations.protocol_login.requests.Session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.return_value.status_code = 200
            session.post.return_value.json.return_value = {"IsSuccess": False}
            with self.assertRaises(ValueError):
                protocol_login.login("test", "wrong")
