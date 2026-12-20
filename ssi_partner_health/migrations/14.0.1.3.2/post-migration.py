# Copyright 2026 OpenSynergy Indonesia
# Copyright 2026 PT. Simetri Sinergi Indonesia
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
#
# Migration: 14.0.1.3.1 -> 14.0.1.3.2
#
# Changes: the latest-measurement computes on res.partner (height,
#          weight, head_circumference) used to take the first record of
#          the One2many, which follows insertion order in the cache
#          instead of the model order. Stored values could therefore
#          end up holding an older measurement. The compute bodies are
#          fixed, but Odoo does not recompute stored fields because a
#          method body changed, so this script marks them for
#          recomputation on partners with more than one measurement.

import logging

from openupgradelib import openupgrade

_logger = logging.getLogger(__name__)

MEASUREMENT_TABLES = (
    "partner_height",
    "partner_weight",
    "partner_head_circumference",
)
GROUP = ["height", "weight", "head_circumference"]


@openupgrade.migrate()
def migrate(env, version):
    """Recompute the latest-measurement fields on affected partners.

    :param env: the migration environment
    :param version: the version being migrated to (unused)
    :return: nothing; recomputes ``height``, ``weight`` and
        ``head_circumference`` on partners with several measurements
    """
    partner_ids = set()
    for table in MEASUREMENT_TABLES:
        # Table names come from the constant above, never from input.
        env.cr.execute(  # pylint: disable=sql-injection
            "SELECT partner_id FROM %s "  # nosec B608
            "GROUP BY partner_id HAVING COUNT(*) > 1" % table
        )
        partner_ids.update(row[0] for row in env.cr.fetchall())
    # Raw SQL above does not tell the ORM anything, but the cache must
    # not feed stale One2many content into the recomputation.
    env["res.partner"].invalidate_cache()
    partners = (
        env["res.partner"]
        .with_context(active_test=False)
        .browse(sorted(partner_ids))
        .exists()
    )
    for fname in GROUP:
        env.add_to_compute(partners._fields[fname], partners)
    partners.flush(GROUP)
    _logger.info("Recomputed %s on %s partner(s).", ", ".join(GROUP), len(partners))
