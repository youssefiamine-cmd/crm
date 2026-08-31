# Part of the Commercial Jaltest project.

from odoo import fields, models


class CommercialBonCommande(models.Model):
    _name = 'commercial.bon.commande'
    _description = "Bon de commande client Jaltest"
    _order = 'create_date desc, id desc'

    client_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    devis_id = fields.Many2one(
        comodel_name='commercial.quotation',
        string="Devis associé",
        ondelete='set null',
    )
    reference = fields.Char(string="Référence", required=True)
    pdf = fields.Binary(string="Bon de commande (PDF)", attachment=True)
    pdf_name = fields.Char(string="Nom du fichier")
    create_date = fields.Datetime(string="Date", readonly=True)
