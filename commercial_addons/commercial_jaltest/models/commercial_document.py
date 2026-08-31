# Part of the Commercial Jaltest project.

from odoo import api, fields, models

class CommercialDocument(models.Model):
    _name = 'commercial.document'
    _description = "Document commercial ou technique Jaltest"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string="Nom du document", required=True, tracking=True)
    
    document_type = fields.Selection(
        selection=[
            ('creation_compte', "Création de compte"),
            ('changement_distributeur', "Changement de distributeur"),
            ('compte_oet_knorr_bremse', "Compte OET Knorr-Bremse"),
            ('account_creation', "Demande de création de compte"),
            ('distributor_change', "Demande de changement de distributeur"),
            ('kb_diagnostics', "Formulaire KB Diagnostics"),
            ('quotation', "Devis"),
            ('signed_quotation', "Devis signé"),
            ('purchase_order', "Bon de commande"),
            ('invoice', "Facture"),
            ('tech_document', "Document technique"),
            ('other', "Autre"),
        ],
        string="Type de document",
        required=True,
        tracking=True,
    )
    
    # Invoice specific fields (Point 7)
    invoice_number = fields.Char(string="Numéro de facture")
    invoice_date = fields.Date(string="Date de facturation")
    invoice_amount = fields.Monetary(string="Montant", currency_field='currency_id')
    invoice_status = fields.Selection([
        ('draft', "Brouillon"),
        ('posted', "Comptabilisée"),
        ('paid', "Payée")
    ], string="Statut Facture", default='draft')
    currency_id = fields.Many2one(related='deal_id.company_currency_id')
    
    _sql_constraints = [
        ('unique_invoice_number', 'unique(invoice_number)', "Ce numéro de facture existe déjà dans le système.")
    ]
    
    uploaded_by = fields.Many2one(
        comodel_name='res.users',
        string="Téléchargé par",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )

    parent_id = fields.Many2one(
        comodel_name='commercial.document',
        string="Version précédente",
        ondelete='set null',
    )

    def write(self, vals):
        if 'file_data' in vals:
            for doc in self:
                if doc.file_data and doc.file_data != vals['file_data']:
                    # Create a history copy
                    self.env['commercial.document'].create({
                        'name': doc.name,
                        'document_type': doc.document_type,
                        'partner_id': doc.partner_id.id,
                        'deal_id': doc.deal_id.id,
                        'equipment_id': doc.equipment_id.id,
                        'file_data': doc.file_data,
                        'file_name': doc.file_name,
                        'status': 'superseded',
                        'parent_id': doc.id,
                    })
        return super().write(vals)
    
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client / Prospect",
        required=True,
        ondelete='cascade',
        tracking=True,
    )
    
    deal_id = fields.Many2one(
        comodel_name='commercial.deal',
        string="Dossier commercial",
        ondelete='cascade',
        tracking=True,
    )
    
    equipment_id = fields.Many2one(
        comodel_name='jaltest.equipment',
        string="Équipement Jaltest",
        ondelete='cascade',
        tracking=True,
    )
    
    file_data = fields.Binary(
        string="Fichier",
        attachment=True,
        required=True,
    )
    
    file_name = fields.Char(string="Nom du fichier")
    
    status = fields.Selection(
        selection=[
            ('valid', "Valide"),
            ('expired', "Expiré"),
            ('superseded', "Remplacé"),
        ],
        string="Statut",
        default='valid',
        tracking=True,
    )
    
    notes = fields.Text(string="Notes")
