import unittest
from report_workbench.integrations.user_profile import ProfileParser


class ProfileTest(unittest.TestCase):
    def test_fields(self):
        p = ProfileParser()
        p.feed("""<div><img src="UserUploadFiles/UserIcon/test.png?Version=1">
        <span style="font-weight:bold">测试</span>
        <div style="position:absolute">已转正</div>
        <div>性别：男</div><div>岗位：工程师</div></div>""")
        self.assertEqual((p.name, p.status, p.gender, p.position), ("测试", "已转正", "男", "工程师"))
        self.assertEqual(p.avatar, "UserUploadFiles/UserIcon/test.png")

    def test_external_avatar_rejected(self):
        p = ProfileParser()
        p.feed('<img src="https://example.com/private.png">')
        self.assertEqual(p.avatar, "")
