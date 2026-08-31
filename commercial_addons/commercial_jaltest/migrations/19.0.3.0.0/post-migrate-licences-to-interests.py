# Part of the Commercial Jaltest project.
"""Reverse la table tampon dans la relation Many2many, puis la supprime.

À cet instant le modèle jaltest.interest existe, le fichier de données a créé
les six gammes du catalogue, et la table de relation a été créée par
_auto_init. Les trois conditions manquaient au moment du script pre-.
"""

import logging

_logger = logging.getLogger(__name__)

BACKUP = 'commercial_jaltest_licence_backup'
# Nom déclaré explicitement sur le champ (models/res_partner.py) : le script
# n'a donc pas à reproduire la règle de dérivation d'Odoo.
REL = 'res_partner_jaltest_interest_rel'


def migrate(cr, version):
    if not version:
        return

    cr.execute("SELECT to_regclass(%s)", (BACKUP,))
    if not cr.fetchone()[0]:
        _logger.info("Aucune table tampon : rien à reverser.")
        return

    # Les gammes sont retrouvées par leur xml_id, stable, et non par leur
    # libellé, qui peut être renommé.
    cr.execute("""
        SELECT name, res_id FROM ir_model_data
         WHERE module = 'commercial_jaltest' AND model = 'jaltest.interest'
    """)
    by_xmlid = dict(cr.fetchall())

    cr.execute(f'SELECT partner_id, code FROM {BACKUP}')
    linked, orphans = 0, {}
    for partner_id, code in cr.fetchall():
        interest_id = by_xmlid.get('interest_%s' % code)
        if not interest_id:
            orphans[code] = orphans.get(code, 0) + 1
            continue
        cr.execute(
            f'INSERT INTO {REL} (partner_id, interest_id) VALUES (%s, %s) '
            f'ON CONFLICT DO NOTHING', (partner_id, interest_id))
        linked += cr.rowcount

    _logger.info("jaltest_interest_ids : %s lien(s) créé(s) depuis l'ancien "
                 "champ Selection", linked)
    for code, count in orphans.items():
        _logger.warning(
            "%s partenaire(s) portaient « %s », sans gamme correspondante au "
            "catalogue — valeur perdue, à repositionner à la main.",
            count, code)

    cr.execute(f'DROP TABLE {BACKUP}')
