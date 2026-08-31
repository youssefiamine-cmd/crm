# Part of the Commercial Jaltest project.

from odoo import api, fields, models
from odoo.exceptions import ValidationError

class CommercialQuotation(models.Model):
    _name = 'commercial.quotation'
    _description = "Devis Commercial"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    def _track_subtype(self, init_values):
        self.ensure_one()
        if 'state' in init_values and self.state == 'accepted':
            return self.env.ref('mail.mt_note') # or a specific custom subtype if defined
        elif 'state' in init_values and self.state == 'sent':
            return self.env.ref('mail.mt_note')
        return super(CommercialQuotation, self)._track_subtype(init_values)

    name = fields.Char(
        string="Référence",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: "Nouveau"
    )
    deal_id = fields.Many2one(
        comodel_name='commercial.deal',
        string="Dossier",
        required=True,
        ondelete='cascade',
        index=True
    )
    partner_id = fields.Many2one(
        related='deal_id.partner_id',
        string="Client",
        store=True,
        index=True
    )
    company_id = fields.Many2one(
        related='deal_id.company_id',
        string="Société",
        store=True
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string="Devise",
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    
    date_quotation = fields.Date(
        string="Date du devis",
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )
    validity_date = fields.Date(
        string="Date de validité",
        tracking=True
    )
    state = fields.Selection([
        ('draft', "Brouillon"),
        ('sent', "Envoyé"),
        ('accepted', "Accepté"),
        ('rejected', "Refusé")
    ], string="État", default='draft', required=True, tracking=True)

    revision_number = fields.Integer(string="Révision", default=1, required=True, copy=False)
    date_revision = fields.Date(string="Date de révision", default=fields.Date.context_today, required=True, copy=False)

    _sql_constraints = [
        ('name_rev_uniq', 'unique(name, revision_number)', "La combinaison Référence/Révision doit être unique.")
    ]

    def action_create_revision(self):
        for quote in self:
            new_quote = quote.copy({
                'name': quote.name,
                'revision_number': quote.revision_number + 1,
                'date_revision': fields.Date.context_today(self),
                'state': 'draft',
            })
            # Also copy lines manually since One2many copy=True might not carry everything perfectly 
            # if we need specific overrides, but Odoo's copy handles it by default if copy=True (which is default for lines unless stated).
            # Wait, copy() on model automatically copies One2many if not copy=False.
            return {
                'type': 'ir.actions.act_window',
                'name': "Devis Révisé",
                'res_model': 'commercial.quotation',
                'view_mode': 'form',
                'res_id': new_quote.id,
                'target': 'current',
            }

    @api.constrains('state', 'deal_id')
    def _check_one_accepted_per_deal(self):
        for quote in self:
            if quote.state == 'accepted':
                accepted_count = self.search_count([
                    ('deal_id', '=', quote.deal_id.id),
                    ('state', '=', 'accepted'),
                    ('id', '!=', quote.id)
                ])
                if accepted_count > 0:
                    raise ValidationError("Il ne peut y avoir qu'un seul devis accepté par dossier commercial.")

    def unlink(self):
        for quote in self:
            if quote.state in ['sent', 'accepted']:
                raise ValidationError("Vous ne pouvez pas supprimer un devis déjà envoyé ou accepté.")
        return super(CommercialQuotation, self).unlink()

    def write(self, vals):
        for quote in self:
            if quote.state in ['sent', 'accepted'] and not self.env.context.get('allow_status_update'):
                allowed_fields = {'state', 'message_follower_ids', 'message_ids', 'activity_ids'}
                if not all(f in allowed_fields for f in vals.keys()):
                    raise ValidationError("Vous ne pouvez pas modifier un devis déjà envoyé ou accepté. Veuillez créer une nouvelle révision.")
            
            # Prevent manual change of revision_number or deal_id
            if 'revision_number' in vals and not self.env.context.get('allow_status_update'):
                raise ValidationError("La modification manuelle du numéro de révision est interdite.")
            if 'deal_id' in vals and quote.deal_id and vals['deal_id'] != quote.deal_id.id:
                raise ValidationError("Vous ne pouvez pas réassigner un devis à un autre dossier commercial.")
                
        res = super().write(vals)
        if vals.get('state') == 'accepted':
            for quote in self:
                if any(line.product_id.requires_kb_setup for line in quote.line_ids):
                    # Enforce 1:1 KB setup case
                    existing_case = self.env['commercial.support.case'].search([
                        ('reported_anomaly', 'ilike', quote.name)
                    ], limit=1)
                    if not existing_case:
                        self.env['commercial.support.case'].create({
                            'partner_id': quote.partner_id.id,
                            'reported_anomaly': "Configuration KB Diagnostics requise (Devis accepté : %s)" % quote.name,
                            'status': 'new',
                            'priority': '1',
                        })
        return res
    
    line_ids = fields.One2many(
        comodel_name='commercial.quotation.line',
        inverse_name='quotation_id',
        string="Lignes"
    )
    
    amount_untaxed = fields.Monetary(
        string="Total HT",
        store=True,
        compute='_compute_amounts',
        tracking=True
    )
    amount_tax = fields.Monetary(
        string="Taxes",
        store=True,
        compute='_compute_amounts'
    )
    amount_total = fields.Monetary(
        string="Total TTC",
        store=True,
        compute='_compute_amounts',
        tracking=True
    )
    
    note = fields.Html(string="Conditions Commerciales")

    @api.depends('line_ids.price_subtotal', 'line_ids.price_tax')
    def _compute_amounts(self):
        for quote in self:
            amount_untaxed = sum(quote.line_ids.mapped('price_subtotal'))
            amount_tax = sum(quote.line_ids.mapped('price_tax'))
            quote.amount_untaxed = amount_untaxed
            quote.amount_tax = amount_tax
            quote.amount_total = amount_untaxed + amount_tax

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == "Nouveau":
                vals['name'] = self.env['ir.sequence'].next_by_code('commercial.quotation') or "Nouveau"
        return super().create(vals_list)


class CommercialQuotationLine(models.Model):
    _name = 'commercial.quotation.line'
    _description = "Ligne de devis"
    _order = 'sequence, id'

    quotation_id = fields.Many2one(
        comodel_name='commercial.quotation',
        string="Devis",
        required=True,
        ondelete='cascade',
        index=True
    )
    sequence = fields.Integer(string="Séquence", default=10)
    currency_id = fields.Many2one(
        related='quotation_id.currency_id',
        store=True
    )
    product_id = fields.Many2one(
        comodel_name='jaltest.product',
        string="Produit",
        required=True
    )
    name = fields.Text(string="Description", required=True)
    quantity = fields.Float(string="Quantité", default=1.0, required=True)
    price_unit = fields.Float(string="Prix Unitaire", required=True)
    discount = fields.Float(string="Remise (%)", default=0.0)
    tax_percent = fields.Float(string="Taxes (%)", default=20.0)
    
    price_subtotal = fields.Monetary(
        string="Sous-total HT",
        compute='_compute_amount',
        store=True
    )
    price_tax = fields.Monetary(
        string="Total Taxe",
        compute='_compute_amount',
        store=True
    )
    price_total = fields.Monetary(
        string="Total TTC",
        compute='_compute_amount',
        store=True
    )

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.name = self.product_id.name
            if self.product_id.description:
                self.name += f"\n{self.product_id.description}"
            self.price_unit = self.product_id.list_price
            self.tax_percent = self.product_id.tax_percent

    @api.depends('quantity', 'price_unit', 'discount', 'tax_percent')
    def _compute_amount(self):
        for line in self:
            price = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            subtotal = price * line.quantity
            tax = subtotal * (line.tax_percent / 100.0)
            line.price_subtotal = subtotal
            line.price_tax = tax
            line.price_total = subtotal + tax

    def unlink(self):
        for line in self:
            if line.quotation_id.state in ['sent', 'accepted']:
                raise ValidationError("Vous ne pouvez pas supprimer une ligne d'un devis déjà envoyé ou accepté.")
        return super(CommercialQuotationLine, self).unlink()

    def write(self, vals):
        for line in self:
            if line.quotation_id.state in ['sent', 'accepted']:
                raise ValidationError("Vous ne pouvez pas modifier une ligne d'un devis déjà envoyé ou accepté.")
        return super(CommercialQuotationLine, self).write(vals)
