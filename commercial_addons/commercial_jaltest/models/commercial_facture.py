# Part of the Commercial Jaltest project.

from odoo import fields, models


class CommercialFacture(models.Model):
    _name = 'commercial.facture'
    _description = "Facture client Jaltest"
    _order = 'create_date desc, id desc'

    client_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    bon_commande_id = fields.Many2one(
        comodel_name='commercial.bon.commande',
        string="Bon de commande",
        ondelete='set null',
    )
    reference = fields.Char(string="Référence", required=True)
    pdf = fields.Binary(string="Facture (PDF)", attachment=True)
    pdf_name = fields.Char(string="Nom du fichier")
    create_date = fields.Datetime(string="Date", readonly=True)
