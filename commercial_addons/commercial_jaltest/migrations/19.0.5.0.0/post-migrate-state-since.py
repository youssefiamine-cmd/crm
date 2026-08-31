# Part of the Commercial Jaltest project.
"""Amorce state_since sur les dossiers antérieurs au champ.

En post- et non en pre-, contrairement à ce que prévoyait le plan : un script
pre- s'exécute AVANT la mise à jour du registre, donc avant la création de la
colonne state_since — l'UPDATE y lèverait UndefinedColumn. Rien n'est supprimé
ici, il n'y a donc aucune course avec la mise à jour du registre à éviter ;
même raisonnement que 19.0.2.13.0/post-migrate-license-types.py.

La valeur reprise est write_date, et c'est une APPROXIMATION : write_date est
la date de la dernière écriture quelle qu'elle soit, pas celle du dernier
changement d'état. Un dossier modifié hier pour une faute de frappe paraîtra
donc « entré dans l'étape hier ». C'est écrit dans le journal, dossier par
dossier compté, parce qu'une donnée approchée qui ne se présente pas comme
telle est pire qu'une donnée absente : la carte affichera une ancienneté
crédible et fausse. Les valeurs se corrigent d'elles-mêmes au premier vrai
changement d'état.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    # WHERE state_since IS NULL : les dossiers créés après la mise à jour ont
    # déjà leur tampon, posé par create(). Le filtre les protège d'une reprise
    # qui les vieillirait de leur write_date.
    cr.execute("""
        UPDATE commercial_deal
           SET state_since = write_date
         WHERE state_since IS NULL
    """)
    if cr.rowcount:
        _logger.info(
            "state_since : %s dossier(s) amorcés depuis write_date. Valeur "
            "APPROCHÉE — write_date date la dernière écriture, pas le dernier "
            "changement d'état. Elle sera exacte dès le prochain changement "
            "d'étape de chaque dossier.", cr.rowcount)

    # Filet : un dossier sans tampon se lirait « 0 jour dans l'étape », donc
    # comme un dossier tout neuf. Ne doit pas passer en silence.
    cr.execute("SELECT count(*) FROM commercial_deal WHERE state_since IS NULL")
    remaining = cr.fetchone()[0]
    if remaining:
        _logger.warning(
            "state_since : %s dossier(s) restent sans tampon (write_date nul) "
            "et s'afficheront « 0 j. dans cette étape ».", remaining)
