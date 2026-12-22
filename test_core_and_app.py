"""Core singleton, the web pages, the HTML they produce, and code-quality rules (NFR-02, NFR-03, NFR-05)."""
import ast
import re
import threading
import unittest
from html.parser import HTMLParser
from pathlib import Path

from app import SHFTApp
from controllers.result import Session
from core import Core
from tests.support import DatabaseTestCase, PASSWORD, day, load_fixture

ROOT = Path(__file__).resolve().parent.parent
VOID = {"meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "embed", "wbr"}


# the Core singleton
class TestCoreSingleton(DatabaseTestCase):
    def test_asking_twice_gives_the_same_object(self):
        self.assertIs(Core(), Core())
        self.assertIs(Core.instance(), Core())

    def test_many_threads_still_get_one_instance(self):
        found = []
        barrier = threading.Barrier(20)

        def ask():
            barrier.wait()
            found.append(id(Core.instance()))

        threads = [threading.Thread(target=ask) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(set(found)), 1)

    def test_reset_makes_a_new_instance(self):
        first = Core.instance()
        Core.reset()
        second = Core.instance()
        self.assertIsNot(first, second)
        second.configure(db_settings=self.settings, backup_dir=self.backup_dir)

    def test_it_holds_the_shared_services(self):
        core = Core.instance()
        self.assertIs(core.calc, Core().calc)
        self.assertIs(core.reports.calc, core.calc)
        self.assertEqual(core.version, "1.0.0")

    def test_configure_changes_the_settings_for_everybody(self):
        core = Core.instance()
        self.assertEqual(core.db_settings["database"], self.settings["database"])
        self.assertEqual(core.new_database().settings["database"], self.settings["database"])

    def test_build_makes_controllers_that_share_one_connection(self):
        session = Session()
        db = Core.instance().new_database()
        self.addCleanup(db.close)
        parts = Core.instance().build(session, db)
        for name in ("auth", "health", "insight", "history", "engagement"):
            self.assertTrue(hasattr(parts, name), name)
        self.assertIs(parts.health.session, session)
        self.assertIs(parts.health.engagement, parts.engagement)
        self.assertIs(parts.insight.db, parts.auth.db)

    def test_two_requests_never_share_a_login(self):
        first, second = self.stack(), self.stack(login=False)
        self.assertTrue(first.session.is_logged_in)
        self.assertFalse(second.session.is_logged_in)

    def test_health_check_and_uptime(self):
        status = Core.instance().health_check()
        self.assertEqual((status["status"], status["database"]), ("ok", True))
        self.assertGreaterEqual(status["uptime_seconds"], 0)

    def test_health_check_reports_a_missing_database_server(self):
        core = Core.instance()
        good = dict(core.db_settings)
        try:
            core.configure(db_settings={**good, "port": 1})
            status = core.health_check()
        finally:
            core.configure(db_settings=good)
        self.assertEqual((status["status"], status["database"]), ("degraded", False))


# the HTML
class PageChecker(HTMLParser):
    """Collects simple facts about one page and complains about broken markup."""

    def __init__(self):
        super().__init__()
        self.stack, self.problems = [], []
        self.h1 = 0
        self.ids, self.label_for = set(), set()
        self.forms = []  # [method, has_token]
        self.inputs_needing_labels = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "img" and not a.get("alt"):
            self.problems.append("img without alt")
        if tag == "label" and "for" in a:
            self.label_for.add(a["for"])
        if tag == "form":
            self.forms.append([a.get("method", "get").lower(), False])
        if tag == "input" and a.get("name") == "csrf_token" and self.forms:
            self.forms[-1][1] = True
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "checkbox", "radio") \
                and a.get("id"):
            self.inputs_needing_labels.append(a["id"])
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.problems.append(f"unexpected </{tag}> (open: {self.stack[-3:]})")
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()

    def finish(self):
        if self.stack:
            self.problems.append(f"unclosed tags: {self.stack}")
        if self.h1 != 1:
            self.problems.append(f"{self.h1} h1 headings")
        for wanted in self.inputs_needing_labels:
            if wanted not in self.label_for:
                self.problems.append(f"input #{wanted} has no label")
        for method, has_token in self.forms:
            if method == "post" and not has_token:
                self.problems.append("a POST form without a csrf_token")
        return self.problems


