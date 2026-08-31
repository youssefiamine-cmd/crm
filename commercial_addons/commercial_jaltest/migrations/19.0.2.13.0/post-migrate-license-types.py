# Part of the Commercial Jaltest project.
"""Reprise des clés de jaltest_license_type vers la nouvelle liste.

Trucks/AGV/OHW/Marine/Full -> CV/AGV/OHW/MHE/MARINE/UNIVERSITY.

Retirer une valeur d'une Selection ne supprime NI la colonne NI son contenu :
Postgres n'a aucune contrainte dessus. Sans ce script, « trucks » resterait en
base, s'afficherait vide dans le formulaire, et le premier enregistrement qui
renvoie le champ lèverait « Wrong value for res.partner.jaltest_license_type:
'trucks' ». Une donnée invisible qui casse plus tard, chez quelqu'un d'autre.

En post- et non en pre-, contrairement aux deux autres scripts du répertoire :
rien n'est supprimé ici. Le travail consiste à aligner les valeurs stockées sur
la nouvelle liste, ce qui vient après la mise à jour du registre.
"""

import logging

_logger = logging.getLogger(__name__)

NEW_KEYS = ('cv', 'agv', 'ohw', 'mhe', 'marine', 'university')

# agv, ohw et marine gardent leur clé : seul « trucks » est renommé. C'est le
# bénéfice d'avoir laissé les clés en minuscules.
RENAMED = {'trucks': 'cv'}

# « full » signifiait « toutes gammes » et n'a pas d'équivalent dans la
# nouvelle liste. On ne lui en invente pas : la valeur est tracée en clair
# dans jaltest_needs, que le commercial lit, puis le champ est vidé pour
# qu'il la repositionne au prochain appel.
RETIRED = {'full': "Full"}


def migrate(cr, version):
    if not version:
        return

    for old, new in RENAMED.items():
        cr.execute("""
            UPDATE res_partner SET jaltest_license_type = %s
             WHERE jaltest_license_type = %s
        """, (new, old))
        if cr.rowcount:
            _logger.info("jaltest_license_type : %s -> %s sur %s partenaire(s)",
                         old, new, cr.rowcount)

    for old, label in RETIRED.items():
        line = "Ancienne licence : %s (catégorie supprimée)" % label
        cr.execute(r"""
            UPDATE res_partner
               SET jaltest_needs = CASE
                       WHEN jaltest_needs IS NULL OR jaltest_needs = ''
                       THEN %(line)s
                       ELSE jaltest_needs || E'\n' || %(line)s
                   END,
                   jaltest_license_type = NULL
             WHERE jaltest_license_type = %(old)s
        """, {'line': line, 'old': old})
        if cr.rowcount:
            _logger.info(
                "jaltest_license_type : %s retiré de %s partenaire(s), trace "
                "conservée dans jaltest_needs", old, cr.rowcount)

    # Filet : une valeur hors liste ne doit pas survivre en silence.
    cr.execute("""
        SELECT jaltest_license_type, count(*) FROM res_partner
         WHERE jaltest_license_type IS NOT NULL
           AND jaltest_license_type NOT IN %s
         GROUP BY 1
    """, (NEW_KEYS,))
    for value, count in cr.fetchall():
        _logger.warning(
            "jaltest_license_type : %s enregistrement(s) portent encore "
            "« %s », hors de la nouvelle liste — à corriger à la main.",
            count, value)
