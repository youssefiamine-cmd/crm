# Part of the Commercial Jaltest project.
"""Met de côté jaltest_license_type avant que sa colonne ne disparaisse.

Le champ Selection est remplacé par un Many2many : la colonne sera supprimée
par la mise à jour du registre, et retirer un champ supprime réellement sa
colonne dans ce module (vérifié contre information_schema).

Ni la table de relation ni le catalogue des gammes n'existent encore à cet
instant — le registre ne connaît pas le nouveau modèle et le fichier de
données n'a pas été chargé. D'où la table tampon, relue par le script post-
une fois les deux en place. C'est le même principe que le script 19.0.2.1.0,
qui crée à la main les colonnes dont le registre ignore encore l'existence.
"""

import logging

_logger = logging.getLogger(__name__)

BACKUP = 'commercial_jaltest_licence_backup'


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'res_partner'
           AND column_name = 'jaltest_license_type'
    """)
    if not cr.fetchone():
        _logger.info("jaltest_license_type absent : rien à mettre de côté.")
        return

    cr.execute(f'DROP TABLE IF EXISTS {BACKUP}')
    cr.execute(f"""
        CREATE TABLE {BACKUP} AS
        SELECT id AS partner_id, jaltest_license_type AS code
          FROM res_partner
         WHERE jaltest_license_type IS NOT NULL
    """)
    cr.execute(f'SELECT count(*) FROM {BACKUP}')
    _logger.info("jaltest_license_type : %s valeur(s) mises de côté dans %s",
                 cr.fetchone()[0], BACKUP)
