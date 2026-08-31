# Part of the Commercial Jaltest project.
from odoo import fields, models


class JaltestInterest(models.Model):
    """Gamme Jaltest : CV, AGV, OHW, MHE, MARINE, UNIVERSITY, et ce que le
    catalogue ajoutera ensuite.

    Catalogue en données et non en Selection : ajouter une gamme redevient un
    enregistrement, pas une modification de code suivie d'une migration. Et
    surtout, une ligne du fichier client en porte souvent plusieurs.
    """
    _name = 'jaltest.interest'
    _description = "Gamme Jaltest"
    _order = 'sequence, name'

    name = fields.Char(string="Intérêt", required=True)
    # Clé normalisée (minuscules, sans accent) : c'est elle que l'import
    # compare, jamais le libellé, qui peut donc être renommé sans rien casser.
    code = fields.Char(string="Code", required=True, index=True)
    sequence = fields.Integer(string="Séquence", default=10)
    color = fields.Integer(string="Couleur")
    # Archiver plutôt que supprimer : un unlink retirerait la gamme de tous
    # les partenaires qui la portent, sans le moindre avertissement.
    active = fields.Boolean(string="Actif", default=True)

    # Odoo 19 : _sql_constraints n'est plus supporté — model_classes.py:162-163
    # se contente d'un warning et la contrainte n'existe jamais. La forme
    # actuelle est models.Constraint (orm/table_objects.py:79).
    _code_uniq = models.Constraint(
        'UNIQUE(code)',
        "Deux gammes Jaltest ne peuvent pas partager le même code.",
    )