def check_html(html):
    """Problems found in a page (an empty list means it looks fine)."""
    checker = PageChecker()
    checker.feed(html)
    problems = checker.finish()
    for bad in ("{{", "{%", ">None<", "undefined", "Traceback"):
        if bad in html:
            problems.append(f"page contains {bad!r}")
    return problems


class WebCase(DatabaseTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = SHFTApp(db_settings=cls.settings, backup_dir=cls.backup_dir)
        cls.app.flask.config["TESTING"] = True

    def setUp(self):
        self.client = self.app.flask.test_client()
        self.owner = self.stack()
        load_fixture(self.owner)
        self.login(self.client, self.owner.username)

    def token(self, client):
        client.get("/login")
        with client.session_transaction() as session:
            return session["csrf"]

    def login(self, client, username, password=PASSWORD):
        response = client.post("/login", data={"csrf_token": self.token(client), "username": username,
                                               "password": password}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return response

    def post(self, url, client=None, **data):
        client = client or self.client
        return client.post(url, data={"csrf_token": self.token(client), **data}, follow_redirects=True)

    def text(self, url, client=None):
        response = (client or self.client).get(url)
        self.assertEqual(response.status_code, 200, url)
        return response.get_data(as_text=True)


PAGES = ["/", "/?date=" + day(-2), "/log/steps", "/log/exercise", "/log/water", "/log/sleep", "/log/weight",
         "/log/calories", "/goals", "/history", "/history?kind=exercise&q=run", "/reminders", "/streaks",
         "/badges", "/reports", "/reports?kind=monthly", "/charts?metric=steps&days=7",
         "/charts?metric=weight&days=30", "/targets", "/profile"]


class TestPages(WebCase):
    def test_every_page_opens_and_the_html_is_sound(self):
        for url in PAGES:
            self.assertEqual(check_html(self.text(url)), [], url)

    def test_the_login_and_register_pages_are_sound(self):
        anonymous = self.app.flask.test_client()
        for url in ("/login", "/register"):
            self.assertEqual(check_html(self.text(url, anonymous)), [], url)

    def test_pages_that_need_data_show_it(self):
        self.assertIn("Wellness Score: 89 / 100", self.text("/"))
        self.owner.insight.create_goal("total_steps", "9000", day(9))
        self.assertIn("Walk N total steps", self.text("/goals"))
        self.assertIn("Running", self.text("/history"))
        self.assertIn("First Log", self.text("/badges"))
        self.assertIn("Current streak", self.text("/streaks"))

    def test_the_charts_page_draws_the_chart_into_the_page(self):
        self.assertIn("data:image/png;base64,", self.text("/charts?metric=steps&days=7"))

    def test_the_dashboard_moves_between_days(self):
        page = self.text("/?date=" + day(-2))
        self.assertIn(day(-2), page)
        self.assertNotIn("Today's challenge", page)
        self.assertIn("Previous", page)

    def test_a_bad_date_does_not_break_the_dashboard(self):
        self.assertIn("Dashboard", self.client.get("/?date=garbage", follow_redirects=True).get_data(as_text=True))

    def test_unknown_pages_give_a_friendly_404(self):
        self.assertEqual(self.client.get("/nope").status_code, 404)

    def test_the_main_menu_links_every_area(self):
        page = self.text("/")
        for label in ("Goals", "History", "Reminders", "Streaks", "Badges", "Reports", "Charts"):
            self.assertIn(f">{label}</a>", page)


class TestAccessAndSafety(WebCase):
    def test_pages_need_a_login(self):
        anonymous = self.app.flask.test_client()
        for url in PAGES[1:] + ["/goals", "/reminders"]:
            response = anonymous.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/login", response.headers["Location"])

    def test_the_reminder_poll_answers_401_to_a_script_that_is_logged_out(self):
        response = self.app.flask.test_client().get("/api/reminders/due")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.get("/api/reminders/due").get_json(), [])

    def test_the_health_page_needs_no_login(self):
        response = self.app.flask.test_client().get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_a_form_without_the_token_saves_nothing(self):
        self.client.get("/log/water")
        before = self.owner.db.fetch_one("SELECT COUNT(*) AS n FROM water WHERE user_id = %s", (self.owner.uid,))["n"]
        response = self.client.post("/log/water", data={"amount": "500"}, follow_redirects=True)
        self.assertIn("expired", response.get_data(as_text=True))
        after = self.owner.db.fetch_one("SELECT COUNT(*) AS n FROM water WHERE user_id = %s", (self.owner.uid,))["n"]
        self.assertEqual(before, after)

    def test_logout_ends_the_session(self):
        self.post("/logout")
        self.assertEqual(self.client.get("/goals").status_code, 302)

    def test_another_users_record_pages_are_not_found(self):
        other = self.app.flask.test_client()
        stranger = self.stack()
        self.login(other, stranger.username)
        record = self.owner.history.list_history("steps").data["rows"][0]["id"]
        for url in (f"/history/steps/{record}/edit", f"/history/steps/{record}/delete"):
            self.assertEqual(other.get(url).status_code, 404, url)
        self.assertEqual(other.post(f"/history/steps/{record}/delete", data={"csrf_token": self.token(other)}).status_code, 404)

    def test_the_page_escapes_what_users_type(self):
        self.owner.health.save_exercise("", "Running", "30", "Light", "<script>alert(1)</script>")
        page = self.text("/history")
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)


