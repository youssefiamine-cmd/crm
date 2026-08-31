# Part of the Commercial Jaltest project.
"""Remonte le contact secondaire du dossier vers la fiche partenaire.

commercial_deal.secondary_contact_id était une colonne propre au dossier. Le
champ devient un reflet de res_partner.secondary_contact_id : la colonne va
donc disparaître. On recopie d'abord sa valeur sur le partenaire quand celui-ci
n'en a pas déjà un, pour ne rien perdre au passage.
"""


def _column_exists(cr, table, column):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
    """, (table, column))
    return bool(cr.fetchone())


def migrate(cr, version):
    if not version:
        return
    if not _column_exists(cr, 'commercial_deal', 'secondary_contact_id'):
        return

    cr.execute("""
        UPDATE res_partner p
           SET secondary_contact_id = d.secondary_contact_id
          FROM commercial_deal d
         WHERE d.partner_id = p.id
           AND d.secondary_contact_id IS NOT NULL
           AND p.secondary_contact_id IS NULL
           -- un partenaire qui se désignerait lui-même n'apporte rien
           AND d.secondary_contact_id != p.id
    """)
