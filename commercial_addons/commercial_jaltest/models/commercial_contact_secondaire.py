# Part of the Commercial Jaltest project.

from odoo import fields, models


class CommercialContactSecondaire(models.Model):
    _name = 'commercial.contact.secondaire'
    _description = "Contact secondaire d'un client Jaltest"
    _order = 'id'

    client_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    nom = fields.Char(string="Nom", required=True)
    email = fields.Char(string="E-mail")
    telephone = fields.Char(string="Téléphone")