class TestWebActions(WebCase):
    def test_log_steps_then_see_it_on_the_dashboard(self):
        self.post("/log/steps", date=day(-3), steps="4321")
        self.assertIn("4,321", self.text("/?date=" + day(-3)))

    def test_deleting_asks_first_and_cancel_changes_nothing(self):
        record = self.owner.history.list_history("water").data["rows"][0]["id"]
        page = self.text(f"/history/water/{record}/delete")
        self.assertIn("Yes, delete", page)
        self.assertIn("Cancel", page)
        self.assertIsNotNone(self.owner.history.get_record("water", record))  # the page alone deleted nothing
        self.post(f"/history/water/{record}/delete")
        self.assertIsNone(self.owner.history.get_record("water", record))

    def test_edit_a_record_through_the_page(self):
        record = self.owner.history.list_history("steps").data["rows"][0]
        self.post(f"/history/steps/{record['id']}/edit", date=record["date"], steps="777")
        self.assertEqual(self.owner.history.get_record("steps", record["id"])["step_count"], 777)

    def test_a_bad_edit_shows_the_message_and_keeps_the_record(self):
        record = self.owner.history.list_history("steps").data["rows"][0]
        response = self.post(f"/history/steps/{record['id']}/edit", date=record["date"], steps="abc")
        self.assertIn("Steps must be a whole number", response.get_data(as_text=True))
        self.assertEqual(self.owner.history.get_record("steps", record["id"])["step_count"], 8200)

    def test_create_edit_and_delete_a_goal(self):
        self.post("/goals", goal_type="total_steps", target="20000", deadline=day(40))
        goal_id = self.owner.insight.list_goals().data["goals"][0]["goal_id"]
        self.post(f"/goals/{goal_id}/edit", target="30000", deadline=day(50))
        self.assertEqual(self.owner.insight.get_goal(goal_id)["target_value"], 30000)
        self.post(f"/goals/{goal_id}/delete")
        self.assertIsNone(self.owner.insight.get_goal(goal_id))

    def test_a_goal_with_a_past_deadline_shows_the_error(self):
        response = self.post("/goals", goal_type="total_steps", target="20000", deadline=day(-1))
        self.assertIn("Deadline must be in the future", response.get_data(as_text=True))

    def test_reminders_page_actions(self):
        self.post("/reminders", title="Stretch", time="07:30", repeat="days", days=["Mon", "Fri"], category="Exercise")
        reminder = self.owner.engagement.list_reminders()[0]
        self.assertEqual(reminder["repeat_days"], "Mon,Fri")
        self.post(f"/reminders/{reminder['reminder_id']}/toggle", enabled="no")
        self.assertEqual(self.owner.engagement.get_reminder(reminder["reminder_id"])["is_enabled"], 0)
        reply = self.client.post(f"/reminders/{reminder['reminder_id']}/respond", data={
            "csrf_token": self.token(self.client), "action": "snooze"}, headers={"X-Requested-With": "fetch"})
        self.assertEqual(reply.get_json()["ok"], True)
        self.post(f"/reminders/{reminder['reminder_id']}/delete")
        self.assertEqual(self.owner.engagement.list_reminders(), [])

    def test_the_popup_script_and_dialog_are_on_every_page(self):
        page = self.text("/")
        self.assertIn('id="reminder-dialog"', page)
        self.assertIn("data-reminders-url", page)
        self.assertIn('data-poll-seconds="30"', page)

    def test_accept_the_challenge(self):
        fresh = self.app.flask.test_client()
        newcomer = self.stack()
        self.login(fresh, newcomer.username)
        self.assertIn("Start simple", self.text("/", fresh))
        self.post("/challenge/accept", client=fresh)
        self.assertIn("Accepted", self.text("/", fresh))

    def test_a_challenge_is_completed_when_the_day_already_reached_it(self):
        self.assertIn("Completed", self.text("/"))  # the fixture day already has 40 active minutes

    def test_choose_a_streak_rule(self):
        self.post("/streaks", criterion="steps_70")
        self.assertEqual(self.owner.users.get_profile(self.owner.uid)["streak_criterion"], "steps_70")

    def test_report_and_chart_downloads(self):
        text = self.client.get("/reports/download?kind=weekly")
        self.assertEqual(text.mimetype, "text/plain")
        self.assertIn("attachment", text.headers["Content-Disposition"])
        self.assertIn("progress report", text.get_data(as_text=True))
        png = self.client.get("/charts/download?metric=steps&days=7")
        self.assertEqual(png.mimetype, "image/png")
        self.assertTrue(png.data.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/charts/download?metric=steps&days=5").status_code, 400)

    def test_a_badge_popup_appears_after_a_save(self):
        fresh = self.app.flask.test_client()
        newcomer = self.stack()
        newcomer.complete_profile()
        self.login(fresh, newcomer.username)
        page = self.post("/log/steps", client=fresh, steps="100").get_data(as_text=True)
        self.assertIn("Achievement unlocked", page)
        self.assertIn('id="badge-dialog"', page)


# code quality (NFR-05)
SOURCE_FOLDERS = ("models", "services", "controllers", "views")
ROOT_MODULES = ("core.py", "app.py", "db_manager.py", "config.py", "main.py", "seed_data.py")


def source_files():
    files = [p for folder in SOURCE_FOLDERS for p in (ROOT / folder).glob("*.py") if p.name != "__init__.py"]
    return files + [ROOT / name for name in ROOT_MODULES]


def imports_of(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


class TestMvcBoundariesAndQuality(unittest.TestCase):
    def test_views_import_no_database_code_and_no_models(self):
        for path in (ROOT / "views").glob("*.py"):
            names = imports_of(path)
            for forbidden in ("mysql", "models", "db_manager"):
                self.assertNotIn(forbidden, names, path.name)

    def test_controllers_have_no_flask_and_no_sql(self):
        sql = re.compile(r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM|CREATE TABLE)\b")
        for path in (ROOT / "controllers").glob("*.py"):
            self.assertNotIn("flask", imports_of(path), path.name)
            self.assertNotIn("mysql", imports_of(path), path.name)
            self.assertIsNone(sql.search(path.read_text(encoding="utf-8")), path.name)

    def test_models_and_services_never_import_flask(self):
        for folder in ("models", "services"):
            for path in (ROOT / folder).glob("*.py"):
                self.assertNotIn("flask", imports_of(path), path.name)

    def test_services_never_touch_the_database(self):
        for path in (ROOT / "services").glob("*.py"):
            self.assertFalse({"mysql", "models", "db_manager"} & imports_of(path), path.name)

    def test_the_code_has_at_least_five_modules_with_separate_jobs(self):
        self.assertGreaterEqual(len({p.parent.name for p in source_files()}), 5)

    def test_every_public_function_class_and_module_has_a_docstring(self):
        for path in source_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.assertTrue(ast.get_docstring(tree), f"{path.name}: module docstring")
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                    self.assertTrue(ast.get_docstring(node), f"{path.name}:{node.name}")

    def test_no_function_is_longer_than_fifty_lines(self):
        for path in source_files():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.FunctionDef):
                    length = node.end_lineno - node.lineno + 1
                    self.assertLessEqual(length, 50, f"{path.name}:{node.name} has {length} lines")


if __name__ == "__main__":
    unittest.main()
