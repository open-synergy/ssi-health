# Copyright 2026 OpenSynergy Indonesia
# Copyright 2026 PT. Simetri Sinergi Indonesia
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo_yaml_test import YamlTransactionCase

from odoo.tests import Form, tagged

# (summary field, One2many field, older value, newer value). The values
# are exactly representable as floats, so they are compared with ``==``.
MEASUREMENTS = (
    ("height", "height_ids", 140.0, 150.0),
    ("weight", "weight_ids", 30.5, 35.25),
    ("head_circumference", "head_circumference_ids", 48.5, 50.0),
)


@tagged("post_install", "-at_install")
class TestResPartnerBodyMeasurement(YamlTransactionCase):
    """Cover the latest-measurement computes on ``res.partner``."""

    def test_res_partner_body_measurement(self):
        """Run the YAML scenarios of the latest-measurement computes."""
        self.run_yaml_scenario("test_data_res_partner_body_measurement.yaml")

    def setUp(self):
        """Create a health user and a private primary form view.

        The base class does not provide ``cls.env``, so the fixtures
        live in ``setUp``. The view is created inside the test
        transaction and is rolled back with it, and its priority is
        high (low precedence) so no other test picks it as the default
        form of ``res.partner``.
        """
        super().setUp()
        group_user = self.env.ref("base.group_user")
        group_contact = self.env.ref("base.group_partner_manager")
        group_health = self.env.ref("ssi_partner_health.partner_health_group")
        self.user_health = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Measurement Form User",
                    "login": "measurement_form@example.com",
                    "groups_id": [
                        (6, 0, [group_user.id, group_contact.id, group_health.id])
                    ],
                }
            )
        )
        self.form_view = self.env["ir.ui.view"].create(
            {
                "name": "res.partner.measurement.test.form",
                "model": "res.partner",
                "type": "form",
                "mode": "primary",
                "priority": 99,
                "arch": """
                    <form>
                        <field name="name" />
                        <field name="height" />
                        <field name="weight" />
                        <field name="head_circumference" />
                        <field name="height_ids">
                            <tree editable="bottom">
                                <field name="date" />
                                <field name="value" />
                            </tree>
                        </field>
                        <field name="weight_ids">
                            <tree editable="bottom">
                                <field name="date" />
                                <field name="value" />
                            </tree>
                        </field>
                        <field name="head_circumference_ids">
                            <tree editable="bottom">
                                <field name="date" />
                                <field name="value" />
                            </tree>
                        </field>
                    </form>
                """,
            }
        )

    def _new_form(self, partner=None):
        """Open the test form view as the health user.

        :param partner: partner to edit, or ``None`` to create one.
        :return: the ``Form`` object bound to the test view.
        """
        obj_partner = self.env["res.partner"].with_user(self.user_health)
        return Form(partner or obj_partner, view=self.form_view)

    def _add_line(self, form, o2m_field, day, value):
        """Add one unsaved measurement line to a form.

        :param form: the ``Form`` object to change.
        :param o2m_field: name of the measurement One2many field.
        :param day: measurement date as a string.
        :param value: measured value.
        :return: nothing; the form onchange recomputes the summary.
        """
        with getattr(form, o2m_field).new() as line:
            line.date = day
            line.value = value

    def test_form_new_lines_same_date_last_added_wins(self):
        """Two unsaved lines on the same date give the last one added.

        Pure Python test, trigger P12 (L-20: ``action: form`` has no
        ``view`` key, and the compute only runs on ``NewId`` records
        in a view that shows the summary field with its list). The
        summary is read before ``save()`` on purpose. With the sort key
        ``(r.date, r.id)`` the two keys differ only by a ``NewId``,
        which has no ordering in Odoo 14, so the form raises
        ``TypeError``.
        """
        for summary, o2m_field, older, newer in MEASUREMENTS:
            with self.subTest(field=summary):
                form = self._new_form()
                form.name = "Same Date Partner %s" % summary
                self._add_line(form, o2m_field, "2024-03-01", older)
                self._add_line(form, o2m_field, "2024-03-01", newer)
                self.assertEqual(getattr(form, summary), newer)

    def test_form_saved_line_and_new_line_same_date(self):
        """An unsaved line beats a saved one on the same date.

        Pure Python test, trigger P12 (L-20). The saved line has an
        ``int`` id and the new one a ``NewId``, which cannot be
        compared in Odoo 14, so the old sort key raised ``TypeError``.
        After ``save()`` the new line has the greater id and still wins.
        """
        for summary, o2m_field, older, newer in MEASUREMENTS:
            with self.subTest(field=summary):
                partner = self.env["res.partner"].create(
                    {
                        "name": "Saved Line Partner %s" % summary,
                        o2m_field: [(0, 0, {"date": "2024-03-01", "value": older})],
                    }
                )
                form = self._new_form(partner.with_user(self.user_health))
                self._add_line(form, o2m_field, "2024-03-01", newer)
                self.assertEqual(getattr(form, summary), newer)
                form.save()
                partner.invalidate_cache()
                self.assertEqual(getattr(partner, summary), newer)

    def test_form_new_lines_newest_date_added_first(self):
        """The newest date wins even when it was added first.

        Pure Python test, trigger P12 (L-20). The dates differ, so the
        sort key never reaches the ``NewId`` part; this guards the date
        ordering of the unsaved lines in a form.
        """
        for summary, o2m_field, older, newer in MEASUREMENTS:
            with self.subTest(field=summary):
                form = self._new_form()
                form.name = "Date Order Partner %s" % summary
                self._add_line(form, o2m_field, "2024-06-01", newer)
                self._add_line(form, o2m_field, "2024-01-01", older)
                self.assertEqual(getattr(form, summary), newer)
