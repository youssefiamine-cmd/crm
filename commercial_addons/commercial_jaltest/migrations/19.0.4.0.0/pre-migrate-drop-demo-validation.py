# Part of the Commercial Jaltest project.
"""Retire l'étape de validation de la démonstration.

Le déclencheur de la planification passe de demo_validated à demo_requested :
l'agenda continue de se remplir, seule l'approbation intermédiaire disparaît.
Elle modélisait un circuit qui n'existe pas dans cette organisation, où seul le
commercial utilise le module.

Trois colonnes disparaissent — retirer un champ supprime réellement sa colonne
ici. Ce qui est perdu, en clair : le drapeau de validation, sa date et son
auteur, sur les fiches concernées. Le script les nomme dans le journal avant de
les laisser partir, faute de quoi l'information ne serait plus nulle part.

**Rien n'est perdu de ce qui compte** : toute fiche validée porte aussi
demo_requested = True, la case qui survit. Et les démonstrations déjà créées
sont des enregistrements commercial.demo — elles et leurs événements d'agenda
ne sont pas touchés, aucune cascade ne part de res_partner vers elles.

Le script ne planifie rien rétroactivement : la création d'une démonstration
suit une écriture qui contient demo_requested, pas une mise à jour de module.
"""

import logging

_logger = logging.getLogger(__name__)

DROPPED = ('demo_validated', 'demo_validation_date', 'demo_validated_by')


def _column_exists(cr, table, column):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
    """, (table, column))
    return bool(cr.fetchone())


def migrate(cr, version):
    if not version:
        return

    if not _column_exists(cr, 'res_partner', 'demo_validated'):
        _logger.info("demo_validated absent : rien à consigner.")
        return

    cr.execute("""
        SELECT p.id, p.name, p.demo_requested, p.demo_validation_date,
               COALESCE(u.login, '(inconnu)')
          FROM res_partner p
          LEFT JOIN res_users u ON u.id = p.demo_validated_by
         WHERE p.demo_validated IS TRUE
         ORDER BY p.id
    """)
    rows = cr.fetchall()
    _logger.info(
        "Validation de démonstration retirée : %s fiche(s) portaient "
        "demo_validated = True.", len(rows))
    for partner_id, name, requested, validated_on, login in rows:
        _logger.info(
            "  id=%s « %s » — validée le %s par %s ; demo_requested reste %s",
            partner_id, name, validated_on, login, requested)

    # Les démonstrations déjà planifiées, pour mémoire : elles survivent.
    cr.execute("""
        SELECT count(*) FROM commercial_demo
         WHERE auto_created IS TRUE AND state = 'draft'
    """)
    _logger.info(
        "  %s démonstration(s) auto-créées en brouillon sont conservées, "
        "avec leurs événements d'agenda.", cr.fetchone()[0])

    # Les colonnes elles-mêmes partent avec la mise à jour du registre : rien
    # à supprimer à la main ici, seulement à consigner avant.
