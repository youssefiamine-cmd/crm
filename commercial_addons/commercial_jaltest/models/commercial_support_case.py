# Part of the Commercial Jaltest project.

from odoo import api, fields, models

class CommercialSupportCase(models.Model):
    _name = 'commercial.support.case'
    _description = "Cas de support technique Jaltest (SAV)"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string="Numéro de cas", default=lambda self: _('New'), copy=False, readonly=True)
    
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        tracking=True,
    )
    
    equipment_id = fields.Many2one(
        comodel_name='jaltest.equipment',
        string="Équipement (Numéro de série)",
        domain="[('partner_id', '=', partner_id)]",
        tracking=True,
    )
    
    user_id = fields.Many2one(
        comodel_name='res.users',
        string="Technicien assigné",
        tracking=True,
    )
    
    reported_anomaly = fields.Text(string="Anomalie signalée", required=True)
    
    priority = fields.Selection(
        selection=[
            ('0', 'Normale'),
            ('1', 'Haute'),
            ('2', 'Urgente'),
        ],
        string="Priorité",
        default='0',
        tracking=True,
    )
    
    next_action_date = fields.Date(string="Date de prochaine action", tracking=True)
    intervention_date = fields.Datetime(string="Date d'intervention", tracking=True)
    
    remote_method = fields.Selection(
        selection=[
            ('anydesk', "AnyDesk"),
            ('teamviewer', "TeamViewer"),
            ('telephone', "Téléphone"),
            ('email', "E-mail"),
            ('onsite', "Sur site"),
        ],
        string="Méthode d'intervention",
        tracking=True,
    )
    
    diagnosis = fields.Text(string="Diagnostic")
    actions_taken = fields.Text(string="Actions effectuées")
    escalation_details = fields.Text(string="Détails de l'escalade (Jaltest Services)")
    resolution = fields.Text(string="Résolution")
    
    status = fields.Selection(
        selection=[
            ('new', "New"),
            ('assigned', "Assigned"),
            ('client_pending', "Client contact pending"),
            ('remote_scheduled', "Remote diagnosis scheduled"),
            ('in_progress', "In progress"),
            ('waiting_client', "Waiting for client"),
            ('escalated', "Escalated to Jaltest Services"),
            ('waiting_jaltest', "Waiting for Jaltest"),
            ('resolved', "Resolved"),
            ('closed', "Closed"),
        ],
        string="Statut",
        default='new',
        tracking=True,
    )

    intervention_ids = fields.One2many(
        comodel_name='commercial.support.intervention',
        inverse_name='case_id',
        string="Historique des interventions",
    )

    is_overdue = fields.Boolean(
        string="En retard",
        compute='_compute_is_overdue',
        store=True,
    )

    @api.depends('next_action_date', 'status')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for case in self:
            if case.status not in ['resolved', 'closed'] and case.next_action_date and case.next_action_date < today:
                case.is_overdue = True
            else:
                case.is_overdue = False

    def _track_subtype(self, init_values):
        self.ensure_one()
        if 'status' in init_values:
            if self.status == 'resolved':
                return self.env.ref('mail.mt_note') # En vrai on peut créer un subtype, ou envoyer une note. 
            elif self.status == 'escalated':
                return self.env.ref('mail.mt_note')
        return super(CommercialSupportCase, self)._track_subtype(init_values)

    @api.constrains('status', 'resolution')
    def _check_resolution_on_close(self):
        for case in self:
            if case.status in ['resolved', 'closed'] and not case.resolution:
                raise ValidationError("Une résolution doit être enregistrée avant de clôturer le cas.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('commercial.support.case') or _('New')
        return super(CommercialSupportCase, self).create(vals_list)

class CommercialSupportIntervention(models.Model):
    _name = 'commercial.support.intervention'
    _description = "Intervention SAV"
    _order = 'date_intervention desc'

    case_id = fields.Many2one('commercial.support.case', string="Cas de support", required=True, ondelete='cascade')
    date_intervention = fields.Datetime(string="Date", default=fields.Datetime.now, required=True)
    technician_id = fields.Many2one('res.users', string="Technicien", default=lambda self: self.env.user)
    description = fields.Text(string="Description de l'action", required=True)
    time_spent = fields.Float(string="Temps passé (heures)")
